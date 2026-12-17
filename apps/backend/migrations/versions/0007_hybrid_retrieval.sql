CREATE FUNCTION knowledge.extract_identifiers(content text) RETURNS text[]
LANGUAGE sql IMMUTABLE SET search_path='' AS $$
 WITH normalized AS (
  SELECT translate(coalesce(content,''),'–—−','---') AS value
 ), tokens AS (
  SELECT lower(m[1] COLLATE "C") AS token FROM normalized,
   LATERAL regexp_matches(value,'\m[A-Za-z]{2,15}-[0-9]{1,12}\M','g') m
  UNION ALL
  SELECT lower(regexp_replace(m[1],'[._:/-]+$','','g') COLLATE "C") FROM normalized,
   LATERAL regexp_matches(value,'([A-Za-z0-9][A-Za-z0-9_.:/-]{1,95})','g') m
 ) SELECT coalesce(array_agg(DISTINCT token ORDER BY token)
  FILTER(WHERE token ~ '[a-z]' AND token ~ '[-_./:]'),'{}'::text[]) FROM tokens;
$$;
ALTER TABLE knowledge.chunks ADD COLUMN search_tsv tsvector GENERATED ALWAYS AS (
 setweight(to_tsvector('pg_catalog.english'::regconfig,coalesce(location->>'heading','')),'A') ||
 setweight(to_tsvector('pg_catalog.english'::regconfig,text),'B')
) STORED;
ALTER TABLE knowledge.chunks ADD COLUMN identifier_terms text[] GENERATED ALWAYS AS (
 knowledge.extract_identifiers(text||' '||coalesce(location->>'heading',''))
) STORED;
ALTER TABLE knowledge.versions ADD COLUMN identifier_terms text[] GENERATED ALWAYS AS (
 knowledge.extract_identifiers(original_name)
) STORED;
CREATE INDEX chunks_fts ON knowledge.chunks USING gin(search_tsv);
CREATE INDEX chunks_identifiers ON knowledge.chunks USING gin(identifier_terms);
CREATE INDEX versions_identifiers ON knowledge.versions USING gin(identifier_terms);

CREATE FUNCTION knowledge.filtered_chunks(wid uuid,filters jsonb)
RETURNS TABLE(version_id uuid,ordinal integer,source_id uuid,text text,location jsonb,
 sha256 text,name text,number integer,kind text,uploaded_at timestamptz,
 identifiers text[],search_tsv tsvector,embedding extensions.vector)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT c.version_id,c.ordinal,c.source_id,c.text,c.location,c.sha256,s.name,v.number,
  v.kind,v.created_at,c.identifier_terms||v.identifier_terms,c.search_tsv,e.embedding
 FROM knowledge.chunks c JOIN knowledge.versions v ON v.id=c.version_id
 JOIN knowledge.sources s ON s.id=c.source_id
 LEFT JOIN knowledge.embeddings e ON e.version_id=c.version_id AND e.ordinal=c.ordinal
  AND e.workspace_id=wid AND e.sha256=c.sha256 AND e.space='gemini-embedding-001:768:retrieval:l2:v1'
 WHERE c.workspace_id=wid AND s.workspace_id=wid AND v.status='ready'
  AND v.number=s.latest_version AND v.development_data_attested_at IS NOT NULL
  AND knowledge.can_read_source(wid,s.id)
  AND (coalesce(jsonb_array_length(filters->'source_ids'),0)=0 OR c.source_id IN (
    SELECT value::uuid FROM jsonb_array_elements_text(filters->'source_ids')))
  AND (coalesce(jsonb_array_length(filters->'kinds'),0)=0 OR v.kind IN (
    SELECT value FROM jsonb_array_elements_text(filters->'kinds')))
  AND (filters->>'created_after' IS NULL OR v.created_at>=(filters->>'created_after')::timestamptz)
  AND (filters->>'created_before' IS NULL OR v.created_at<(filters->>'created_before')::timestamptz);
$$;

