-- Synthetic role/RLS contract only. Run inside BEGIN/ROLLBACK, never as app runtime.
DO $contract$
DECLARE a uuid:=gen_random_uuid(); b uuid:=gen_random_uuid(); worker_id uuid:=gen_random_uuid();
 sa uuid:=gen_random_uuid(); sb uuid:=gen_random_uuid(); sw uuid:=gen_random_uuid();
 wa uuid; wb uuid; source_id uuid; v1 uuid; v2 uuid; payload jsonb; intent jsonb;
 old_claim jsonb; claim jsonb; chunk_data jsonb;
BEGIN
 INSERT INTO auth.users(id,email,email_confirmed_at) VALUES
  (a,a::text||'@example.com',now()),(b,b::text||'@example.com',now()),(worker_id,worker_id::text||'@example.com',now());
 INSERT INTO processing.worker_grants(user_id) VALUES(worker_id);
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 wa:=(public.engram_workspace('create','{"name":"Document A"}')->>'id')::uuid;
 payload:=public.engram_settings_context(jsonb_build_object('workspace_id',wa));
 IF jsonb_array_length(payload->'settings'->'members')<>1 THEN RAISE EXCEPTION 'Settings context'; END IF;
 intent:=jsonb_build_object('workspace_id',wa,'name','Synthetic.md','visibility','private',
   'kind','md','sha256',repeat('a',64),'byte_size',10,'development_data',true);
 RESET ROLE;
 UPDATE storage.buckets SET public=true WHERE id='engram-documents';
 SET LOCAL ROLE authenticated;
 BEGIN
  PERFORM public.engram_documents('upload_start',intent); RAISE EXCEPTION 'Public bucket upload accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 RESET ROLE;
 UPDATE storage.buckets SET public=false WHERE id='engram-documents';
 SET LOCAL ROLE authenticated;
 payload:=public.engram_documents('upload_start',intent);
 source_id:=(payload->>'source_id')::uuid;v1:=(payload->>'version_id')::uuid;
 IF public.engram_documents('upload_start',intent)->>'version_id'<>v1::text THEN RAISE EXCEPTION 'Pending upload not idempotent'; END IF;
 INSERT INTO storage.objects(bucket_id,name) VALUES('engram-documents',payload->>'object_path');
 BEGIN
  INSERT INTO storage.objects(bucket_id,name) VALUES('engram-documents','arbitrary/path.txt');
  RAISE EXCEPTION 'Arbitrary upload accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 PERFORM public.engram_documents('upload_finish',jsonb_build_object('workspace_id',wa,'source_id',source_id,'version_id',v1));
 IF public.engram_documents('upload_start',intent)->>'reused'<>'true' THEN RAISE EXCEPTION 'Dedup'; END IF;
 BEGIN
  PERFORM public.engram_worker('claim');RAISE EXCEPTION 'Member became worker';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 RESET ROLE;
 INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(wa,b);
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',b,'session_id',sb,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 wb:=(public.engram_workspace('create','{"name":"Document B"}')->>'id')::uuid;
 IF (SELECT count(*) FROM knowledge.sources WHERE id=source_id)<>0 THEN RAISE EXCEPTION 'Private source RLS'; END IF;
 IF (SELECT count(*) FROM storage.objects WHERE bucket_id='engram-documents')<>0 THEN RAISE EXCEPTION 'Private object RLS'; END IF;
 BEGIN
  PERFORM public.engram_documents('detail',jsonb_build_object('workspace_id',wa,'source_id',source_id));
  RAISE EXCEPTION 'Private source leak';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  INSERT INTO knowledge.sources(workspace_id,created_by,name) VALUES(wb,b,'Forbidden');
  RAISE EXCEPTION 'Direct source mutation';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 payload:=public.engram_settings_context(jsonb_build_object('workspace_id',wa));
 IF payload->'settings'->'invitations'<>'[]'::jsonb THEN RAISE EXCEPTION 'Member invite leak'; END IF;
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',worker_id,'session_id',sw,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 old_claim:=public.engram_worker('claim');
 IF old_claim->>'version_id'<>v1::text OR (SELECT count(*) FROM storage.objects WHERE bucket_id='engram-documents')<>1 THEN
  RAISE EXCEPTION 'Worker claim/object scope'; END IF;
 RESET ROLE;
 UPDATE processing.jobs SET lease_until=now()-interval '1 second' WHERE id=(old_claim->>'id')::uuid;
 SET LOCAL ROLE authenticated;
 claim:=public.engram_worker('claim');
 chunk_data:=jsonb_build_array(jsonb_build_object('ordinal',0,'text','Synthetic evidence','location',jsonb_build_object('heading','Synthetic','start',0,'end',18),'sha256',repeat('b',64),'estimated_tokens',5));
 BEGIN
  PERFORM public.engram_worker('complete',jsonb_build_object('job_id',old_claim->>'id','lease_token',old_claim->>'lease_token','lease_version',old_claim->'lease_version','chunks',chunk_data));
  RAISE EXCEPTION 'Expired claim finalized';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  PERFORM public.engram_worker('complete',jsonb_build_object('job_id',claim->>'id','lease_token',claim->>'lease_token','chunks',chunk_data));
  RAISE EXCEPTION 'Missing fence accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 PERFORM public.engram_worker('complete',jsonb_build_object('job_id',claim->>'id','lease_token',claim->>'lease_token','lease_version',claim->'lease_version','chunks',chunk_data));
 IF (SELECT count(*) FROM storage.objects WHERE bucket_id='engram-documents')<>0 THEN RAISE EXCEPTION 'Worker retained access after lease'; END IF;
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 payload:=public.engram_documents('detail',jsonb_build_object('workspace_id',wa,'source_id',source_id));
 IF (payload->>'chunk_count')::integer<>1 OR payload->'version'->>'status'<>'ready' THEN RAISE EXCEPTION 'Persisted chunks'; END IF;
 PERFORM public.engram_documents('visibility',jsonb_build_object('workspace_id',wa,'source_id',source_id,'visibility','workspace'));
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',b,'session_id',sb,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 PERFORM public.engram_documents('detail',jsonb_build_object('workspace_id',wa,'source_id',source_id));
 BEGIN
  PERFORM public.engram_documents('detail',jsonb_build_object('workspace_id',wb,'source_id',source_id));
  RAISE EXCEPTION 'Cross-workspace source access';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 payload:=public.engram_documents('upload_start',intent||jsonb_build_object('source_id',source_id,'sha256',repeat('c',64)));
 v2:=(payload->>'version_id')::uuid;
 INSERT INTO storage.objects(bucket_id,name) VALUES('engram-documents',payload->>'object_path');
 PERFORM public.engram_documents('upload_finish',jsonb_build_object('workspace_id',wa,'source_id',source_id,'version_id',v2));
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',worker_id,'session_id',sw,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 claim:=public.engram_worker('claim');
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 PERFORM public.engram_documents('delete',jsonb_build_object('workspace_id',wa,'source_id',source_id));
 BEGIN
  PERFORM public.engram_documents('detail',jsonb_build_object('workspace_id',wa,'source_id',source_id));
  RAISE EXCEPTION 'Deleted source readable';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 IF (SELECT count(*) FROM storage.objects WHERE bucket_id='engram-documents')<>0 THEN RAISE EXCEPTION 'Deleted original readable'; END IF;
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',worker_id,'session_id',sw,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 BEGIN
  PERFORM public.engram_worker('complete',jsonb_build_object('job_id',claim->>'id','lease_token',claim->>'lease_token','lease_version',claim->'lease_version','chunks',chunk_data));
  RAISE EXCEPTION 'Deleted source resurrected';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 FOR counter IN 1..2 LOOP
  claim:=public.engram_worker('claim');
  IF claim->>'kind'<>'cleanup' THEN RAISE EXCEPTION 'Cleanup not prioritized'; END IF;
  DELETE FROM storage.objects WHERE bucket_id='engram-documents' AND name=claim->>'object_path';
  IF NOT FOUND THEN RAISE EXCEPTION 'Cleanup could not delete private object'; END IF;
  PERFORM public.engram_worker('complete',jsonb_build_object('job_id',claim->>'id','lease_token',claim->>'lease_token','lease_version',claim->'lease_version'));
 END LOOP;
 RESET ROLE;
 IF EXISTS(SELECT 1 FROM knowledge.chunks WHERE version_id IN (v1,v2)) THEN RAISE EXCEPTION 'Deleted chunks remain'; END IF;
 IF EXISTS(SELECT 1 FROM knowledge.versions WHERE id IN (v1,v2) AND status<>'deleted') THEN
  RAISE EXCEPTION 'Cleanup metadata incomplete'; END IF;
 -- A workspace owner can version a member's shared source, but cannot keep
 -- processing/reading it if that member subsequently makes the source private.
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',b,'session_id',sb,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 intent:=intent||jsonb_build_object('name','Member shared.md','visibility','workspace','sha256',repeat('d',64));
 payload:=public.engram_documents('upload_start',intent);
 source_id:=(payload->>'source_id')::uuid;v1:=(payload->>'version_id')::uuid;
 INSERT INTO storage.objects(bucket_id,name) VALUES('engram-documents',payload->>'object_path');
 PERFORM public.engram_documents('upload_finish',jsonb_build_object('workspace_id',wa,'source_id',source_id,'version_id',v1));
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',worker_id,'session_id',sw,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 claim:=public.engram_worker('claim');
 PERFORM public.engram_worker('complete',jsonb_build_object('job_id',claim->>'id','lease_token',claim->>'lease_token','lease_version',claim->'lease_version','chunks',chunk_data));
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 payload:=public.engram_documents('upload_start',intent||jsonb_build_object('source_id',source_id,'sha256',repeat('e',64),'name','Owner revision.md'));
 v2:=(payload->>'version_id')::uuid;
 INSERT INTO storage.objects(bucket_id,name) VALUES('engram-documents',payload->>'object_path');
 IF NOT EXISTS(SELECT 1 FROM storage.objects WHERE name=payload->>'object_path') THEN RAISE EXCEPTION 'Version uploader cannot read pending original'; END IF;
 PERFORM public.engram_documents('upload_finish',jsonb_build_object('workspace_id',wa,'source_id',source_id,'version_id',v2));
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',b,'session_id',sb,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 PERFORM public.engram_documents('visibility',jsonb_build_object('workspace_id',wa,'source_id',source_id,'visibility','private'));
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 BEGIN PERFORM public.engram_documents('detail',jsonb_build_object('workspace_id',wa,'source_id',source_id));RAISE EXCEPTION 'Owner retained private access';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 RESET ROLE;
 PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',worker_id,'session_id',sw,'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
 SET LOCAL ROLE authenticated;
 IF public.engram_worker('claim') IS NOT NULL THEN RAISE EXCEPTION 'Revoked source work claimed'; END IF;
 RESET ROLE;
 IF NOT EXISTS(SELECT 1 FROM processing.jobs WHERE version_id=v2 AND state='failed' AND error_code='permission_revoked') THEN RAISE EXCEPTION 'Revoked work not settled'; END IF;
 UPDATE processing.worker_grants SET enabled=false WHERE user_id=worker_id;
 SET LOCAL ROLE authenticated;
 BEGIN PERFORM public.engram_worker('claim');RAISE EXCEPTION 'Revoked worker accepted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 RESET ROLE;
END $contract$;
