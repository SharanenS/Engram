CREATE SCHEMA integrations;
REVOKE ALL ON SCHEMA integrations FROM PUBLIC,anon,authenticated;
CREATE TABLE integrations.github_bridge_keys (
 key_hash text PRIMARY KEY CHECK(key_hash ~ '^[a-f0-9]{64}$'), enabled boolean NOT NULL DEFAULT true
);
CREATE TABLE integrations.github_states (
 state_hash text PRIMARY KEY CHECK(state_hash ~ '^[a-f0-9]{64}$'),
 user_id uuid NOT NULL REFERENCES auth.users(id),workspace_id uuid NOT NULL REFERENCES workspace.workspaces(id),
 session_id uuid NOT NULL,request jsonb NOT NULL CHECK(pg_column_size(request)<5000),
 expires_at timestamptz NOT NULL DEFAULT clock_timestamp()+interval '10 minutes',used_at timestamptz
);
CREATE TABLE integrations.github_connections (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),workspace_id uuid NOT NULL REFERENCES workspace.workspaces(id),
 created_by uuid NOT NULL REFERENCES auth.users(id),installation_id bigint NOT NULL UNIQUE CHECK(installation_id>0),
 github_user_id bigint NOT NULL CHECK(github_user_id>0),account_login text NOT NULL CHECK(length(account_login)<=100),
 active boolean NOT NULL DEFAULT true,reason text,created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE integrations.github_repositories (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),connection_id uuid NOT NULL REFERENCES integrations.github_connections(id),
 github_id bigint NOT NULL CHECK(github_id>0),full_name text NOT NULL CHECK(full_name ~ '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'),
 prefixes jsonb NOT NULL DEFAULT '[""]',component text NOT NULL DEFAULT '' CHECK(length(component)<=80),
 active boolean NOT NULL DEFAULT true,reason text,last_commit text,last_synced_at timestamptz,
access_valid_until timestamptz NOT NULL DEFAULT clock_timestamp()+interval '5 minutes',
 UNIQUE(connection_id,github_id),CHECK(jsonb_typeof(prefixes)='array' AND jsonb_array_length(prefixes) BETWEEN 1 AND 5)
);
CREATE TABLE processing.github_jobs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),repository_id uuid NOT NULL UNIQUE REFERENCES integrations.github_repositories(id),
 state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','running','paused','success','failed','cancelled')),
 revision bigint NOT NULL DEFAULT 1,lease_version integer NOT NULL DEFAULT 0,lease_token uuid,lease_owner uuid,
 lease_until timestamptz,available_at timestamptz NOT NULL DEFAULT now(),failures integer NOT NULL DEFAULT 0,
 checkpoint jsonb NOT NULL DEFAULT '{}' CHECK(pg_column_size(checkpoint)<60000),error_code text,updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE integrations.github_sources (
 source_id uuid PRIMARY KEY REFERENCES knowledge.sources(id),repository_id uuid NOT NULL REFERENCES integrations.github_repositories(id),
 external_key text NOT NULL CHECK(length(external_key) BETWEEN 1 AND 400),external_revision text NOT NULL DEFAULT '',
 retired_upstream boolean NOT NULL DEFAULT false,
 locator jsonb NOT NULL DEFAULT '{}' CHECK(pg_column_size(locator)<5000),UNIQUE(repository_id,external_key)
);
CREATE TABLE integrations.github_snapshots (
 version_id uuid PRIMARY KEY REFERENCES knowledge.versions(id) ON DELETE CASCADE,
 source_id uuid NOT NULL REFERENCES knowledge.sources(id),repository_id uuid NOT NULL REFERENCES integrations.github_repositories(id),
 external_revision text NOT NULL CHECK(length(external_revision) BETWEEN 1 AND 150),locator jsonb NOT NULL CHECK(pg_column_size(locator)<5000),
 job_id uuid NOT NULL REFERENCES processing.github_jobs(id),lease_version integer NOT NULL
);
CREATE TABLE integrations.github_deliveries (
 delivery_id uuid PRIMARY KEY,body_hash text NOT NULL CHECK(body_hash ~ '^[a-f0-9]{64}$'),
 installation_id bigint,event text NOT NULL CHECK(length(event)<=50),action text NOT NULL CHECK(length(action)<=50),
 repository_id bigint,received_at timestamptz NOT NULL DEFAULT now(),outcome text NOT NULL
);
CREATE INDEX github_delivery_retention ON integrations.github_deliveries(received_at);
DO $$ DECLARE name text; BEGIN
 FOREACH name IN ARRAY ARRAY['github_bridge_keys','github_states','github_connections','github_repositories','github_sources','github_snapshots','github_deliveries'] LOOP
  EXECUTE format('ALTER TABLE integrations.%I ENABLE ROW LEVEL SECURITY',name);
 END LOOP;