CREATE FUNCTION public.engram_retrieve(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE wid uuid:=(body->>'workspace_id')::uuid; filters jsonb:=coalesce(body->'filters','{}');
 question text:=coalesce(body->>'question',''); ids text[]; query tsquery;
 query_vector extensions.vector; result jsonb; has_vectors boolean; term text; terms text[];
BEGIN
 IF iam.active_user() IS NULL OR NOT workspace.is_member(wid) THEN
  RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command NOT IN ('lexical','vector','expand') OR length(question)>1200
  OR jsonb_typeof(filters) IS DISTINCT FROM 'object' THEN
  RAISE EXCEPTION 'Invalid retrieval request' USING ERRCODE='22023'; END IF;
 IF EXISTS(SELECT 1 FROM jsonb_object_keys(filters) k WHERE k NOT IN ('source_ids','kinds','created_after','created_before')) THEN
  RAISE EXCEPTION 'Unknown filter' USING ERRCODE='22023'; END IF;
 IF (filters ? 'source_ids' AND jsonb_typeof(filters->'source_ids')<>'array')
  OR (filters ? 'kinds' AND jsonb_typeof(filters->'kinds')<>'array') THEN
  RAISE EXCEPTION 'Invalid filter' USING ERRCODE='22023'; END IF;
 IF coalesce(jsonb_array_length(filters->'source_ids'),0)>20 OR coalesce(jsonb_array_length(filters->'kinds'),0)>4
  OR EXISTS(SELECT 1 FROM jsonb_array_elements_text(filters->'kinds') k WHERE k NOT IN ('pdf','docx','md','txt'))
  OR ((filters->>'created_after')::timestamptz >= (filters->>'created_before')::timestamptz) THEN
  RAISE EXCEPTION 'Invalid filter range' USING ERRCODE='22023'; END IF;
 ids:=knowledge.extract_identifiers(question);
 IF cardinality(ids)>8 THEN RAISE EXCEPTION 'Too many identifiers' USING ERRCODE='22023'; END IF;
 terms:=tsvector_to_array(to_tsvector('pg_catalog.english'::regconfig,question));
 IF cardinality(terms)>32 THEN RAISE EXCEPTION 'Query too complex' USING ERRCODE='22023'; END IF;
 query:=''::tsquery;
 FOREACH term IN ARRAY terms LOOP
  query:=query || plainto_tsquery('pg_catalog.english'::regconfig,term);
 END LOOP;
 IF numnode(query)>64 THEN RAISE EXCEPTION 'Query too complex' USING ERRCODE='22023'; END IF;
 IF command='expand' THEN
  IF jsonb_typeof(body->'seeds') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'seeds') NOT BETWEEN 1 AND 5 THEN
   RAISE EXCEPTION 'Invalid context seeds' USING ERRCODE='22023'; END IF;
  WITH allowed AS MATERIALIZED (SELECT * FROM knowledge.filtered_chunks(wid,filters)),
  seeds AS (SELECT c.* FROM allowed c WHERE EXISTS(SELECT 1 FROM jsonb_array_elements(body->'seeds') r
    WHERE r->>'version_id'=c.version_id::text AND (r->>'ordinal')::integer=c.ordinal AND r->>'sha256'=c.sha256)),
  neighbors AS (SELECT DISTINCT ON (c.version_id,c.ordinal) c.* FROM allowed c JOIN seeds s
    ON c.version_id=s.version_id AND abs(c.ordinal-s.ordinal)=1
    AND c.location->>'page' IS NOT DISTINCT FROM s.location->>'page'
    AND c.location->>'heading' IS NOT DISTINCT FROM s.location->>'heading'
    ORDER BY c.version_id,c.ordinal LIMIT 10)
  SELECT coalesce(jsonb_agg(to_jsonb(n)-'embedding'-'search_tsv'||
    jsonb_build_object('ai_ready',n.embedding IS NOT NULL)),'[]') INTO result FROM neighbors n;
  RETURN result;
 ELSIF command='vector' THEN
  query_vector:=knowledge.vector768(body->'vector');
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (
   SELECT c.version_id,c.ordinal,c.source_id,c.text,c.location,c.sha256,c.name,c.number,c.kind,c.uploaded_at,c.identifiers,
    true AS ai_ready,1-(c.embedding OPERATOR(extensions.<=>) query_vector) AS score
   FROM knowledge.filtered_chunks(wid,filters) c WHERE c.embedding IS NOT NULL
    AND (cardinality(ids)=0 OR c.identifiers && ids)
   ORDER BY c.embedding OPERATOR(extensions.<=>) query_vector,c.version_id,c.ordinal LIMIT 20) row;
  RETURN result;
 END IF;
 SELECT EXISTS(SELECT 1 FROM knowledge.filtered_chunks(wid,filters) c
  WHERE c.embedding IS NOT NULL AND (cardinality(ids)=0 OR c.identifiers && ids)) INTO has_vectors;
 SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (
  SELECT c.version_id,c.ordinal,c.source_id,c.text,c.location,c.sha256,c.name,c.number,c.kind,c.uploaded_at,c.identifiers,
   c.embedding IS NOT NULL AS ai_ready,ts_rank_cd(c.search_tsv,query) AS score,
   (SELECT count(*) FROM unnest(ids) id WHERE id=ANY(c.identifiers)) AS exact_matches
  FROM knowledge.filtered_chunks(wid,filters) c
  WHERE (c.search_tsv @@ query OR c.identifiers && ids)
   AND (cardinality(ids)=0 OR c.identifiers && ids)
  ORDER BY exact_matches DESC,score DESC,c.version_id,c.ordinal LIMIT 20) row;
 RETURN jsonb_build_object('candidates',result,'requested_identifiers',to_jsonb(ids),'has_vectors',has_vectors);
END $$;
REVOKE ALL ON FUNCTION knowledge.extract_identifiers(text),knowledge.filtered_chunks(uuid,jsonb) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.engram_retrieve(text,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.engram_retrieve(text,jsonb) TO authenticated;
