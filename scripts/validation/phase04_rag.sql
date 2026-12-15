-- ISOLATED TEST DATABASE ONLY. Fake auth/storage schemas; outer harness rolls back.
DO $$
DECLARE a uuid:=gen_random_uuid();b uuid:=gen_random_uuid();worker uuid:=gen_random_uuid();
 wa uuid;wb uuid;sid uuid:=gen_random_uuid();vid uuid:=gen_random_uuid();
 private_source uuid:=gen_random_uuid();private_version uuid:=gen_random_uuid();
 vector_value jsonb;claims jsonb;job jsonb;reserved jsonb;result jsonb;first_id uuid;
BEGIN
 INSERT INTO auth.users(id,email,email_confirmed_at) VALUES(a,'rag-a@example.com',now()),(b,'rag-b@example.com',now()),(worker,'engram.worker@example.com',now());
 INSERT INTO workspace.workspaces(name,owner_id) VALUES('RAG A',a) RETURNING id INTO wa;
 INSERT INTO workspace.workspaces(name,owner_id) VALUES('RAG B',b) RETURNING id INTO wb;
 INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(wa,a),(wb,b);
 INSERT INTO processing.worker_grants(user_id) VALUES(worker);
 INSERT INTO knowledge.sources(id,workspace_id,created_by,name,latest_version) VALUES(sid,wa,a,'Synthetic RAG source',1),(private_source,wb,b,'Other private source',1);
 INSERT INTO knowledge.versions(id,workspace_id,source_id,number,uploaded_by,original_name,kind,sha256,byte_size,object_path,status,finalized_at)
 VALUES(vid,wa,sid,1,a,'sample.md','md',repeat('a',64),100,'test/rag-a','ready',now()),(private_version,wb,private_source,1,b,'private.md','md',repeat('b',64),100,'test/rag-b','ready',now());
 INSERT INTO knowledge.chunks(workspace_id,source_id,version_id,ordinal,text,location,sha256,estimated_tokens)
 VALUES(wa,sid,vid,0,'The synthetic payment service requires idempotent retries.','{"heading":"Decision"}',repeat('a',64),15),
 (wb,private_source,private_version,0,'Private other tenant text must never be returned.','{}',repeat('b',64),15);
 SELECT jsonb_agg(CASE WHEN i=1 THEN 1 ELSE 0 END ORDER BY i) INTO vector_value FROM generate_series(1,768) i;
 claims:=jsonb_build_object('sub',a,'session_id',gen_random_uuid(),'iat',extract(epoch FROM clock_timestamp())::integer,'role','authenticated');
 PERFORM set_config('request.jwt.claims',claims::text,true);
 EXECUTE 'SET LOCAL ROLE authenticated';
 result:=public.engram_rag('index',jsonb_build_object('workspace_id',wa,'source_id',sid,'development_data',true));
 IF result->>'state'<>'disabled' THEN RAISE EXCEPTION 'Must default off'; END IF;
 BEGIN
  PERFORM public.engram_rag('status',jsonb_build_object('workspace_id',wb));
  RAISE EXCEPTION 'Cross tenant status disclosed';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  PERFORM public.engram_rag('index',jsonb_build_object('workspace_id',wa,'source_id',sid,'development_data',false));
  RAISE EXCEPTION 'Consent bypass';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 EXECUTE 'RESET ROLE';
 UPDATE operations.ai_policy SET enabled=true;
 EXECUTE 'SET LOCAL ROLE authenticated';
 PERFORM public.engram_rag('index',jsonb_build_object('workspace_id',wa,'source_id',sid,'development_data',true));
 -- Non-worker cannot claim, even with workspace ownership.
 BEGIN
  PERFORM public.engram_embedding_worker('claim'); RAISE EXCEPTION 'Unauthorized worker';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 PERFORM set_config('request.jwt.claims',(claims||jsonb_build_object('sub',worker))::text,true);
 job:=public.engram_embedding_worker('claim');first_id:=(job->>'id')::uuid;
 IF first_id IS NULL OR job->>'text' NOT LIKE 'The synthetic%' THEN RAISE EXCEPTION 'Expected claim'; END IF;
 BEGIN
  PERFORM public.engram_embedding_worker('complete',jsonb_build_object('job_id',first_id,'vector',vector_value));
  RAISE EXCEPTION 'Missing fence accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 reserved:=public.engram_ai_budget('reserve',jsonb_build_object('workspace_id',wa,'model','gemini-embedding-001','purpose','index','tokens',200,
  'job_id',first_id,'lease_token',job->>'lease_token','lease_version',job->'lease_version'));
 IF reserved->>'state'<>'reserved' THEN RAISE EXCEPTION 'Expected atomic reservation'; END IF;
 PERFORM public.engram_ai_budget('settle',jsonb_build_object('reservation_id',reserved->>'reservation_id','outcome','success','input_tokens',10));
 result:=public.engram_ai_budget('reserve',jsonb_build_object('workspace_id',wa,'model','gemini-embedding-001','purpose','index','tokens',200,
  'job_id',first_id,'lease_token',job->>'lease_token','lease_version',job->'lease_version'));
 IF result->>'state'<>'quota_paused' THEN RAISE EXCEPTION 'Reserved chat capacity consumed'; END IF;
 PERFORM public.engram_embedding_worker('complete',jsonb_build_object('job_id',first_id,'lease_token',job->>'lease_token','lease_version',job->'lease_version','vector',vector_value));
 BEGIN
  PERFORM public.engram_embedding_worker('complete',jsonb_build_object('job_id',first_id,'lease_token',job->>'lease_token','lease_version',job->'lease_version','vector',vector_value));
  RAISE EXCEPTION 'Stale worker accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 PERFORM set_config('request.jwt.claims',claims::text,true);
 result:=public.engram_rag('search',jsonb_build_object('workspace_id',wa,'vector',vector_value));
 IF jsonb_array_length(result)<>1 OR result->0->>'source_id'<>sid::text OR (result->0->>'score')::numeric<0.999 THEN RAISE EXCEPTION 'Exact vector/provenance failure'; END IF;
 BEGIN
  PERFORM public.engram_rag('search',jsonb_build_object('workspace_id',wa,'vector','[0,1]'::jsonb));
  RAISE EXCEPTION 'Incompatible dimensions accepted';
 EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
 reserved:=public.engram_ai_budget('reserve',jsonb_build_object('workspace_id',wa,'model','gemini-3.1-flash-lite','purpose','chat','tokens',200));
 IF reserved->>'state'<>'reserved' THEN RAISE EXCEPTION 'Chat reservation denied'; END IF;
 result:=public.engram_ai_budget('reserve',jsonb_build_object('workspace_id',wa,'model','gemini-3.1-flash-lite','purpose','chat','tokens',200));
 IF result->>'state'<>'quota_paused' THEN RAISE EXCEPTION 'Global RPM overspend'; END IF;
 PERFORM public.engram_ai_budget('settle',jsonb_build_object('reservation_id',reserved->>'reservation_id','outcome','quota'));
 EXECUTE 'RESET ROLE';
 IF (SELECT paused_until FROM operations.ai_policy WHERE model='gemini-3.1-flash-lite')<=clock_timestamp() THEN RAISE EXCEPTION 'Quota cooldown missing'; END IF;
 IF (SELECT reserved_tokens FROM operations.ai_reservations WHERE id=(reserved->>'reservation_id')::uuid)<>200 THEN RAISE EXCEPTION 'Uncertain usage refunded'; END IF;
 -- Grant a second member and prove private source remains private, then share/revoke.
 INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(wa,b);
 PERFORM set_config('request.jwt.claims',(claims||jsonb_build_object('sub',b))::text,true);
 EXECUTE 'SET LOCAL ROLE authenticated';
 result:=public.engram_rag('search',jsonb_build_object('workspace_id',wa,'vector',vector_value));
 IF result<>'[]'::jsonb THEN RAISE EXCEPTION 'Private evidence exposed'; END IF;
 EXECUTE 'RESET ROLE';
 UPDATE knowledge.sources SET visibility='workspace' WHERE id=sid;
 EXECUTE 'SET LOCAL ROLE authenticated';
 result:=public.engram_rag('search',jsonb_build_object('workspace_id',wa,'vector',vector_value));
 IF jsonb_array_length(result)<>1 THEN RAISE EXCEPTION 'Shared evidence missing'; END IF;
 EXECUTE 'RESET ROLE';
 DELETE FROM workspace.memberships WHERE workspace_id=wa AND user_id=b;
 EXECUTE 'SET LOCAL ROLE authenticated';
 BEGIN
  PERFORM public.engram_rag('search',jsonb_build_object('workspace_id',wa,'vector',vector_value));
  RAISE EXCEPTION 'Revoked membership accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 EXECUTE 'RESET ROLE';
 UPDATE knowledge.sources SET deleted_at=now() WHERE id=sid;
 IF EXISTS(SELECT 1 FROM knowledge.embeddings WHERE source_id=sid) OR EXISTS(SELECT 1 FROM processing.embedding_jobs WHERE source_id=sid) THEN RAISE EXCEPTION 'Deletion derivative retention'; END IF;
END $$;
RESET ROLE;
