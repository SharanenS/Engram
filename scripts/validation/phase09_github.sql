-- Isolated synthetic contract; caller rolls it back. No GitHub or AI requests.
RESET ROLE;
DO $$
DECLARE a uuid:=gen_random_uuid();b uuid:=gen_random_uuid();worker uuid:=gen_random_uuid();w uuid:=gen_random_uuid();
 session_a uuid:=gen_random_uuid();state_hash text:=repeat('a',64);secret text:=repeat('s',48);rid uuid;sid uuid;vid uuid;
 delivery uuid:=gen_random_uuid();claims jsonb;job jsonb;body jsonb;rows jsonb;rev bigint;
BEGIN
 INSERT INTO auth.users(id,email,email_confirmed_at) VALUES(a,a||'@example.com',now()),(b,b||'@example.com',now()),(worker,worker||'@example.com',now());
 INSERT INTO workspace.workspaces(id,name,owner_id) VALUES(w,'Phase09 isolated synthetic',a);
 INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(w,a),(w,b);
 INSERT INTO processing.worker_grants(user_id) VALUES(worker);
 INSERT INTO integrations.github_bridge_keys(key_hash) VALUES(encode(sha256(convert_to(secret,'UTF8')),'hex'));
 claims:=jsonb_build_object('sub',a,'session_id',session_a,'role','authenticated','iat',extract(epoch FROM now())::integer);
 PERFORM set_config('request.jwt.claims',claims::text,true);EXECUTE 'SET LOCAL ROLE authenticated';
 PERFORM public.engram_github('begin',jsonb_build_object('workspace_id',w,'state_hash',state_hash,'request','{}'::jsonb));
 PERFORM public.engram_github('consume',jsonb_build_object('workspace_id',w,'state_hash',state_hash));
 BEGIN
  PERFORM public.engram_github('consume',jsonb_build_object('workspace_id',w,'state_hash',state_hash));RAISE EXCEPTION 'OAuth state replay accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 body:=jsonb_build_object('workspace_id',w,'state_hash',state_hash,'installation_id',9001,'github_user_id',101,'account_login','synthetic',
  'repositories',jsonb_build_array(jsonb_build_object('id',8001,'full_name','synthetic/phase09','prefixes',jsonb_build_array(''),'component','Payments')));
 BEGIN
  PERFORM public.engram_github('connect',body);RAISE EXCEPTION 'Unverified connection accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 PERFORM public.engram_github('connect',body||jsonb_build_object('bridge_key',secret));
 rows:=public.engram_github('list',jsonb_build_object('workspace_id',w));rid:=(rows->0->>'id')::uuid;
 IF rid IS NULL THEN RAISE EXCEPTION 'Verified connection absent'; END IF;
 claims:=jsonb_set(claims,'{sub}',to_jsonb(b));PERFORM set_config('request.jwt.claims',claims::text,true);
 BEGIN
  PERFORM public.engram_github('disconnect',jsonb_build_object('workspace_id',w,'repository_id',rid));RAISE EXCEPTION 'Member disconnected owner integration';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  EXECUTE 'SELECT * FROM integrations.github_states';RAISE EXCEPTION 'Raw authorization states readable';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 claims:=jsonb_set(claims,'{sub}',to_jsonb(worker));PERFORM set_config('request.jwt.claims',claims::text,true);
 job:=public.engram_github_worker('claim');
 body:=jsonb_build_object('job_id',job->>'id','lease_token',job->>'lease_token','lease_version',job->'lease_version');
 rows:=public.engram_github_worker('reserve',body||jsonb_build_object('external_key','file:README.md','external_revision',repeat('c',40),
  'name','phase09-readme.md','byte_size',50,'sha256',repeat('d',64),'locator',jsonb_build_object('commit',repeat('e',40),'path','README.md')));
 sid:=(rows->>'source_id')::uuid;vid:=(rows->>'version_id')::uuid;
 IF NOT integrations.github_storage_access(rows->>'object_path') THEN RAISE EXCEPTION 'Fenced original write denied'; END IF;
 PERFORM public.engram_github_worker('complete_item',body||jsonb_build_object('version_id',vid,'chunks',jsonb_build_array(
  jsonb_build_object('ordinal',0,'text','Synthetic Payments uses RetryGuard.','location','{}'::jsonb,'sha256',repeat('f',64),'estimated_tokens',10))));
 rows:=public.engram_github_worker('seen',body||jsonb_build_object('external_key','file:README.md','external_revision',repeat('c',40)));
 IF rows->>'skip'<>'true' THEN RAISE EXCEPTION 'Unchanged content not deduplicated'; END IF;
 claims:=jsonb_set(claims,'{sub}',to_jsonb(a));PERFORM set_config('request.jwt.claims',claims::text,true);
 IF NOT knowledge.can_read_source(w,sid) THEN RAISE EXCEPTION 'Owner cannot read imported evidence'; END IF;
 EXECUTE 'RESET ROLE';
 UPDATE integrations.github_sources SET locator=jsonb_build_object('path','docs/check.md') WHERE source_id=sid;
 UPDATE integrations.github_repositories SET prefixes='["src"]' WHERE id=rid;
 EXECUTE 'SET LOCAL ROLE authenticated';
 IF knowledge.can_read_source(w,sid) THEN RAISE EXCEPTION 'Narrowed file scope retained evidence'; END IF;
 EXECUTE 'RESET ROLE';UPDATE integrations.github_repositories SET prefixes='[""]' WHERE id=rid;EXECUTE 'SET LOCAL ROLE authenticated';

 PERFORM public.engram_github('sync',jsonb_build_object('workspace_id',w,'repository_id',rid));
 claims:=jsonb_set(claims,'{sub}',to_jsonb(worker));PERFORM set_config('request.jwt.claims',claims::text,true);
 BEGIN
  PERFORM public.engram_github_worker('advance',body||jsonb_build_object('checkpoint','{}'::jsonb));RAISE EXCEPTION 'Old sync lease committed';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 EXECUTE 'RESET ROLE';
 UPDATE integrations.github_repositories SET access_valid_until=clock_timestamp()-interval '1 second' WHERE id=rid;
 EXECUTE 'SET LOCAL ROLE authenticated';claims:=jsonb_set(claims,'{sub}',to_jsonb(a));PERFORM set_config('request.jwt.claims',claims::text,true);
 IF knowledge.can_read_source(w,sid) THEN RAISE EXCEPTION 'Expired provider access check leaked source'; END IF;
 EXECUTE 'RESET ROLE';UPDATE integrations.github_repositories SET access_valid_until=clock_timestamp()+interval '5 minutes' WHERE id=rid;EXECUTE 'SET LOCAL ROLE authenticated';
 claims:=jsonb_set(claims,'{sub}',to_jsonb(b));PERFORM set_config('request.jwt.claims',claims::text,true);
 IF knowledge.can_read_source(w,sid) THEN RAISE EXCEPTION 'Private import visible to member'; END IF;
 body:=jsonb_build_object('delivery_id',delivery,'body_hash',repeat('b',64),'installation_id',9001,'event','push','action','','github_repository_id',8001);
 BEGIN
  PERFORM public.engram_github_delivery(repeat('z',48),body);RAISE EXCEPTION 'Unverified delivery accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 rows:=public.engram_github_delivery(secret,body);
 EXECUTE 'RESET ROLE';SELECT revision INTO rev FROM processing.github_jobs WHERE repository_id=rid;EXECUTE 'SET LOCAL ROLE authenticated';
 rows:=public.engram_github_delivery(secret,body);
 IF rows->>'state'<>'duplicate' THEN RAISE EXCEPTION 'Delivery replay not deduplicated'; END IF;
 EXECUTE 'RESET ROLE';IF (SELECT revision FROM processing.github_jobs WHERE repository_id=rid)<>rev THEN RAISE EXCEPTION 'Duplicate delivery scheduled work'; END IF;EXECUTE 'SET LOCAL ROLE authenticated';
 rows:=public.engram_github_delivery(secret,body||jsonb_build_object('delivery_id',gen_random_uuid(),'event','repository','action','privatized'));
 claims:=jsonb_set(claims,'{sub}',to_jsonb(a));PERFORM set_config('request.jwt.claims',claims::text,true);
 IF knowledge.can_read_source(w,sid) THEN RAISE EXCEPTION 'Repository revocation did not invalidate evidence'; END IF;
 EXECUTE 'RESET ROLE';
 IF EXISTS(SELECT 1 FROM knowledge.chunks WHERE source_id=sid) THEN RAISE EXCEPTION 'Revoked chunks retained'; END IF;
 IF NOT EXISTS(SELECT 1 FROM processing.jobs WHERE version_id=vid AND kind='cleanup') THEN RAISE EXCEPTION 'Original cleanup not queued'; END IF;
END $$;
RESET ROLE;