END $$;
ALTER TABLE processing.github_jobs ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA integrations FROM PUBLIC,anon,authenticated;
REVOKE ALL ON processing.github_jobs FROM PUBLIC,anon,authenticated;

CREATE FUNCTION integrations.bridge_allowed(secret text) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT length(secret) BETWEEN 32 AND 200 AND EXISTS(SELECT 1 FROM integrations.github_bridge_keys
 WHERE enabled AND key_hash=encode(sha256(convert_to(secret,'UTF8')),'hex'));
$$;
CREATE FUNCTION integrations.queue_repository(rid uuid) RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path='' AS $$
 INSERT INTO processing.github_jobs(repository_id) VALUES(rid) ON CONFLICT(repository_id) DO UPDATE
 SET revision=processing.github_jobs.revision+1,state='queued',checkpoint='{}',failures=0,
  lease_token=NULL,lease_until=NULL,available_at=clock_timestamp(),updated_at=now(),error_code=NULL;
$$;
CREATE FUNCTION integrations.retire_source(sid uuid) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
BEGIN
 UPDATE integrations.github_sources SET retired_upstream=true WHERE source_id=sid AND EXISTS(SELECT 1 FROM knowledge.sources WHERE id=sid AND deleted_at IS NULL);
 UPDATE knowledge.sources SET deleted_at=coalesce(deleted_at,clock_timestamp()),name='[deleted]' WHERE id=sid;
 DELETE FROM knowledge.chunks WHERE source_id=sid;
 INSERT INTO processing.jobs(workspace_id,source_id,version_id,requested_by,kind)
 SELECT s.workspace_id,s.id,v.id,s.created_by,'cleanup' FROM knowledge.sources s JOIN knowledge.versions v ON v.source_id=s.id
 WHERE s.id=sid AND v.original_removed_at IS NULL ON CONFLICT(version_id,kind) DO NOTHING;
END $$;
CREATE FUNCTION integrations.retire_repository(rid uuid,why text) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE sid uuid;
BEGIN
 UPDATE integrations.github_repositories SET active=false,reason=why WHERE id=rid;
 UPDATE processing.github_jobs SET state='cancelled',revision=revision+1,lease_token=NULL,lease_until=NULL WHERE repository_id=rid;
 FOR sid IN SELECT source_id FROM integrations.github_sources WHERE repository_id=rid LOOP PERFORM integrations.retire_source(sid); END LOOP;
