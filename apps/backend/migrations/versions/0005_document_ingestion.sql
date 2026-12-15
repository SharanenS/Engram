CREATE SCHEMA knowledge;
CREATE SCHEMA processing;
REVOKE ALL ON SCHEMA knowledge,processing FROM PUBLIC,anon;
GRANT USAGE ON SCHEMA knowledge,processing TO authenticated;

CREATE TABLE knowledge.sources (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id uuid NOT NULL REFERENCES workspace.workspaces(id),
  created_by uuid NOT NULL REFERENCES auth.users(id),
  name text NOT NULL CHECK(length(name) BETWEEN 1 AND 180),
  visibility text NOT NULL DEFAULT 'private' CHECK(visibility IN ('private','workspace')),
  latest_version integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  deleted_at timestamptz,
  UNIQUE(workspace_id,id)
);
CREATE TABLE knowledge.versions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id uuid NOT NULL,
  source_id uuid NOT NULL,
  number integer NOT NULL CHECK(number>0),
  uploaded_by uuid NOT NULL REFERENCES auth.users(id),
  development_data_attested_at timestamptz NOT NULL DEFAULT now(),
  original_name text CHECK(length(original_name) BETWEEN 1 AND 180),
  kind text NOT NULL CHECK(kind IN ('pdf','docx','md','txt')),
  sha256 text CHECK(sha256 ~ '^[a-f0-9]{64}$'),
  byte_size integer NOT NULL CHECK(byte_size BETWEEN 1 AND 10485760),
  object_path text NOT NULL UNIQUE,
  status text NOT NULL DEFAULT 'uploading' CHECK(status IN
    ('uploading','queued','processing','ready','blocked','failed','deleted')),
  error_code text,
  parser_version text,
  created_at timestamptz NOT NULL DEFAULT now(),
  finalized_at timestamptz,
  original_removed_at timestamptz,
  CHECK(status='deleted' OR (sha256 IS NOT NULL AND original_name IS NOT NULL)),
  UNIQUE(workspace_id,source_id,id),
  UNIQUE(source_id,number),
  FOREIGN KEY(workspace_id,source_id) REFERENCES knowledge.sources(workspace_id,id)
);
CREATE TABLE knowledge.chunks (
  workspace_id uuid NOT NULL,
  source_id uuid NOT NULL,
  version_id uuid NOT NULL,
  ordinal integer NOT NULL CHECK(ordinal BETWEEN 0 AND 999),
  text text NOT NULL CHECK(length(text) BETWEEN 1 AND 6000),
  location jsonb NOT NULL,
  sha256 text NOT NULL CHECK(sha256 ~ '^[a-f0-9]{64}$'),
  estimated_tokens integer NOT NULL CHECK(estimated_tokens BETWEEN 1 AND 800),
  PRIMARY KEY(version_id,ordinal),
  FOREIGN KEY(workspace_id,source_id,version_id)
    REFERENCES knowledge.versions(workspace_id,source_id,id) ON DELETE CASCADE
);
CREATE TABLE processing.worker_grants (
  user_id uuid PRIMARY KEY REFERENCES auth.users(id),
  enabled boolean NOT NULL DEFAULT true
);
CREATE TABLE processing.jobs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id uuid NOT NULL,
  source_id uuid NOT NULL,
  version_id uuid NOT NULL,
  requested_by uuid NOT NULL REFERENCES auth.users(id),
  kind text NOT NULL DEFAULT 'parse' CHECK(kind IN ('parse','cleanup')),
  state text NOT NULL DEFAULT 'queued' CHECK(state IN
    ('queued','running','retry_wait','quota_paused','success','failed','cancelled')),
  attempts integer NOT NULL DEFAULT 0,
  manual_retries integer NOT NULL DEFAULT 0,
  lease_version integer NOT NULL DEFAULT 0,
  lease_token uuid,
  lease_owner uuid REFERENCES auth.users(id),
  lease_until timestamptz,
  available_at timestamptz NOT NULL DEFAULT now(),
  error_code text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(version_id,kind),
  FOREIGN KEY(workspace_id,source_id,version_id)
    REFERENCES knowledge.versions(workspace_id,source_id,id)
);
CREATE INDEX sources_library ON knowledge.sources(workspace_id,created_at DESC,id) WHERE deleted_at IS NULL;
CREATE INDEX versions_source ON knowledge.versions(source_id,number DESC);
CREATE INDEX jobs_claim ON processing.jobs(state,available_at,created_at);

