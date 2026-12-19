CREATE FUNCTION knowledge.authorized_graph(wid uuid,filters jsonb)
RETURNS TABLE(id uuid,subject uuid,object uuid,subject_name text,subject_kind text,object_name text,object_kind text,
 predicate text,quote text,review text,origin text,source_id uuid,version_id uuid,ordinal integer,sha256 text,
 name text,number integer,location jsonb,text text,ai_ready boolean,identifiers text[],revision bigint,projection_state text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT f.id,f.subject,f.object,e.name,e.kind,o.name,o.kind,f.predicate,f.quote,f.review,f.origin,
 c.source_id,c.version_id,c.ordinal,c.sha256,c.name,c.number,c.location,c.text,c.embedding IS NOT NULL,c.identifiers,p.revision,p.state
 FROM knowledge.filtered_chunks(wid,filters) c JOIN knowledge.graph_facts f
 ON f.workspace_id=wid AND f.version_id=c.version_id AND f.ordinal=c.ordinal AND f.sha256=c.sha256
 JOIN knowledge.graph_entities e ON e.id=f.subject AND e.workspace_id=wid AND e.source_id=f.source_id
 LEFT JOIN knowledge.graph_entities o ON o.id=f.object AND o.workspace_id=wid AND o.source_id=f.source_id
 JOIN processing.graph_outbox p ON p.fact_id=f.id AND p.workspace_id=wid
 WHERE f.review IN ('UNREVIEWED','VERIFIED') AND position(f.quote IN c.text)>0
 AND (f.object IS NULL OR o.id IS NOT NULL);
$$;
CREATE FUNCTION public.engram_explore(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE wid uuid:=(body->>'workspace_id')::uuid;filters jsonb:=coalesce(body->'filters','{}');result jsonb;
 question text:=coalesce(body->>'question','');focus uuid:=(body->>'focus')::uuid;
BEGIN
 IF iam.active_user() IS NULL OR NOT workspace.is_member(wid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 -- Reuse the canonical retrieval filter validator before graph reads.
 PERFORM public.engram_retrieve('lexical',jsonb_build_object('workspace_id',wid,'filters',filters,'question',''));
 IF length(question)>1200 THEN RAISE EXCEPTION 'Invalid graph query' USING ERRCODE='22023'; END IF;
 IF command='snapshot' THEN
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (SELECT a.* FROM knowledge.authorized_graph(wid,filters) a
   WHERE ((body->>'cursor') IS NULL OR a.id>(body->>'cursor')::uuid)
   AND (focus IS NULL OR a.subject=focus OR a.object=focus)
   AND (question='' OR position(lower(question) IN lower(a.subject_name))>0 OR position(lower(question) IN lower(coalesce(a.object_name,'')))>0)
   ORDER BY a.id LIMIT 101) row;
  RETURN result;
 ELSIF command='seeds' THEN
  IF jsonb_typeof(body->'seeds') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'seeds')>8 THEN
   RAISE EXCEPTION 'Invalid graph seeds' USING ERRCODE='22023'; END IF;
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (SELECT a.* FROM knowledge.authorized_graph(wid,filters) a
   WHERE EXISTS(SELECT 1 FROM jsonb_array_elements(body->'seeds') r WHERE r->>'version_id'=a.version_id::text
    AND (r->>'ordinal')::integer=a.ordinal AND r->>'sha256'=a.sha256)
    OR (length(a.subject_name)>=3 AND position(lower(a.subject_name) IN lower(question))>0)
   ORDER BY a.id LIMIT 30) row;
  RETURN result;
 ELSIF command='allowed' THEN
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (SELECT a.id,a.subject,a.object,a.revision
   FROM knowledge.authorized_graph(wid,filters) a ORDER BY a.id LIMIT 400) row;
  RETURN result;
 ELSIF command='resolve' THEN
  IF command='resolve' AND (jsonb_typeof(body->'fact_ids') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'fact_ids')>200) THEN
   RAISE EXCEPTION 'Invalid graph identifiers' USING ERRCODE='22023'; END IF;
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (SELECT a.* FROM knowledge.authorized_graph(wid,filters) a
   WHERE a.id IN(SELECT value::uuid FROM jsonb_array_elements_text(body->'fact_ids'))
   ORDER BY a.id LIMIT 400) row;
  RETURN result;
 END IF;
 RAISE EXCEPTION 'Unknown graph read' USING ERRCODE='22023';
END $$;
REVOKE ALL ON FUNCTION knowledge.authorized_graph(uuid,jsonb) FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.engram_explore(text,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.engram_explore(text,jsonb) TO authenticated;
