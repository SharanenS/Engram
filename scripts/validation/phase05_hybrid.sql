-- ISOLATED TEST DATABASE ONLY. Run under the outer rollback harness, never Supabase.
DO $$
DECLARE a uuid:=gen_random_uuid();b uuid:=gen_random_uuid();wa uuid;wb uuid;
 sid uuid:=gen_random_uuid();other_sid uuid:=gen_random_uuid();
 vid uuid:=gen_random_uuid();other_vid uuid:=gen_random_uuid();
 claims jsonb;body jsonb;result jsonb;refs jsonb;vector_value jsonb;
BEGIN
 IF has_function_privilege('authenticated','knowledge.filtered_chunks(uuid,jsonb)','EXECUTE')
  OR has_function_privilege('anon','public.engram_retrieve(text,jsonb)','EXECUTE') THEN
  RAISE EXCEPTION 'Private helper or anonymous RPC grant exposed'; END IF;
 IF NOT ('adr-017'=ANY(knowledge.extract_identifiers('ADR-017.md')))
  OR 'adr-017'=ANY(knowledge.extract_identifiers('ADR-0170'))
  OR NOT ('adr-017'=ANY(knowledge.extract_identifiers(U&'ADR\2013017')))
  OR NOT ('payments_api.py'=ANY(knowledge.extract_identifiers('payments_api.py'))) THEN
  RAISE EXCEPTION 'Identifier normalization or exact boundary failed'; END IF;
 INSERT INTO auth.users(id,email,email_confirmed_at) VALUES(a,'hybrid-a@example.com',now()),(b,'hybrid-b@example.com',now());
 INSERT INTO workspace.workspaces(name,owner_id) VALUES('Hybrid A',a) RETURNING id INTO wa;
 INSERT INTO workspace.workspaces(name,owner_id) VALUES('Hybrid B',b) RETURNING id INTO wb;
 INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(wa,a),(wa,b),(wb,b);
 INSERT INTO knowledge.sources(id,workspace_id,created_by,name,latest_version)
 VALUES(sid,wa,a,'Synthetic retry decision',1),(other_sid,wb,b,'Other tenant',1);
 INSERT INTO knowledge.versions(id,workspace_id,source_id,number,uploaded_by,original_name,kind,sha256,byte_size,object_path,status,finalized_at,development_data_attested_at,created_at)
 VALUES(vid,wa,sid,1,a,'decision.md','md',repeat('a',64),200,'hybrid/a','ready',now(),now(),'2026-12-10T12:00:00Z'),
 (other_vid,wb,other_sid,1,b,'other.txt','txt',repeat('b',64),200,'hybrid/b','ready',now(),now(),now());
 INSERT INTO knowledge.chunks(workspace_id,source_id,version_id,ordinal,text,location,sha256,estimated_tokens)
 VALUES(wa,sid,vid,0,'ADR-017 requires idempotent retries for payments.','{"heading":"Decision","page":1}',repeat('a',64),15),
 (wa,sid,vid,1,'Retries need a stable idempotency key.','{"heading":"Decision","page":1}',repeat('c',64),15),
 (wa,sid,vid,2,'Different page must not expand.','{"heading":"Decision","page":2}',repeat('d',64),15),
 (wa,sid,vid,3,'ADR-0170 is a different decision.','{"heading":"Other","page":2}',repeat('e',64),15),
 (wb,other_sid,other_vid,0,'ADR-017 private other tenant.','{}',repeat('b',64),15);
 SELECT jsonb_agg(CASE WHEN i=1 THEN 1 ELSE 0 END ORDER BY i) INTO vector_value FROM generate_series(1,768) i;
 INSERT INTO knowledge.embeddings(workspace_id,source_id,version_id,ordinal,space,sha256,embedding)
 VALUES(wa,sid,vid,0,'gemini-embedding-001:768:retrieval:l2:v1',repeat('a',64),knowledge.vector768(vector_value));
 claims:=jsonb_build_object('sub',a,'session_id',gen_random_uuid(),'iat',extract(epoch FROM clock_timestamp())::integer,'role','authenticated');
 PERFORM set_config('request.jwt.claims',claims::text,true);
 body:=jsonb_build_object('workspace_id',wa,'question','What does adr-017 require?');
 EXECUTE 'SET LOCAL ROLE authenticated';
 result:=public.engram_retrieve('lexical',body);
 IF jsonb_array_length(result->'candidates')<>1 OR (result->'candidates'->0->>'ordinal')::int<>0 THEN
  RAISE EXCEPTION 'Exact ID must exclude near IDs and other tenants'; END IF;
 result:=public.engram_retrieve('lexical',body||'{"question":"What idempotent retry policy applies?"}');
 IF jsonb_array_length(result->'candidates')<>2 THEN RAISE EXCEPTION 'Natural OR terms/stemming failed'; END IF;
 result:=public.engram_retrieve('lexical',body||'{"question":"ADR-999"}');
 IF result->'candidates'<>'[]'::jsonb THEN RAISE EXCEPTION 'Unknown identifier guessed'; END IF;
 refs:=jsonb_build_array(jsonb_build_object('version_id',vid,'ordinal',0,'sha256',repeat('a',64)));
 result:=public.engram_retrieve('expand',body||jsonb_build_object('seeds',refs));
 IF jsonb_array_length(result)<>1 OR result->0->>'ordinal'<>'1' OR (result->0->>'ai_ready')::boolean THEN
  RAISE EXCEPTION 'Neighbor boundary or never-indexed consent marker failed'; END IF;
 result:=public.engram_retrieve('vector',body||jsonb_build_object('vector',vector_value));
 IF jsonb_array_length(result)<>1 THEN RAISE EXCEPTION 'Vector candidate missing'; END IF;
 -- Every scope filter applies before candidate selection in both channels and expansion.
 FOREACH result IN ARRAY ARRAY['{"source_ids":[]}'::jsonb,'{"kinds":["txt"]}'::jsonb,
  '{"created_before":"2026-12-10T00:00:00Z"}'::jsonb,'{"created_after":"2026-12-11T00:00:00Z"}'::jsonb]
 LOOP
  IF result='{"source_ids":[]}'::jsonb THEN result:=jsonb_build_object('source_ids',jsonb_build_array(other_sid)); END IF;
  IF public.engram_retrieve('lexical',body||jsonb_build_object('filters',result))->'candidates'<>'[]'::jsonb
   OR public.engram_retrieve('vector',body||jsonb_build_object('filters',result,'vector',vector_value))<>'[]'::jsonb
   OR public.engram_retrieve('expand',body||jsonb_build_object('filters',result,'seeds',refs))<>'[]'::jsonb THEN
   RAISE EXCEPTION 'Filter not enforced for all retrieval paths'; END IF;
 END LOOP;
 BEGIN
  PERFORM public.engram_retrieve('lexical',body||'{"filters":{"unknown":true}}');
  RAISE EXCEPTION 'Unknown filter accepted';
 EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
 BEGIN
  PERFORM public.engram_retrieve('lexical',body||jsonb_build_object('workspace_id',wb));
  RAISE EXCEPTION 'Cross workspace accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 -- Another member cannot see private lexical/vector/neighbor content.
 PERFORM set_config('request.jwt.claims',(claims||jsonb_build_object('sub',b))::text,true);
 IF public.engram_retrieve('lexical',body)->'candidates'<>'[]'::jsonb
  OR public.engram_retrieve('vector',body||jsonb_build_object('vector',vector_value))<>'[]'::jsonb
  OR public.engram_retrieve('expand',body||jsonb_build_object('seeds',refs))<>'[]'::jsonb THEN
  RAISE EXCEPTION 'Private content leaked'; END IF;
 EXECUTE 'RESET ROLE';
 UPDATE knowledge.sources SET visibility='workspace' WHERE id=sid;
 EXECUTE 'SET LOCAL ROLE authenticated';
 IF jsonb_array_length(public.engram_retrieve('lexical',body)->'candidates')<>1 THEN
  RAISE EXCEPTION 'Explicit sharing missing'; END IF;
 EXECUTE 'RESET ROLE';
 DELETE FROM workspace.memberships WHERE workspace_id=wa AND user_id=b;
 EXECUTE 'SET LOCAL ROLE authenticated';
 BEGIN
  PERFORM public.engram_retrieve('lexical',body); RAISE EXCEPTION 'Revoked member accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 PERFORM set_config('request.jwt.claims',claims::text,true);
 EXECUTE 'RESET ROLE';
 UPDATE knowledge.sources SET deleted_at=now() WHERE id=sid;
 EXECUTE 'SET LOCAL ROLE authenticated';
 IF public.engram_retrieve('lexical',body)->'candidates'<>'[]'::jsonb
  OR public.engram_retrieve('expand',body||jsonb_build_object('seeds',refs))<>'[]'::jsonb THEN
  RAISE EXCEPTION 'Deleted content retained in retrieval'; END IF;
END $$;
RESET ROLE;