CREATE FUNCTION knowledge.can_read_source(w uuid,s uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT EXISTS(SELECT 1 FROM knowledge.sources src WHERE src.id=s AND src.workspace_id=w
  AND src.deleted_at IS NULL AND workspace.is_member(w)
  AND (src.created_by=iam.active_user() OR (src.visibility='workspace'
    AND EXISTS(SELECT 1 FROM knowledge.versions version_row WHERE version_row.source_id=src.id AND version_row.status='ready'))));
$$;
CREATE FUNCTION knowledge.can_manage_source(w uuid,s uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT EXISTS(SELECT 1 FROM knowledge.sources src JOIN workspace.workspaces org ON org.id=w
  WHERE src.id=s AND src.workspace_id=w AND knowledge.can_read_source(w,s)
  AND (src.created_by=iam.active_user() OR org.owner_id=iam.active_user()));
$$;

ALTER TABLE knowledge.sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge.versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge.chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE processing.jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE processing.worker_grants ENABLE ROW LEVEL SECURITY;
CREATE POLICY source_read ON knowledge.sources FOR SELECT TO authenticated
 USING(knowledge.can_read_source(workspace_id,id));
CREATE POLICY version_read ON knowledge.versions FOR SELECT TO authenticated
 USING(knowledge.can_read_source(workspace_id,source_id));
CREATE POLICY chunk_read ON knowledge.chunks FOR SELECT TO authenticated
 USING(knowledge.can_read_source(workspace_id,source_id));
CREATE POLICY job_read ON processing.jobs FOR SELECT TO authenticated
 USING(knowledge.can_read_source(workspace_id,source_id));
REVOKE ALL ON ALL TABLES IN SCHEMA knowledge,processing FROM PUBLIC,anon,authenticated;
GRANT SELECT ON knowledge.sources,knowledge.versions,knowledge.chunks,processing.jobs TO authenticated;

CREATE FUNCTION public.engram_documents(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user(); wid uuid:=(body->>'workspace_id')::uuid;
 sid uuid:=(body->>'source_id')::uuid; vid uuid; src knowledge.sources; ver knowledge.versions;
 page_number integer:=coalesce((body->>'page')::integer,0); result jsonb;
BEGIN
 IF actor IS NULL OR NOT workspace.is_member(wid) THEN
   RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF page_number NOT BETWEEN 0 AND 400 OR length(coalesce(body->>'query',''))>120 THEN
   RAISE EXCEPTION 'Invalid page' USING ERRCODE='22023'; END IF;
 IF command='list' THEN
  SELECT coalesce(jsonb_agg(item),'[]') INTO result FROM (
   SELECT s.id,s.name,s.visibility,s.created_by,s.created_at,s.latest_version,
     v.status,v.kind,v.byte_size,v.error_code,
     EXISTS(SELECT 1 FROM processing.jobs j WHERE j.version_id=v.id AND j.state='quota_paused') AS quota_paused
   FROM knowledge.sources s JOIN knowledge.versions v ON v.source_id=s.id AND v.number=s.latest_version
   WHERE knowledge.can_read_source(wid,s.id) AND s.workspace_id=wid
    AND s.name ILIKE '%'||coalesce(body->>'query','')||'%'
   ORDER BY s.created_at DESC,s.id LIMIT 26 OFFSET page_number*25
  ) item;
  RETURN jsonb_build_object('items',result,'has_more',jsonb_array_length(result)>25);
 END IF;
 IF command='upload_start' THEN
  IF NOT EXISTS(SELECT 1 FROM storage.buckets WHERE id='engram-documents' AND public=false) THEN
   RAISE EXCEPTION 'Private bucket required' USING ERRCODE='42501'; END IF;
  -- Serialize reservations and deduplication per workspace, not across tenants.
  PERFORM pg_advisory_xact_lock(8364623);
  PERFORM 1 FROM workspace.workspaces WHERE id=wid FOR UPDATE;
  PERFORM 1 FROM workspace.memberships WHERE workspace_id=wid AND user_id=actor FOR KEY SHARE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Membership changed' USING ERRCODE='42501'; END IF;
  IF body->>'development_data' IS DISTINCT FROM 'true'
    OR body->>'visibility' NOT IN ('private','workspace')
    OR body->>'kind' NOT IN ('pdf','docx','md','txt')
    OR length(coalesce(body->>'name','')) NOT BETWEEN 1 AND 180
    OR (body->>'byte_size')::integer NOT BETWEEN 1 AND 10485760
    OR coalesce(body->>'sha256','') !~ '^[a-f0-9]{64}$' THEN
    RAISE EXCEPTION 'Invalid upload' USING ERRCODE='22023'; END IF;
  IF pg_database_size(current_database())>=419430400 OR
    (SELECT coalesce(sum(byte_size),0) FROM knowledge.versions WHERE original_removed_at IS NULL)+
      (body->>'byte_size')::integer>524288000 THEN
    RAISE EXCEPTION 'Capacity pause' USING ERRCODE='PT429'; END IF;
  IF (SELECT count(*) FROM processing.jobs WHERE (workspace_id=wid OR requested_by=actor)
      AND state IN ('queued','running','retry_wait','quota_paused'))>=20 THEN
    RAISE EXCEPTION 'Queue full' USING ERRCODE='PT429'; END IF;
  IF sid IS NULL THEN
   SELECT s.* INTO src FROM knowledge.sources s JOIN knowledge.versions v
    ON v.source_id=s.id AND v.number=s.latest_version
    WHERE s.workspace_id=wid AND s.created_by=actor AND s.deleted_at IS NULL
     AND s.visibility=body->>'visibility' AND v.sha256=body->>'sha256'
     AND v.kind=body->>'kind' AND v.byte_size=(body->>'byte_size')::integer
     AND v.status IN ('uploading','queued','processing','ready','blocked') LIMIT 1;
   IF FOUND THEN
    SELECT * INTO ver FROM knowledge.versions WHERE source_id=src.id AND number=src.latest_version;
    IF ver.status='uploading' THEN
     RETURN jsonb_build_object('source_id',src.id,'version_id',ver.id,'object_path',ver.object_path,'reused',false);
    END IF;
    RETURN jsonb_build_object('source_id',src.id,'reused',true);
   END IF;
   INSERT INTO knowledge.sources(workspace_id,created_by,name,visibility)
    VALUES(wid,actor,body->>'name',body->>'visibility') RETURNING * INTO src;
   sid:=src.id;
  ELSE
   SELECT * INTO src FROM knowledge.sources WHERE id=sid AND workspace_id=wid FOR UPDATE;
   IF NOT FOUND OR NOT knowledge.can_manage_source(wid,sid) THEN
    RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
   SELECT * INTO ver FROM knowledge.versions WHERE source_id=sid AND number=src.latest_version;
   IF ver.sha256=body->>'sha256' AND ver.kind=body->>'kind' AND ver.byte_size=(body->>'byte_size')::integer AND ver.status IN ('queued','processing','ready','blocked') THEN
    RETURN jsonb_build_object('source_id',sid,'reused',true); END IF;
   IF ver.status='uploading' AND ver.uploaded_by=actor AND ver.sha256=body->>'sha256' AND ver.kind=body->>'kind' AND ver.byte_size=(body->>'byte_size')::integer THEN
    RETURN jsonb_build_object('source_id',sid,'version_id',ver.id,'object_path',ver.object_path,'reused',false);
   END IF;
   IF ver.status IN ('uploading','queued','processing') THEN
    RAISE EXCEPTION 'Version already processing' USING ERRCODE='55000'; END IF;
  END IF;
  vid:=gen_random_uuid();
  INSERT INTO knowledge.versions(id,workspace_id,source_id,number,uploaded_by,original_name,kind,sha256,byte_size,object_path)
   VALUES(vid,wid,sid,src.latest_version+1,actor,body->>'name',body->>'kind',body->>'sha256',(body->>'byte_size')::integer,
    wid::text||'/'||sid::text||'/'||vid::text||'.'||(body->>'kind')) RETURNING * INTO ver;
  UPDATE knowledge.sources SET latest_version=ver.number WHERE id=sid;
  INSERT INTO processing.jobs(workspace_id,source_id,version_id,requested_by) VALUES(wid,sid,vid,actor);
  RETURN jsonb_build_object('source_id',sid,'version_id',vid,'object_path',ver.object_path,'reused',false);
 END IF;
 IF sid IS NULL OR NOT knowledge.can_read_source(wid,sid) THEN
  RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 SELECT * INTO src FROM knowledge.sources WHERE id=sid AND workspace_id=wid FOR UPDATE;
 IF NOT FOUND OR NOT knowledge.can_read_source(wid,sid) THEN RAISE EXCEPTION 'Access changed' USING ERRCODE='42501'; END IF;
 IF command='detail' THEN
  vid:=nullif(body->>'version_id','')::uuid;
  SELECT * INTO ver FROM knowledge.versions WHERE source_id=sid
   AND (id=vid OR (vid IS NULL AND number=src.latest_version));
  IF NOT FOUND THEN RAISE EXCEPTION 'Version unavailable' USING ERRCODE='42501'; END IF;
  RETURN jsonb_build_object('source',to_jsonb(src),'version',to_jsonb(ver)-'object_path',
   'versions',(SELECT coalesce(jsonb_agg(jsonb_build_object('id',id,'number',number,'status',status)
     ORDER BY number DESC),'[]') FROM knowledge.versions WHERE source_id=sid),
   'chunks',(SELECT coalesce(jsonb_agg(c ORDER BY c.ordinal),'[]') FROM
     (SELECT ordinal,text,location,estimated_tokens,sha256 FROM knowledge.chunks
       WHERE version_id=ver.id ORDER BY ordinal LIMIT 20 OFFSET page_number*20) c),
   'chunk_count',(SELECT count(*) FROM knowledge.chunks WHERE version_id=ver.id),
   'can_manage',knowledge.can_manage_source(wid,sid),
   'can_retry',((ver.status='failed' AND ver.error_code IN ('storage_unavailable','worker_error','attempts_exhausted','permission_revoked')) OR ver.error_code='capacity_pause') AND ver.finalized_at IS NOT NULL);
 END IF;
 IF command='original' THEN
  SELECT * INTO ver FROM knowledge.versions WHERE source_id=sid AND
    (id=nullif(body->>'version_id','')::uuid OR (body->>'version_id' IS NULL AND number=src.latest_version));
  IF NOT FOUND OR ver.finalized_at IS NULL OR ver.status='deleted' THEN
   RAISE EXCEPTION 'Original unavailable' USING ERRCODE='42501'; END IF;
  RETURN jsonb_build_object('object_path',ver.object_path,'name',ver.original_name,'kind',ver.kind,'byte_size',ver.byte_size,'sha256',ver.sha256);
 END IF;
 IF NOT knowledge.can_manage_source(wid,sid) THEN
  RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command='upload_finish' THEN
  UPDATE knowledge.versions SET status='queued',finalized_at=now()
   WHERE source_id=sid AND id=(body->>'version_id')::uuid AND status='uploading';
 ELSIF command='retry' THEN
  IF pg_database_size(current_database())>=419430400 THEN RAISE EXCEPTION 'Capacity pause' USING ERRCODE='PT429'; END IF;
  UPDATE processing.jobs SET state='queued',attempts=0,requested_by=actor,manual_retries=manual_retries+1,
   lease_token=NULL,lease_until=NULL,lease_version=lease_version+1,error_code=NULL,available_at=now()
   WHERE version_id IN (SELECT id FROM knowledge.versions WHERE source_id=sid
    AND number=src.latest_version AND finalized_at IS NOT NULL AND (status='failed' OR error_code='capacity_pause'))
    AND kind='parse' AND state IN ('failed','quota_paused') AND manual_retries<3;
  IF NOT FOUND THEN RAISE EXCEPTION 'Retry unavailable' USING ERRCODE='55000'; END IF;
  UPDATE knowledge.versions SET status='queued',error_code=NULL WHERE source_id=sid AND number=src.latest_version;
 ELSIF command='visibility' THEN
  IF src.created_by<>actor OR body->>'visibility' NOT IN ('private','workspace') THEN
   RAISE EXCEPTION 'Visibility denied' USING ERRCODE='42501'; END IF;
  UPDATE knowledge.sources SET visibility=body->>'visibility' WHERE id=sid;
 ELSIF command='delete' THEN
  UPDATE knowledge.sources SET deleted_at=now(),name='[deleted]' WHERE id=sid;
  UPDATE processing.jobs SET state='cancelled',lease_version=lease_version+1,lease_token=NULL
   WHERE source_id=sid AND kind='parse' AND state NOT IN ('success','failed','cancelled');
  INSERT INTO processing.jobs(workspace_id,source_id,version_id,requested_by,kind)
   SELECT wid,sid,id,actor,'cleanup' FROM knowledge.versions WHERE source_id=sid
   ON CONFLICT(version_id,kind) DO NOTHING;
  DELETE FROM knowledge.chunks WHERE source_id=sid;
 ELSE RAISE EXCEPTION 'Unknown command' USING ERRCODE='22023'; END IF;
 RETURN jsonb_build_object('source_id',sid,'saved',true);
END $$;

CREATE FUNCTION public.engram_worker(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user(); job processing.jobs; ver knowledge.versions;
 candidate uuid; chunks jsonb:=body->'chunks'; error_name text;
BEGIN
 IF actor IS NULL OR NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled) THEN
  RAISE EXCEPTION 'Worker access denied' USING ERRCODE='42501'; END IF;
 IF command='retry_cleanup' THEN
  UPDATE processing.jobs SET state='queued',attempts=0,manual_retries=manual_retries+1,
   lease_version=lease_version+1,lease_token=NULL,lease_until=NULL,available_at=now()
   WHERE id=(body->>'job_id')::uuid AND kind='cleanup' AND state='failed' AND manual_retries<3;
  IF NOT FOUND THEN RAISE EXCEPTION 'Cleanup retry unavailable' USING ERRCODE='55000'; END IF;
  RETURN jsonb_build_object('saved',true);
 END IF;
 IF command='claim' THEN
  DELETE FROM processing.jobs WHERE state='success' AND updated_at<clock_timestamp()-interval '30 days';
  UPDATE processing.jobs j SET state='failed',error_code='permission_revoked',
   lease_version=lease_version+1,lease_token=NULL,lease_until=NULL
   WHERE j.kind='parse' AND j.state IN ('queued','running','retry_wait','quota_paused')
    AND NOT EXISTS(SELECT 1 FROM workspace.memberships m
      WHERE m.workspace_id=j.workspace_id AND m.user_id=j.requested_by)
     OR (j.kind='parse' AND j.state IN ('queued','running','retry_wait','quota_paused') AND EXISTS(SELECT 1 FROM knowledge.sources s WHERE s.id=j.source_id AND s.visibility='private' AND s.created_by<>j.requested_by));
  UPDATE knowledge.versions v SET status='failed',error_code='permission_revoked'
   WHERE v.status IN ('queued','processing') AND EXISTS(SELECT 1 FROM processing.jobs j
    WHERE j.version_id=v.id AND j.error_code='permission_revoked');
  -- Recover abandoned uploads and their possibly orphaned private objects.
  UPDATE knowledge.versions SET status='failed',error_code='upload_incomplete'
   WHERE status='uploading' AND created_at<now()-interval '30 minutes';
  UPDATE processing.jobs j SET kind='cleanup',state='queued'
   WHERE j.kind='parse' AND j.state='queued' AND EXISTS(SELECT 1 FROM knowledge.versions v
    WHERE v.id=j.version_id AND v.error_code='upload_incomplete');
  -- Expired claims are fenced on every re-claim; terminal failures remain inspectable.
  UPDATE processing.jobs SET state='failed',error_code='attempts_exhausted',lease_token=NULL
   WHERE state='running' AND lease_until<clock_timestamp() AND attempts>=3;
  UPDATE knowledge.versions v SET status='failed',error_code='attempts_exhausted'
   WHERE v.status IN ('processing','queued') AND EXISTS(SELECT 1 FROM processing.jobs j
    WHERE j.version_id=v.id AND j.kind='parse' AND j.state='failed');
  SELECT j.id INTO candidate FROM processing.jobs j JOIN knowledge.versions v ON v.id=j.version_id
   JOIN knowledge.sources s ON s.id=j.source_id
   WHERE ((j.state IN ('queued','retry_wait') AND j.available_at<=now()) OR
     (j.state='running' AND j.lease_until<clock_timestamp() AND j.attempts<3))
    AND (j.kind='cleanup' OR (s.deleted_at IS NULL AND v.finalized_at IS NOT NULL AND (s.visibility='workspace' OR s.created_by=j.requested_by)
     AND EXISTS(SELECT 1 FROM workspace.memberships m WHERE m.workspace_id=j.workspace_id AND m.user_id=j.requested_by)))
   ORDER BY (j.kind='cleanup') DESC,j.created_at FOR UPDATE OF j SKIP LOCKED LIMIT 1;
  IF candidate IS NULL THEN RETURN NULL; END IF;
  UPDATE processing.jobs SET state='running',attempts=attempts+1,lease_version=lease_version+1,
   lease_token=gen_random_uuid(),lease_owner=actor,lease_until=clock_timestamp()+interval '90 seconds',updated_at=now()
   WHERE id=candidate RETURNING * INTO job;
  SELECT * INTO ver FROM knowledge.versions WHERE id=job.version_id;
  IF job.kind='parse' THEN UPDATE knowledge.versions SET status='processing' WHERE id=ver.id; END IF;
  RETURN to_jsonb(job)||jsonb_build_object('object_path',ver.object_path,'sha256',ver.sha256,'format',ver.kind,'original_name',ver.original_name,'byte_size',ver.byte_size);
 END IF;
 SELECT source_id INTO candidate FROM processing.jobs WHERE id=(body->>'job_id')::uuid;
 -- Match deletion's source-before-job lock order.
 PERFORM 1 FROM knowledge.sources WHERE id=candidate FOR UPDATE;
 SELECT * INTO job FROM processing.jobs WHERE id=(body->>'job_id')::uuid FOR UPDATE;
 IF NOT FOUND OR job.state<>'running' OR job.lease_owner<>actor OR job.lease_until<=clock_timestamp()
  OR job.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid
  OR job.lease_version IS DISTINCT FROM (body->>'lease_version')::integer THEN
  RAISE EXCEPTION 'Stale claim' USING ERRCODE='42501'; END IF;
 SELECT * INTO ver FROM knowledge.versions WHERE id=job.version_id;
 IF command='complete' AND job.kind='parse' THEN
  PERFORM 1 FROM knowledge.sources WHERE id=job.source_id AND deleted_at IS NULL FOR UPDATE;
  IF NOT FOUND OR NOT EXISTS(SELECT 1 FROM workspace.memberships WHERE workspace_id=job.workspace_id
    AND user_id=job.requested_by) OR NOT EXISTS(SELECT 1 FROM knowledge.sources s WHERE s.id=job.source_id AND (s.visibility='workspace' OR s.created_by=job.requested_by)) THEN RAISE EXCEPTION 'Source revoked' USING ERRCODE='42501'; END IF;
  IF pg_database_size(current_database())>=471859200 THEN
   UPDATE processing.jobs SET state='quota_paused',error_code='capacity_pause',lease_token=NULL WHERE id=job.id;
   UPDATE knowledge.versions SET status='queued',error_code='capacity_pause' WHERE id=ver.id;
   RETURN jsonb_build_object('paused',true); END IF;
  IF jsonb_typeof(chunks) IS DISTINCT FROM 'array' OR jsonb_array_length(chunks) NOT BETWEEN 1 AND 1000
   OR length(chunks::text)>6000000 THEN RAISE EXCEPTION 'Invalid chunks' USING ERRCODE='22023'; END IF;
  DELETE FROM knowledge.chunks WHERE version_id=ver.id;
  INSERT INTO knowledge.chunks(workspace_id,source_id,version_id,ordinal,text,location,sha256,estimated_tokens)
   SELECT job.workspace_id,job.source_id,ver.id,(item->>'ordinal')::integer,item->>'text',item->'location',
    item->>'sha256',(item->>'estimated_tokens')::integer FROM jsonb_array_elements(chunks) item;
  UPDATE knowledge.versions SET status='ready',error_code=NULL,parser_version='phase03-v1' WHERE id=ver.id;
 ELSIF command='complete' AND job.kind='cleanup' THEN
  DELETE FROM knowledge.chunks WHERE version_id=ver.id;
  IF EXISTS(SELECT 1 FROM knowledge.sources WHERE id=job.source_id AND deleted_at IS NOT NULL) THEN
   UPDATE knowledge.versions SET status='deleted',object_path='deleted/'||id::text,
     original_name=NULL,sha256=NULL,original_removed_at=clock_timestamp() WHERE id=ver.id;
  ELSE
   UPDATE knowledge.versions SET status='failed',object_path='deleted/'||id::text,
     original_removed_at=clock_timestamp() WHERE id=ver.id;
  END IF;
 ELSIF command='fail' THEN
  error_name:=body->>'error_code';
  IF error_name NOT IN ('secret_detected','unsupported','encrypted','no_text','parser_limits','invalid_document',
    'hash_mismatch','storage_unavailable','worker_error') THEN error_name:='worker_error'; END IF;
  UPDATE processing.jobs SET state=CASE WHEN error_name IN ('storage_unavailable','worker_error') AND attempts<3
    THEN 'retry_wait' ELSE 'failed' END,error_code=error_name,lease_token=NULL,
    available_at=now()+interval '30 seconds'*attempts,updated_at=now() WHERE id=job.id;
  UPDATE knowledge.versions SET status=CASE WHEN error_name='secret_detected' THEN 'blocked'
   WHEN error_name IN ('storage_unavailable','worker_error') AND job.attempts<3 THEN 'queued' ELSE 'failed' END,
   error_code=error_name WHERE id=ver.id AND job.kind='parse';
  RETURN jsonb_build_object('saved',true);
 ELSE RAISE EXCEPTION 'Invalid worker command' USING ERRCODE='22023'; END IF;
 UPDATE processing.jobs SET state='success',lease_token=NULL,lease_until=NULL,error_code=NULL,updated_at=now() WHERE id=job.id;
 RETURN jsonb_build_object('saved',true);
END $$;

CREATE FUNCTION knowledge.storage_access(object_name text,operation text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT EXISTS(SELECT 1 FROM knowledge.versions v JOIN knowledge.sources s ON s.id=v.source_id
  WHERE v.object_path=object_name AND (
   (operation='insert' AND v.uploaded_by=iam.active_user() AND s.deleted_at IS NULL
    AND knowledge.can_manage_source(s.workspace_id,s.id) AND v.status='uploading' AND v.finalized_at IS NULL)
   OR (operation='read' AND knowledge.can_read_source(s.workspace_id,s.id)
    AND ((v.uploaded_by=iam.active_user() AND (v.finalized_at IS NOT NULL OR v.status='uploading'))
     OR v.status='ready'))
   OR (EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=iam.active_user() AND enabled)
    AND EXISTS(SELECT 1 FROM processing.jobs j WHERE j.version_id=v.id AND j.lease_owner=iam.active_user()
     AND j.state='running' AND j.lease_until>clock_timestamp() AND ((operation='read' AND (j.kind='cleanup' OR (j.kind='parse' AND s.deleted_at IS NULL)))
       OR (operation='delete' AND j.kind='cleanup'))))));
$$;
-- Bucket creation/deletion and object writes always use Storage API, never metadata DML.
CREATE POLICY engram_document_insert ON storage.objects FOR INSERT TO authenticated
 WITH CHECK(bucket_id='engram-documents' AND knowledge.storage_access(name,'insert'));
CREATE POLICY engram_document_read ON storage.objects FOR SELECT TO authenticated
 USING(bucket_id='engram-documents' AND knowledge.storage_access(name,'read'));
CREATE POLICY engram_document_delete ON storage.objects FOR DELETE TO authenticated
 USING(bucket_id='engram-documents' AND knowledge.storage_access(name,'delete'));
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA knowledge FROM PUBLIC,anon;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA knowledge TO authenticated;
REVOKE ALL ON FUNCTION public.engram_documents(text,jsonb),public.engram_worker(text,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.engram_documents(text,jsonb),public.engram_worker(text,jsonb) TO authenticated;
