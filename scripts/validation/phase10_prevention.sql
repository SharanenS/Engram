-- Isolated synthetic role/lease/cutoff contract; caller rolls back. No provider calls.
RESET ROLE;
DO $$
DECLARE a uuid:=gen_random_uuid();b uuid:=gen_random_uuid();worker uuid:=gen_random_uuid();w uuid:=gen_random_uuid();
 d uuid:=gen_random_uuid();p uuid:=gen_random_uuid();dv uuid:=gen_random_uuid();pv uuid:=gen_random_uuid();
 conn uuid:=gen_random_uuid();repo uuid:=gen_random_uuid();gj uuid:=gen_random_uuid();claims jsonb;job jsonb;scope jsonb;result jsonb;aid uuid;record_id uuid;
 cut timestamptz:=clock_timestamp()-interval '1 minute';q text:='Incident: Duplicate charge
Component: RelayGuard
Mechanism: IDEMPOTENCY
Cause: A retry created a second charge.
Constraint: Reuse the same idempotency key on every retry.
Recommendation: Preserve the original idempotency key on retries.
Stance: REQUIRED';
BEGIN
 INSERT INTO auth.users(id,email,email_confirmed_at) VALUES(a,a||'@example.com',now()),(b,b||'@example.com',now()),(worker,worker||'@example.com',now());
 INSERT INTO workspace.workspaces(id,name,owner_id) VALUES(w,'Phase10 isolated synthetic',a);
 INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(w,a),(w,b);
 INSERT INTO processing.worker_grants(user_id) VALUES(worker);
 UPDATE operations.prevention_policy SET enabled=true;
 INSERT INTO intelligence.policies(workspace_id,enabled,automatic,updated_by) VALUES(w,true,true,a);
 INSERT INTO knowledge.sources(id,workspace_id,created_by,name,latest_version) VALUES(d,w,a,'incident.md',1),(p,w,a,'PR-1.md',0);
 INSERT INTO knowledge.versions(id,workspace_id,source_id,number,uploaded_by,original_name,kind,sha256,byte_size,object_path,status,created_at,finalized_at)
 VALUES(dv,w,d,1,a,'incident.md','md',repeat('a',64),300,d::text,'ready',cut-interval '1 hour',cut-interval '1 hour'),
 (pv,w,p,1,a,'PR-1.md','md',repeat('b',64),100,p::text,'ready',cut,cut);
 INSERT INTO knowledge.chunks(workspace_id,source_id,version_id,ordinal,text,location,sha256,estimated_tokens)
 VALUES(w,d,dv,0,q,'{}',repeat('c',64),100),(w,p,pv,0,'-charge(idempotency_key=retry_key)
+charge()',jsonb_build_object('kind','pull'),repeat('d',64),20);
 INSERT INTO integrations.github_connections(id,workspace_id,created_by,installation_id,github_user_id,account_login) VALUES(conn,w,a,10101,101,'synthetic');
 INSERT INTO integrations.github_repositories(id,connection_id,github_id,full_name,component) VALUES(repo,conn,10102,'synthetic/phase10','RelayGuard');
 INSERT INTO processing.github_jobs(id,repository_id) VALUES(gj,repo);
 INSERT INTO integrations.github_sources(source_id,repository_id,external_key) VALUES(p,repo,'pull:1');
 INSERT INTO integrations.github_snapshots(version_id,source_id,repository_id,external_revision,locator,job_id,lease_version)
 VALUES(pv,p,repo,repeat('e',40)||':'||repeat('f',40)||':'||cut::text,
 jsonb_build_object('kind','pull','component','RelayGuard','base_sha',repeat('e',40),'head_sha',repeat('f',40),'updated_at',cut),gj,1);
 claims:=jsonb_build_object('sub',a,'session_id',gen_random_uuid(),'role','authenticated','iat',extract(epoch FROM now())::integer);
 PERFORM set_config('request.jwt.claims',claims::text,true);EXECUTE 'SET LOCAL ROLE authenticated';
 result:=public.engram_prevention('extract',jsonb_build_object('workspace_id',w,'source_id',d,'version_id',dv,'development_data',true));
 BEGIN
  PERFORM public.engram_prevention_worker('claim','{"github_ready":true}');RAISE EXCEPTION 'Nonworker claimed prevention';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 claims:=jsonb_set(claims,'{sub}',to_jsonb(worker));PERFORM set_config('request.jwt.claims',claims::text,true);
 job:=public.engram_prevention_worker('claim','{"github_ready":true}');
 scope:=jsonb_build_object('job_id',job->>'id','lease_token',job->>'lease_token','lease_version',job->'lease_version');
 BEGIN
  PERFORM public.engram_prevention_worker('complete_records',scope||jsonb_build_object('lease_token',gen_random_uuid(),'records','[]'::jsonb));RAISE EXCEPTION 'Stale lease accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 PERFORM public.engram_prevention_worker('complete_records',scope||jsonb_build_object('records',jsonb_build_array(jsonb_build_object(
  'kind','INCIDENT','title','Duplicate charge','component','RelayGuard','mechanism','IDEMPOTENCY','cause','A retry created a second charge.',
  'constraint','Reuse the same idempotency key on every retry.','recommendation','Preserve the original idempotency key on retries.','quote',q,'stance','REQUIRED','ordinal',0,'sha256',repeat('c',64)))));
 EXECUTE 'RESET ROLE';
 SELECT id INTO record_id FROM intelligence.records WHERE source_id=d;
 IF record_id IS NULL THEN RAISE EXCEPTION 'Canonical record absent'; END IF;
 -- Simulate evidence that was actually observed before this historical PR.
 UPDATE intelligence.records SET observed_at=cut-interval '10 minutes' WHERE id=record_id;
 IF NOT intelligence.record_access(a,record_id,cut) OR intelligence.record_access(a,record_id,cut-interval '2 hours') THEN RAISE EXCEPTION 'Historical cutoff violated'; END IF;
 -- A later-learned duplicate record must not enter this earlier PR assessment.
 INSERT INTO intelligence.records(workspace_id,source_id,version_id,ordinal,job_id,position,kind,title,component,mechanism,cause,constraint_text,recommendation,quote,sha256,stance,origin)
 SELECT workspace_id,source_id,version_id,ordinal,job_id,1,kind,title,component,mechanism,cause,constraint_text,recommendation,quote,sha256,stance,origin FROM intelligence.records WHERE id=record_id;
 UPDATE knowledge.sources SET latest_version=1 WHERE id=p;
 IF (SELECT count(*) FROM processing.prevention_jobs WHERE kind='assess' AND version_id=pv)<>1 THEN RAISE EXCEPTION 'PR trigger did not queue exactly once'; END IF;
 EXECUTE 'SET LOCAL ROLE authenticated';
 job:=public.engram_prevention_worker('claim','{"github_ready":true}');
 IF jsonb_array_length(job->'records')<>1 OR job->'github_repository'->>'full_name'<>'synthetic/phase10' THEN RAISE EXCEPTION 'Claim evidence/immutable repository missing'; END IF;
 scope:=jsonb_build_object('job_id',job->>'id','lease_token',job->>'lease_token','lease_version',job->'lease_version');
 result:=public.engram_prevention_worker('complete_assessment',scope||jsonb_build_object('state','findings','limitations','Synthetic bounded hypothesis; no safety guarantee.','findings',jsonb_build_array(jsonb_build_object(
  'record_id',record_id,'ordinal',0,'sha256',repeat('d',64),'change_quote','-charge(idempotency_key=retry_key)','file','payments.py','mechanism','IDEMPOTENCY',
  'title','Review removed retry safeguard','reason','The historical cause applies to the removed retry safeguard.','recommendation','Preserve the original idempotency key on retries.','severity','HIGH','strength','moderate'))));
 aid:=(result->>'assessment_id')::uuid;
 claims:=jsonb_set(claims,'{sub}',to_jsonb(b));PERFORM set_config('request.jwt.claims',claims::text,true);
 IF jsonb_array_length(public.engram_prevention('list',jsonb_build_object('workspace_id',w)))<>0 THEN RAISE EXCEPTION 'Private finding leaked to member'; END IF;
 BEGIN EXECUTE 'SELECT * FROM intelligence.assessments';RAISE EXCEPTION 'Raw assessments readable';EXCEPTION WHEN insufficient_privilege THEN NULL;END;
 claims:=jsonb_set(claims,'{sub}',to_jsonb(a));PERFORM set_config('request.jwt.claims',claims::text,true);
 result:=public.engram_prevention('list',jsonb_build_object('workspace_id',w,'filter','unread'));
 IF jsonb_array_length(result)<>1 OR result->0->'findings'->0->>'severity'<>'HIGH' OR result->0->'findings'->0->>'strength'<>'moderate' THEN RAISE EXCEPTION 'Inbox/separate severity support missing'; END IF;
 PERFORM public.engram_prevention('review',jsonb_build_object('workspace_id',w,'assessment_id',aid,'review','INVESTIGATE','reason','Review causal applicability.'));
 result:=public.engram_prevention('detail',jsonb_build_object('workspace_id',w,'assessment_id',aid));
 IF result->>'review'<>'INVESTIGATE' OR jsonb_array_length(result->'reviews')<>1 THEN RAISE EXCEPTION 'Human review/audit absent'; END IF;
 BEGIN
  PERFORM public.engram_prevention('analyze',jsonb_build_object('workspace_id',w,'source_id',p,'version_id',pv,'development_data',true,'cutoff',cut+interval '1 hour'));RAISE EXCEPTION 'Future replay accepted';
 EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
 PERFORM public.engram_prevention('record_review',jsonb_build_object('workspace_id',w,'record_id',record_id,'review','REJECTED','reason','Synthetic invalidation check.'));
 IF jsonb_array_length(public.engram_prevention('list',jsonb_build_object('workspace_id',w)))<>0 THEN RAISE EXCEPTION 'Invalidated dependency retained finding'; END IF;
 EXECUTE 'RESET ROLE';
 UPDATE intelligence.records SET review='UNREVIEWED' WHERE id=record_id;
 UPDATE integrations.github_repositories SET access_valid_until=clock_timestamp()-interval '1 second' WHERE id=repo;
 IF intelligence.assessment_access(a,aid) THEN RAISE EXCEPTION 'Expired provider check retained finding'; END IF;
 UPDATE integrations.github_repositories SET access_valid_until=clock_timestamp()+interval '5 minutes' WHERE id=repo;
 DELETE FROM knowledge.chunks WHERE version_id=dv;
 IF intelligence.assessment_access(a,aid) THEN RAISE EXCEPTION 'Deleted evidence retained derived assessment'; END IF;
 -- Shared PRs still need requester-specific jobs: another member must not inherit
 -- the owner's private history, or be prevented from checking their own evidence.
 UPDATE knowledge.sources SET visibility='workspace' WHERE id=p;
 claims:=jsonb_set(claims,'{sub}',to_jsonb(b));PERFORM set_config('request.jwt.claims',claims::text,true);EXECUTE 'SET LOCAL ROLE authenticated';
 result:=public.engram_prevention('analyze',jsonb_build_object('workspace_id',w,'source_id',p,'version_id',pv,'development_data',true));
 claims:=jsonb_set(claims,'{sub}',to_jsonb(worker));PERFORM set_config('request.jwt.claims',claims::text,true);
 job:=public.engram_prevention_worker('claim','{"github_ready":true}');
 IF job->>'requested_by'<>b::text OR jsonb_array_length(job->'records')<>0 THEN RAISE EXCEPTION 'Requester-scoped dedup/evidence violated'; END IF;
 scope:=jsonb_build_object('job_id',job->>'id','lease_token',job->>'lease_token','lease_version',job->'lease_version');
 PERFORM public.engram_prevention_worker('complete_assessment',scope||jsonb_build_object('state','insufficient_evidence','limitations','No accessible history at cutoff; no safety conclusion.','findings','[]'::jsonb));
 claims:=jsonb_set(claims,'{sub}',to_jsonb(b));PERFORM set_config('request.jwt.claims',claims::text,true);
 result:=public.engram_prevention('list',jsonb_build_object('workspace_id',w));
 IF jsonb_array_length(result)<>1 OR result->0->>'state'<>'insufficient_evidence' THEN RAISE EXCEPTION 'Shared PR leaked private historical assessment'; END IF;
 EXECUTE 'RESET ROLE';
 IF EXISTS(SELECT 1 FROM operations.ai_reservations WHERE workspace_id=w) THEN RAISE EXCEPTION 'Model-free path reserved AI'; END IF;
 -- Budget-only fixtures: synthetic reservations, never a provider request.
 UPDATE intelligence.policies SET allow_ai=true WHERE workspace_id=w;
 -- Isolate the daily background cap from the separate minute cap in this rolled-back fixture.
 UPDATE operations.ai_policy SET enabled=true,rpm=100;
 INSERT INTO operations.ai_reservations(actor,workspace_id,model,purpose,reserved_tokens)
 VALUES(worker,w,'gemini-3.1-flash-lite','extract',100);
 INSERT INTO processing.prevention_jobs(workspace_id,source_id,version_id,kind,requested_by,cutoff,use_ai,state,lease_owner,lease_token,lease_version,lease_until)
 VALUES(w,d,dv,'extract',a,cut,true,'running',worker,gen_random_uuid(),1,clock_timestamp()+interval '2 minutes') RETURNING to_jsonb(processing.prevention_jobs.*) INTO job;
 scope:=jsonb_build_object('workspace_id',w,'purpose','prevention','model','gemini-3.1-flash-lite','tokens',100,'job_id',job->>'id','lease_token',job->>'lease_token','lease_version',1);
 claims:=jsonb_set(claims,'{sub}',to_jsonb(worker));PERFORM set_config('request.jwt.claims',claims::text,true);EXECUTE 'SET LOCAL ROLE authenticated';
 result:=public.engram_ai_budget('reserve',scope);
 IF result->>'state'<>'reserved' THEN RAISE EXCEPTION 'Existing shared generation budget unavailable'; END IF;
 PERFORM public.engram_ai_budget('settle',jsonb_build_object('reservation_id',result->>'reservation_id','outcome','success'));
 result:=public.engram_ai_budget('reserve',scope);
 IF result->>'state'<>'invalid_output' THEN RAISE EXCEPTION 'Same prevention job could replay model call'; END IF;
 EXECUTE 'RESET ROLE';
 INSERT INTO processing.prevention_jobs(workspace_id,source_id,version_id,kind,requested_by,cutoff,use_ai,state,lease_owner,lease_token,lease_version,lease_until)
 VALUES(w,d,dv,'extract',a,cut+interval '1 second',true,'running',worker,gen_random_uuid(),1,clock_timestamp()+interval '2 minutes') RETURNING to_jsonb(processing.prevention_jobs.*) INTO job;
 scope:=scope||jsonb_build_object('job_id',job->>'id','lease_token',job->>'lease_token');EXECUTE 'SET LOCAL ROLE authenticated';
 result:=public.engram_ai_budget('reserve',scope);
 IF result->>'state'<>'quota_paused' THEN RAISE EXCEPTION 'Prevention increased shared two/day background allowance'; END IF;
 EXECUTE 'RESET ROLE';

END $$;
RESET ROLE;
