-- Isolated fake Auth/Storage harness ONLY; outer transaction rolls back.
DO $$
DECLARE a uuid:=gen_random_uuid();b uuid:=gen_random_uuid();w uuid;sid uuid:=gen_random_uuid();vid uuid:=gen_random_uuid();
 worker uuid:=gen_random_uuid();claims jsonb;job jsonb;fence jsonb;output jsonb;rows jsonb;event jsonb;review_body jsonb;
BEGIN
 INSERT INTO auth.users(id,email,email_confirmed_at) VALUES(a,'graph-a@example.com',now()),(b,'graph-b@example.com',now()),(worker,'graph-worker@example.com',now());
 INSERT INTO workspace.workspaces(name,owner_id) VALUES('Graph contract',a) RETURNING id INTO w;
 INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(w,a),(w,b);
 INSERT INTO processing.worker_grants(user_id) VALUES(worker);
 INSERT INTO knowledge.sources(id,workspace_id,created_by,name,latest_version) VALUES(sid,w,a,'Synthetic graph',1);
 INSERT INTO knowledge.versions(id,workspace_id,source_id,number,uploaded_by,original_name,kind,sha256,byte_size,object_path,status,finalized_at,development_data_attested_at)
 VALUES(vid,w,sid,1,a,'graph.txt','txt',repeat('a',64),100,'graph/test','ready',now(),now());
 INSERT INTO knowledge.chunks(workspace_id,source_id,version_id,ordinal,text,location,sha256,estimated_tokens)
 VALUES(w,sid,vid,0,'PaymentService uses PostgreSQL.','{}',repeat('a',64),10);
 claims:=jsonb_build_object('sub',a,'session_id',gen_random_uuid(),'iat',extract(epoch FROM clock_timestamp())::integer,'role','authenticated');
 PERFORM set_config('request.jwt.claims',claims::text,true);
 EXECUTE 'SET LOCAL ROLE authenticated';
 rows:=public.engram_graph('extract',jsonb_build_object('workspace_id',w,'source_id',sid,'development_data',true));
 IF rows->>'state'<>'disabled' THEN RAISE EXCEPTION 'Graph must default off'; END IF;
 BEGIN
  PERFORM public.engram_graph_worker('claim'); RAISE EXCEPTION 'Non-worker claim accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 EXECUTE 'RESET ROLE';
 UPDATE operations.graph_policy SET enabled=true;
 UPDATE operations.ai_policy SET enabled=true;
 EXECUTE 'SET LOCAL ROLE authenticated';
 PERFORM public.engram_graph('extract',jsonb_build_object('workspace_id',w,'source_id',sid,'development_data',true));
 PERFORM set_config('request.jwt.claims',(claims||jsonb_build_object('sub',worker))::text,true);
 job:=public.engram_graph_worker('claim');
 IF job->>'text'<>'PaymentService uses PostgreSQL.' THEN RAISE EXCEPTION 'Claim lost source'; END IF;
 fence:=jsonb_build_object('job_id',job->'job_id','lease_token',job->'lease_token','lease_version',job->'lease_version');
 rows:=public.engram_ai_budget('reserve',fence||jsonb_build_object('workspace_id',w,'purpose','extract','model','gemini-3.1-flash-lite','tokens',200));
 IF rows->>'state'<>'reserved' THEN RAISE EXCEPTION 'Extraction reservation failed'; END IF;
 output:='{"entities":[{"key":"service","kind":"SYSTEM","name":"PaymentService","quote":"PaymentService uses PostgreSQL."},{"key":"database","kind":"TECHNOLOGY","name":"PostgreSQL","quote":"PaymentService uses PostgreSQL."}],"relationships":[{"subject":"service","object":"database","predicate":"USES","quote":"PaymentService uses PostgreSQL."}]}'::jsonb;
 BEGIN
  PERFORM public.engram_graph_worker('complete',fence||jsonb_build_object('extraction',jsonb_set(output,'{relationships,0,quote}','"Invented quote not in source"')));
  RAISE EXCEPTION 'Unsupported graph quote accepted';
 EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
 rows:=public.engram_graph_worker('complete',fence||jsonb_build_object('extraction',output));
 IF rows->>'facts'<>'3' THEN RAISE EXCEPTION 'Expected two entity facts and one relationship'; END IF;
 BEGIN
  PERFORM public.engram_graph_worker('complete',fence||jsonb_build_object('extraction',output));
  RAISE EXCEPTION 'Duplicate/stale completion accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 PERFORM set_config('request.jwt.claims',claims::text,true);
 rows:=public.engram_graph('list',jsonb_build_object('workspace_id',w));
 IF jsonb_array_length(rows)<>3 OR EXISTS(SELECT 1 FROM jsonb_array_elements(rows) x WHERE x->>'review'<>'UNREVIEWED' OR x->>'origin'<>'EXTRACTED') THEN RAISE EXCEPTION 'Origin/review provenance missing'; END IF;
 PERFORM set_config('request.jwt.claims',(claims||jsonb_build_object('sub',b))::text,true);
 IF public.engram_graph('list',jsonb_build_object('workspace_id',w))<>'[]'::jsonb THEN RAISE EXCEPTION 'Private graph leaked'; END IF;
 EXECUTE 'RESET ROLE';
 UPDATE knowledge.sources SET visibility='workspace' WHERE id=sid;
 EXECUTE 'SET LOCAL ROLE authenticated';
 IF jsonb_array_length(public.engram_graph('list',jsonb_build_object('workspace_id',w)))<>3 THEN RAISE EXCEPTION 'Shared graph missing'; END IF;
 PERFORM set_config('request.jwt.claims',(claims||jsonb_build_object('sub',worker))::text,true);
 event:=public.engram_graph_worker('project_claim');
 IF event->'payload' ? 'quote' OR event->'payload' ? 'text' OR event->'payload' ? 'name' THEN RAISE EXCEPTION 'Projection duplicated source text'; END IF;
 PERFORM set_config('request.jwt.claims',claims::text,true);
 review_body:=jsonb_build_object('workspace_id',w,'fact_id',event->'fact_id','review','REJECTED','reason','Synthetic rejection');
 PERFORM public.engram_graph('review',review_body);
 PERFORM set_config('request.jwt.claims',(claims||jsonb_build_object('sub',worker))::text,true);
 BEGIN
  PERFORM public.engram_graph_worker('project_complete',event); RAISE EXCEPTION 'Stale projection acknowledgement accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 EXECUTE 'RESET ROLE';
 IF NOT EXISTS(SELECT 1 FROM processing.graph_outbox WHERE fact_id=(event->>'fact_id')::uuid AND revision>(event->>'revision')::bigint AND (payload->>'deleted')::boolean) THEN RAISE EXCEPTION 'Reject tombstone missing'; END IF;
 DELETE FROM workspace.memberships WHERE workspace_id=w AND user_id=b;
 PERFORM set_config('request.jwt.claims',(claims||jsonb_build_object('sub',b))::text,true);
 EXECUTE 'SET LOCAL ROLE authenticated';
 BEGIN
  PERFORM public.engram_graph('list',jsonb_build_object('workspace_id',w));RAISE EXCEPTION 'Revoked member accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 EXECUTE 'RESET ROLE';
 UPDATE knowledge.sources SET latest_version=2 WHERE id=sid;
 IF EXISTS(SELECT 1 FROM processing.graph_outbox WHERE source_id=sid AND NOT (payload->>'deleted')::boolean) THEN RAISE EXCEPTION 'Version replacement not tombstoned'; END IF;
 UPDATE knowledge.sources SET deleted_at=now() WHERE id=sid;
 IF EXISTS(SELECT 1 FROM knowledge.graph_facts WHERE source_id=sid) OR EXISTS(SELECT 1 FROM knowledge.graph_entities WHERE source_id=sid) THEN RAISE EXCEPTION 'Deleted graph evidence retained'; END IF;
 PERFORM set_config('request.jwt.claims',claims::text,true);
 EXECUTE 'SET LOCAL ROLE authenticated';
 rows:=public.engram_graph('rebuild',jsonb_build_object('workspace_id',w));
 IF (rows->>'count')::int<>3 THEN RAISE EXCEPTION 'Rebuild must include all tombstones'; END IF;
END $$;
RESET ROLE;