END $$;
CREATE OR REPLACE FUNCTION knowledge.can_read_source(w uuid,s uuid) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT EXISTS(SELECT 1 FROM knowledge.sources src WHERE src.id=s AND src.workspace_id=w AND src.deleted_at IS NULL AND workspace.is_member(w)
  AND (src.created_by=iam.active_user() OR (src.visibility='workspace' AND EXISTS(SELECT 1 FROM knowledge.versions v WHERE v.source_id=s AND v.status='ready')))
  AND NOT EXISTS(SELECT 1 FROM integrations.github_sources g JOIN integrations.github_repositories r ON r.id=g.repository_id
   JOIN integrations.github_connections c ON c.id=r.connection_id WHERE g.source_id=s AND (NOT r.active OR NOT c.active OR r.access_valid_until<=clock_timestamp()
    OR (g.external_key LIKE 'file:%' AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements_text(r.prefixes) p(value)
      WHERE p.value='' OR g.locator->>'path'=rtrim(p.value,'/')
       OR left(g.locator->>'path',length(rtrim(p.value,'/'))+1)=rtrim(p.value,'/')||'/')))));
$$;

CREATE FUNCTION public.engram_github(command text,body jsonb DEFAULT '{}') RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();wid uuid:=(body->>'workspace_id')::uuid;conn integrations.github_connections;
 repo integrations.github_repositories;state_row integrations.github_states;item jsonb;rows jsonb;rid uuid:=(body->>'repository_id')::uuid;
BEGIN
 IF actor IS NULL OR NOT EXISTS(SELECT 1 FROM workspace.workspaces WHERE id=wid AND owner_id=actor AND workspace.is_member(wid)) THEN
  RAISE EXCEPTION 'Workspace owner required' USING ERRCODE='42501'; END IF;
 IF command='list' THEN
  SELECT coalesce(jsonb_agg(row ORDER BY row.full_name),'[]') INTO rows FROM (
   SELECT r.id,r.full_name,r.active,r.reason,r.prefixes,r.component,r.last_commit,r.last_synced_at,c.installation_id,
   j.state AS sync_state,j.error_code,(r.access_valid_until>clock_timestamp()) AS access_current,(SELECT count(*) FROM integrations.github_sources s WHERE s.repository_id=r.id) AS sources
   FROM integrations.github_repositories r JOIN integrations.github_connections c ON c.id=r.connection_id
   LEFT JOIN processing.github_jobs j ON j.repository_id=r.id WHERE c.workspace_id=wid) row; RETURN rows;
 ELSIF command='begin' THEN
  DELETE FROM integrations.github_states WHERE expires_at<clock_timestamp()-interval '1 day';
  IF (SELECT count(*) FROM integrations.github_states WHERE user_id=actor AND expires_at>clock_timestamp())>=5 THEN RAISE EXCEPTION 'Authorization busy' USING ERRCODE='22023'; END IF;
  INSERT INTO integrations.github_states(state_hash,user_id,workspace_id,session_id,request)
   VALUES(body->>'state_hash',actor,wid,(auth.jwt()->>'session_id')::uuid,body->'request');
  RETURN '{"state":"pending"}';
 ELSIF command='consume' THEN
  UPDATE integrations.github_states SET used_at=clock_timestamp() WHERE state_hash=body->>'state_hash' AND user_id=actor
   AND workspace_id=wid AND session_id=(auth.jwt()->>'session_id')::uuid AND used_at IS NULL AND expires_at>clock_timestamp() RETURNING * INTO state_row;
  IF state_row.state_hash IS NULL THEN RAISE EXCEPTION 'Authorization expired' USING ERRCODE='42501'; END IF;
  RETURN state_row.request;
 ELSIF command='connect' THEN
  IF NOT coalesce(integrations.bridge_allowed(body->>'bridge_key'),false) THEN RAISE EXCEPTION 'Verified bridge required' USING ERRCODE='42501'; END IF;
  IF NOT EXISTS(SELECT 1 FROM integrations.github_states WHERE state_hash=body->>'state_hash' AND user_id=actor AND workspace_id=wid
   AND session_id=(auth.jwt()->>'session_id')::uuid AND used_at>clock_timestamp()-interval '2 minutes') THEN RAISE EXCEPTION 'Authorization required' USING ERRCODE='42501'; END IF;
  IF jsonb_typeof(body->'repositories') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'repositories') NOT BETWEEN 1 AND 3 THEN RAISE EXCEPTION 'Select repositories' USING ERRCODE='22023'; END IF;
  SELECT * INTO conn FROM integrations.github_connections WHERE installation_id=(body->>'installation_id')::bigint FOR UPDATE;
  IF conn.id IS NOT NULL AND conn.workspace_id<>wid THEN RAISE EXCEPTION 'Installation already bound' USING ERRCODE='42501'; END IF;
  IF conn.id IS NULL THEN
   INSERT INTO integrations.github_connections(workspace_id,created_by,installation_id,github_user_id,account_login)
    VALUES(wid,actor,(body->>'installation_id')::bigint,(body->>'github_user_id')::bigint,body->>'account_login') RETURNING * INTO conn;
  ELSE
   UPDATE integrations.github_connections SET active=true,reason=NULL,created_by=actor,github_user_id=(body->>'github_user_id')::bigint WHERE id=conn.id;
  END IF;
  FOR repo IN SELECT * FROM integrations.github_repositories WHERE connection_id=conn.id AND active
    AND github_id NOT IN(SELECT (r->>'id')::bigint FROM jsonb_array_elements(body->'repositories') r) LOOP
   PERFORM integrations.retire_repository(repo.id,'deselected');
  END LOOP;
  FOR item IN SELECT value FROM jsonb_array_elements(body->'repositories') LOOP
   INSERT INTO integrations.github_repositories(connection_id,github_id,full_name,prefixes,component)
    VALUES(conn.id,(item->>'id')::bigint,item->>'full_name',coalesce(item->'prefixes','[""]'),coalesce(item->>'component',''))
    ON CONFLICT(connection_id,github_id) DO UPDATE SET active=true,reason=NULL,full_name=excluded.full_name,prefixes=excluded.prefixes,component=excluded.component RETURNING * INTO repo;
   PERFORM integrations.queue_repository(repo.id);
  END LOOP;
  DELETE FROM integrations.github_states WHERE state_hash=body->>'state_hash';
  RETURN '{"state":"connected"}';
 END IF;
 SELECT r.* INTO repo FROM integrations.github_repositories r JOIN integrations.github_connections c ON c.id=r.connection_id WHERE r.id=rid AND c.workspace_id=wid FOR UPDATE OF r;
 IF repo.id IS NULL THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command='sync' AND repo.active THEN PERFORM integrations.queue_repository(rid);RETURN '{"state":"queued"}';
 ELSIF command='disconnect' THEN PERFORM integrations.retire_repository(rid,'disconnected');RETURN '{"state":"disconnected"}'; END IF;
 RAISE EXCEPTION 'Unknown GitHub command' USING ERRCODE='22023';
END $$;

CREATE FUNCTION public.engram_github_delivery(secret text,body jsonb) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE old integrations.github_deliveries;repo integrations.github_repositories;conn integrations.github_connections;
 inst bigint:=(body->>'installation_id')::bigint;event_name text:=body->>'event';act text:=coalesce(body->>'action','');sid uuid;
BEGIN
 IF NOT coalesce(integrations.bridge_allowed(secret),false) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 SELECT * INTO old FROM integrations.github_deliveries WHERE delivery_id=(body->>'delivery_id')::uuid;
 IF old.delivery_id IS NOT NULL THEN
  IF old.body_hash<>body->>'body_hash' THEN RAISE EXCEPTION 'Delivery conflict' USING ERRCODE='22023'; END IF;
  RETURN '{"state":"duplicate"}'; END IF;
 IF event_name NOT IN ('push','pull_request','issues','issue_comment','pull_request_review_comment','installation','installation_repositories','github_app_authorization','repository','ping') THEN RETURN '{"state":"ignored"}'; END IF;
 DELETE FROM integrations.github_deliveries WHERE received_at<clock_timestamp()-interval '30 days';
 IF pg_database_size(current_database())>=419430400 THEN RAISE EXCEPTION 'Capacity pause' USING ERRCODE='PT429'; END IF;
 INSERT INTO integrations.github_deliveries(delivery_id,body_hash,installation_id,event,action,repository_id,outcome)
  VALUES((body->>'delivery_id')::uuid,body->>'body_hash',inst,event_name,act,(body->>'github_repository_id')::bigint,'recorded');
 FOR conn IN SELECT * FROM integrations.github_connections WHERE active AND
  (installation_id=inst OR (event_name='github_app_authorization' AND github_user_id=(body->>'github_user_id')::bigint)) LOOP
  FOR repo IN SELECT * FROM integrations.github_repositories WHERE connection_id=conn.id AND active LOOP
   IF (event_name='installation' AND act IN ('deleted','suspend')) OR event_name='github_app_authorization'
    OR (event_name='installation_repositories' AND repo.github_id IN (SELECT value::bigint FROM jsonb_array_elements_text(coalesce(body->'removed_repository_ids','[]'))))
    OR (event_name='repository' AND repo.github_id=(body->>'github_repository_id')::bigint AND act IN ('deleted','privatized','transferred')) THEN
     PERFORM integrations.retire_repository(repo.id,'access_revoked');
   ELSIF repo.github_id=(body->>'github_repository_id')::bigint AND event_name IN ('push','pull_request','issues','issue_comment','pull_request_review_comment') THEN
    IF act='deleted' AND body->>'external_key' IS NOT NULL THEN
     SELECT source_id INTO sid FROM integrations.github_sources WHERE repository_id=repo.id AND external_key=body->>'external_key';
     IF sid IS NOT NULL THEN PERFORM integrations.retire_source(sid); END IF;
    END IF;
    PERFORM integrations.queue_repository(repo.id);
   END IF;
  END LOOP;
  IF (event_name='installation' AND act IN ('deleted','suspend')) OR event_name='github_app_authorization' THEN
   UPDATE integrations.github_connections SET active=false,reason='access_revoked' WHERE id=conn.id;
  END IF;
 END LOOP;
 RETURN '{"state":"recorded"}';
END $$;

CREATE FUNCTION public.engram_github_worker(command text,body jsonb DEFAULT '{}') RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();job processing.github_jobs;repo integrations.github_repositories;conn integrations.github_connections;
 candidate uuid;src knowledge.sources;ver knowledge.versions;mapping integrations.github_sources;item jsonb;rows jsonb;
BEGIN
 IF actor IS NULL OR NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled) THEN RAISE EXCEPTION 'Worker required' USING ERRCODE='42501'; END IF;
 IF command='claim' THEN
  INSERT INTO processing.jobs(workspace_id,source_id,version_id,requested_by,kind)
  SELECT v.workspace_id,v.source_id,v.id,s.created_by,'cleanup' FROM knowledge.versions v JOIN integrations.github_snapshots snap ON snap.version_id=v.id
   JOIN processing.github_jobs j ON j.id=snap.job_id JOIN knowledge.sources s ON s.id=v.source_id
   WHERE v.status IN ('uploading','failed') AND v.original_removed_at IS NULL AND v.created_at<clock_timestamp()-interval '30 minutes'
    AND (j.state<>'running' OR snap.lease_version<>j.lease_version OR j.lease_until<clock_timestamp()) ON CONFLICT(version_id,kind) DO NOTHING;
  SELECT j.id INTO candidate FROM processing.github_jobs j JOIN integrations.github_repositories r ON r.id=j.repository_id JOIN integrations.github_connections c ON c.id=r.connection_id
   WHERE r.active AND c.active AND ((j.state IN ('queued','paused','success') AND j.available_at<=clock_timestamp()) OR (j.state='running' AND j.lease_until<clock_timestamp() AND j.failures<3))
   ORDER BY j.updated_at FOR UPDATE OF j SKIP LOCKED LIMIT 1;
  IF candidate IS NULL THEN RETURN NULL; END IF;
  UPDATE processing.github_jobs SET checkpoint='{}' WHERE id=candidate AND state='success';
  UPDATE processing.github_jobs SET failures=failures+CASE WHEN state='running' THEN 1 ELSE 0 END,state='running',lease_version=lease_version+1,
   lease_token=gen_random_uuid(),lease_owner=actor,lease_until=clock_timestamp()+interval '180 seconds',updated_at=now() WHERE id=candidate RETURNING * INTO job;
  SELECT * INTO repo FROM integrations.github_repositories WHERE id=job.repository_id;
  SELECT * INTO conn FROM integrations.github_connections WHERE id=repo.connection_id;
  RETURN to_jsonb(job)||jsonb_build_object('repository',to_jsonb(repo),'installation_id',conn.installation_id,'workspace_id',conn.workspace_id,'created_by',conn.created_by);
 END IF;
 SELECT * INTO job FROM processing.github_jobs WHERE id=(body->>'job_id')::uuid FOR UPDATE;
 SELECT * INTO repo FROM integrations.github_repositories WHERE id=job.repository_id;
 SELECT * INTO conn FROM integrations.github_connections WHERE id=repo.connection_id;
 IF job.id IS NULL OR NOT repo.active OR NOT conn.active OR job.state<>'running' OR job.lease_owner<>actor OR job.lease_until<=clock_timestamp()
  OR job.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid OR job.lease_version IS DISTINCT FROM (body->>'lease_version')::integer
  OR NOT EXISTS(SELECT 1 FROM workspace.memberships WHERE workspace_id=conn.workspace_id AND user_id=conn.created_by) THEN RAISE EXCEPTION 'Stale GitHub claim' USING ERRCODE='42501'; END IF;
 IF command='verify' THEN
  UPDATE integrations.github_repositories SET access_valid_until=clock_timestamp()+interval '5 minutes' WHERE id=repo.id;
  RETURN '{"state":"verified"}';
 ELSIF command='advance' THEN
  IF jsonb_typeof(body->'checkpoint') IS DISTINCT FROM 'object' THEN RAISE EXCEPTION 'Invalid checkpoint' USING ERRCODE='22023'; END IF;
  UPDATE processing.github_jobs SET state='queued',checkpoint=body->'checkpoint',lease_token=NULL,lease_until=NULL,updated_at=now() WHERE id=job.id;
  RETURN '{"state":"queued"}';
 ELSIF command='fail' THEN
  UPDATE processing.github_jobs SET state=CASE WHEN body->>'error_code'='rate_limited' THEN 'paused' ELSE 'failed' END,
   error_code=CASE WHEN body->>'error_code' IN ('rate_limited','access_revoked','scope_too_large','unsafe_content','provider_unavailable','snapshot_changed') THEN body->>'error_code' ELSE 'sync_failed' END,
   failures=failures+1,available_at=clock_timestamp()+interval '1 hour',lease_token=NULL,updated_at=now() WHERE id=job.id;
  IF body->>'error_code'='access_revoked' THEN PERFORM integrations.retire_repository(repo.id,'access_revoked'); END IF;
  RETURN '{"state":"saved"}';
 ELSIF command='seen' THEN
  SELECT g.* INTO mapping FROM integrations.github_sources g WHERE g.repository_id=repo.id AND g.external_key=body->>'external_key';
  RETURN jsonb_build_object('skip',mapping.source_id IS NOT NULL AND
   ((mapping.external_revision=body->>'external_revision' AND EXISTS(SELECT 1 FROM knowledge.sources WHERE id=mapping.source_id AND deleted_at IS NULL))
    OR (NOT mapping.retired_upstream AND EXISTS(SELECT 1 FROM knowledge.sources WHERE id=mapping.source_id AND deleted_at IS NOT NULL))));
 ELSIF command='reserve' THEN
  IF pg_database_size(current_database())>=419430400 OR (body->>'byte_size')::integer NOT BETWEEN 1 AND 131072 OR coalesce(body->>'sha256','') !~ '^[a-f0-9]{64}$' THEN RAISE EXCEPTION 'Import bounds' USING ERRCODE='22023'; END IF;
  SELECT * INTO mapping FROM integrations.github_sources WHERE repository_id=repo.id AND external_key=body->>'external_key' FOR UPDATE;
  IF mapping.source_id IS NULL THEN
   IF (SELECT count(*) FROM integrations.github_sources WHERE repository_id=repo.id)>=250 THEN RAISE EXCEPTION 'Repository retention capacity' USING ERRCODE='22023'; END IF;
   INSERT INTO knowledge.sources(workspace_id,created_by,name,visibility) VALUES(conn.workspace_id,conn.created_by,left(body->>'name',180),'private') RETURNING * INTO src;
   INSERT INTO integrations.github_sources(source_id,repository_id,external_key) VALUES(src.id,repo.id,body->>'external_key');
  ELSE SELECT * INTO src FROM knowledge.sources WHERE id=mapping.source_id FOR UPDATE; END IF;
  IF src.deleted_at IS NOT NULL THEN
   IF NOT mapping.retired_upstream THEN RETURN '{"skip":true}'; END IF;
   INSERT INTO knowledge.sources(workspace_id,created_by,name,visibility) VALUES(conn.workspace_id,conn.created_by,left(body->>'name',180),'private') RETURNING * INTO src;
   UPDATE integrations.github_sources SET source_id=src.id,external_revision='',retired_upstream=false WHERE repository_id=repo.id AND external_key=body->>'external_key';
  END IF;
  SELECT v.* INTO ver FROM knowledge.versions v JOIN integrations.github_snapshots snap ON snap.version_id=v.id
   WHERE v.source_id=src.id AND v.sha256=body->>'sha256' AND v.status='uploading' AND snap.job_id=job.id ORDER BY v.number DESC LIMIT 1;
  IF ver.id IS NULL THEN
   INSERT INTO knowledge.versions(workspace_id,source_id,number,uploaded_by,original_name,kind,sha256,byte_size,object_path,status)
   VALUES(conn.workspace_id,src.id,(SELECT coalesce(max(number),0)+1 FROM knowledge.versions WHERE source_id=src.id),actor,left(body->>'name',180),'md',body->>'sha256',(body->>'byte_size')::integer,
    'github/'||conn.workspace_id||'/'||src.id||'/'||gen_random_uuid()||'.md','uploading') RETURNING * INTO ver;
   INSERT INTO integrations.github_snapshots(version_id,source_id,repository_id,external_revision,locator,job_id,lease_version)
    VALUES(ver.id,src.id,repo.id,body->>'external_revision',body->'locator',job.id,job.lease_version);
  ELSE UPDATE integrations.github_snapshots SET lease_version=job.lease_version WHERE version_id=ver.id; END IF;
  RETURN jsonb_build_object('source_id',src.id,'version_id',ver.id,'object_path',ver.object_path,'sha256',ver.sha256,'byte_size',ver.byte_size);
 ELSIF command='complete_item' THEN
  SELECT v.* INTO ver FROM knowledge.versions v JOIN integrations.github_snapshots snap ON snap.version_id=v.id
   WHERE v.id=(body->>'version_id')::uuid AND snap.job_id=job.id AND snap.repository_id=repo.id AND snap.lease_version=job.lease_version FOR UPDATE OF v;
  IF ver.id IS NULL OR ver.status<>'uploading' OR NOT EXISTS(SELECT 1 FROM knowledge.sources WHERE id=ver.source_id AND deleted_at IS NULL) THEN RAISE EXCEPTION 'Stale snapshot' USING ERRCODE='42501'; END IF;
  IF jsonb_typeof(body->'chunks') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'chunks') NOT BETWEEN 1 AND 100 OR length((body->'chunks')::text)>800000 THEN RAISE EXCEPTION 'Chunk bounds' USING ERRCODE='22023'; END IF;
  INSERT INTO knowledge.chunks(workspace_id,source_id,version_id,ordinal,text,location,sha256,estimated_tokens)
   SELECT ver.workspace_id,ver.source_id,ver.id,(c->>'ordinal')::integer,c->>'text',c->'location',c->>'sha256',(c->>'estimated_tokens')::integer FROM jsonb_array_elements(body->'chunks') c;
  UPDATE knowledge.versions SET status='ready',finalized_at=clock_timestamp(),parser_version='github-phase09-v1' WHERE id=ver.id;
  UPDATE knowledge.sources SET latest_version=ver.number WHERE id=ver.source_id;
  UPDATE integrations.github_sources g SET external_revision=snap.external_revision,locator=snap.locator FROM integrations.github_snapshots snap WHERE snap.version_id=ver.id AND g.source_id=ver.source_id;
  RETURN '{"state":"imported"}';
 ELSIF command='finish' THEN
  IF jsonb_typeof(body->'file_keys') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'file_keys')>20 OR coalesce(body->>'head_sha','') !~ '^[a-f0-9]{40}$' THEN RAISE EXCEPTION 'Manifest bounds' USING ERRCODE='22023'; END IF;
  FOR candidate IN SELECT g.source_id FROM integrations.github_sources g WHERE g.repository_id=repo.id AND g.external_key LIKE 'file:%'
   AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements_text(body->'file_keys') x WHERE x=g.external_key) LOOP PERFORM integrations.retire_source(candidate); END LOOP;
  UPDATE integrations.github_repositories SET last_commit=body->>'head_sha',last_synced_at=clock_timestamp() WHERE id=repo.id;
  UPDATE processing.github_jobs SET state='success',checkpoint='{}',lease_token=NULL,error_code=NULL,available_at=clock_timestamp()+interval '2 minutes',updated_at=now() WHERE id=job.id;
  RETURN '{"state":"success"}';
 END IF;
 RAISE EXCEPTION 'Unknown GitHub worker command' USING ERRCODE='22023';
END $$;

CREATE FUNCTION integrations.github_storage_access(path text) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT EXISTS(SELECT 1 FROM knowledge.versions v JOIN integrations.github_snapshots s ON s.version_id=v.id
 JOIN processing.github_jobs j ON j.id=s.job_id JOIN integrations.github_repositories r ON r.id=s.repository_id JOIN integrations.github_connections c ON c.id=r.connection_id
 WHERE v.object_path=path AND v.status='uploading' AND s.lease_version=j.lease_version AND j.lease_owner=iam.active_user()
 AND j.state='running' AND j.lease_until>clock_timestamp() AND r.active AND c.active
 AND EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=iam.active_user() AND enabled));
$$;
CREATE POLICY engram_github_original_insert ON storage.objects FOR INSERT TO authenticated
 WITH CHECK(bucket_id='engram-documents' AND integrations.github_storage_access(name));
CREATE POLICY engram_github_original_check ON storage.objects FOR SELECT TO authenticated
 USING(bucket_id='engram-documents' AND integrations.github_storage_access(name));
-- Policy helper alone is callable; all other implementation functions remain private.
GRANT USAGE ON SCHEMA integrations TO authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA integrations FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION integrations.github_storage_access(text) TO authenticated;
REVOKE ALL ON FUNCTION public.engram_github(text,jsonb),public.engram_github_worker(text,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.engram_github(text,jsonb),public.engram_github_worker(text,jsonb) TO authenticated;
REVOKE ALL ON FUNCTION public.engram_github_delivery(text,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.engram_github_delivery(text,jsonb) TO anon,authenticated;
