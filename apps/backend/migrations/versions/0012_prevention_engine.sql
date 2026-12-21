CREATE SCHEMA intelligence;
REVOKE ALL ON SCHEMA intelligence FROM PUBLIC,anon,authenticated;
CREATE TABLE operations.prevention_policy(singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),enabled boolean NOT NULL DEFAULT false);
INSERT INTO operations.prevention_policy DEFAULT VALUES;
CREATE TABLE intelligence.policies (
 workspace_id uuid PRIMARY KEY REFERENCES workspace.workspaces(id),enabled boolean NOT NULL DEFAULT false,
 automatic boolean NOT NULL DEFAULT false,allow_ai boolean NOT NULL DEFAULT false,updated_by uuid NOT NULL REFERENCES auth.users(id)
);
CREATE TABLE processing.prevention_jobs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),workspace_id uuid NOT NULL,source_id uuid NOT NULL,version_id uuid NOT NULL,
 kind text NOT NULL CHECK(kind IN ('extract','assess')),requested_by uuid NOT NULL REFERENCES auth.users(id),
 cutoff timestamptz NOT NULL,use_ai boolean NOT NULL DEFAULT false,replay boolean NOT NULL DEFAULT false,record_ids uuid[] NOT NULL DEFAULT '{}',
 state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','running','quota_paused','success','failed','cancelled')),
 attempts integer NOT NULL DEFAULT 0,lease_version integer NOT NULL DEFAULT 0,lease_owner uuid,lease_token uuid,lease_until timestamptz,
 available_at timestamptz NOT NULL DEFAULT now(),error_code text,created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(kind,version_id,cutoff,requested_by),FOREIGN KEY(workspace_id,source_id,version_id) REFERENCES knowledge.versions(workspace_id,source_id,id)
);
CREATE TABLE intelligence.records (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),workspace_id uuid NOT NULL,source_id uuid NOT NULL,version_id uuid NOT NULL,ordinal integer NOT NULL,
 job_id uuid NOT NULL REFERENCES processing.prevention_jobs(id),position integer NOT NULL,
 kind text NOT NULL CHECK(kind IN ('INCIDENT','DECISION','LESSON')),title text NOT NULL CHECK(length(title) BETWEEN 2 AND 120),
 component text NOT NULL CHECK(length(component) BETWEEN 2 AND 80),mechanism text NOT NULL CHECK(mechanism IN ('IDEMPOTENCY','BOUNDED_RETRIES','TIMEOUT_OUTCOME','TRANSACTION_ATOMICITY')),
 cause text NOT NULL CHECK(length(cause) BETWEEN 8 AND 500),constraint_text text NOT NULL CHECK(length(constraint_text) BETWEEN 8 AND 500),
 recommendation text NOT NULL CHECK(length(recommendation) BETWEEN 8 AND 500),quote text NOT NULL CHECK(length(quote) BETWEEN 8 AND 1200),sha256 text NOT NULL,
 stance text NOT NULL CHECK(stance IN ('REQUIRED','WAIVED')),origin text NOT NULL CHECK(origin IN ('IMPORTED','EXTRACTED')),
 review text NOT NULL DEFAULT 'UNREVIEWED' CHECK(review IN ('UNREVIEWED','VERIFIED','REJECTED','INVALIDATED')),
 observed_at timestamptz NOT NULL DEFAULT clock_timestamp(),reviewed_at timestamptz,reviewed_by uuid REFERENCES auth.users(id),
 UNIQUE(job_id,position),FOREIGN KEY(version_id,ordinal) REFERENCES knowledge.chunks(version_id,ordinal) ON DELETE CASCADE,
 FOREIGN KEY(workspace_id,source_id,version_id) REFERENCES knowledge.versions(workspace_id,source_id,id)
);
CREATE TABLE intelligence.assessments (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),job_id uuid NOT NULL UNIQUE REFERENCES processing.prevention_jobs(id),
 workspace_id uuid NOT NULL,source_id uuid NOT NULL,version_id uuid NOT NULL,requested_by uuid NOT NULL REFERENCES auth.users(id),
 cutoff timestamptz NOT NULL,revision text NOT NULL,component text NOT NULL,record_ids uuid[] NOT NULL DEFAULT '{}',
 state text NOT NULL CHECK(state IN ('findings','no_supported_findings','insufficient_evidence','conflicting_evidence','analysis_unavailable')),
 limitations text NOT NULL CHECK(length(limitations) BETWEEN 1 AND 1000),method text NOT NULL CHECK(method IN ('rules-v1','model-v1')),
 review text NOT NULL DEFAULT 'UNREVIEWED' CHECK(review IN ('UNREVIEWED','ACCEPT','INVESTIGATE','DISMISS')),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 FOREIGN KEY(workspace_id,source_id,version_id) REFERENCES knowledge.versions(workspace_id,source_id,id)
);
CREATE TABLE intelligence.findings (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),assessment_id uuid NOT NULL REFERENCES intelligence.assessments(id) ON DELETE CASCADE,
 record_id uuid NOT NULL REFERENCES intelligence.records(id) ON DELETE CASCADE,
 version_id uuid NOT NULL,ordinal integer NOT NULL,sha256 text NOT NULL,change_quote text NOT NULL CHECK(length(change_quote) BETWEEN 3 AND 1200),
 file text NOT NULL CHECK(length(file) BETWEEN 1 AND 240),mechanism text NOT NULL,title text NOT NULL CHECK(length(title) BETWEEN 2 AND 120),reason text NOT NULL CHECK(length(reason) BETWEEN 8 AND 1000),
 recommendation text NOT NULL CHECK(length(recommendation) BETWEEN 8 AND 500),
 severity text NOT NULL CHECK(severity IN ('LOW','MEDIUM','HIGH','CRITICAL')),strength text NOT NULL CHECK(strength IN ('weak','moderate','strong')),
 FOREIGN KEY(version_id,ordinal) REFERENCES knowledge.chunks(version_id,ordinal) ON DELETE CASCADE
);
CREATE TABLE intelligence.reviews (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),assessment_id uuid REFERENCES intelligence.assessments(id) ON DELETE CASCADE,
 record_id uuid REFERENCES intelligence.records(id) ON DELETE CASCADE,reviewer uuid NOT NULL REFERENCES auth.users(id),decision text NOT NULL,
 reason text NOT NULL CHECK(length(reason) BETWEEN 1 AND 500),created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 CHECK((assessment_id IS NULL)<>(record_id IS NULL))
);
CREATE TABLE operations.risk_notifications (
 assessment_id uuid NOT NULL REFERENCES intelligence.assessments(id) ON DELETE CASCADE,user_id uuid NOT NULL REFERENCES auth.users(id),
 read_at timestamptz,PRIMARY KEY(assessment_id,user_id)
);
CREATE INDEX prevention_claim ON processing.prevention_jobs(state,available_at);
CREATE INDEX prevention_workspace_jobs ON processing.prevention_jobs(workspace_id,created_at);
CREATE INDEX prevention_records_component ON intelligence.records(workspace_id,component,mechanism,observed_at);
CREATE INDEX prevention_assessment_inbox ON intelligence.assessments(workspace_id,created_at);
DO $$ DECLARE n text; BEGIN
 FOREACH n IN ARRAY ARRAY['policies','records','assessments','findings','reviews'] LOOP
  EXECUTE format('ALTER TABLE intelligence.%I ENABLE ROW LEVEL SECURITY',n);
 END LOOP;
END $$;

ALTER TABLE operations.prevention_policy ENABLE ROW LEVEL SECURITY;
ALTER TABLE processing.prevention_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE operations.risk_notifications ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA intelligence FROM PUBLIC,anon,authenticated;
REVOKE ALL ON operations.prevention_policy,operations.risk_notifications,processing.prevention_jobs FROM PUBLIC,anon,authenticated;

CREATE FUNCTION intelligence.source_access(who uuid,w uuid,s uuid,v uuid) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT EXISTS(SELECT 1 FROM knowledge.sources src JOIN knowledge.versions ver ON ver.source_id=src.id
 JOIN workspace.memberships m ON m.workspace_id=w AND m.user_id=who
 WHERE src.workspace_id=w AND src.id=s AND ver.id=v AND ver.workspace_id=w AND src.deleted_at IS NULL AND ver.status='ready'
 AND ver.development_data_attested_at IS NOT NULL AND (src.created_by=who OR src.visibility='workspace')
 AND NOT EXISTS(SELECT 1 FROM integrations.github_sources g JOIN integrations.github_repositories r ON r.id=g.repository_id
 JOIN integrations.github_connections c ON c.id=r.connection_id WHERE g.source_id=s AND
 (NOT r.active OR NOT c.active OR r.access_valid_until<=clock_timestamp() OR (g.external_key LIKE 'file:%' AND NOT EXISTS(
  SELECT 1 FROM jsonb_array_elements_text(r.prefixes) p(value) WHERE p.value='' OR g.locator->>'path'=rtrim(p.value,'/')
   OR left(g.locator->>'path',length(rtrim(p.value,'/'))+1)=rtrim(p.value,'/')||'/')))));
$$;
CREATE FUNCTION intelligence.record_access(who uuid,rid uuid,at_time timestamptz) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT EXISTS(SELECT 1 FROM intelligence.records r JOIN knowledge.versions v ON v.id=r.version_id JOIN knowledge.chunks c ON c.version_id=v.id AND c.ordinal=r.ordinal
 WHERE r.id=rid AND r.review NOT IN ('REJECTED','INVALIDATED') AND r.observed_at<=at_time AND v.created_at<=at_time AND v.finalized_at<=at_time
 AND c.sha256=r.sha256 AND position(r.quote in c.text)>0 AND intelligence.source_access(who,r.workspace_id,r.source_id,r.version_id)
 AND NOT EXISTS(SELECT 1 FROM knowledge.versions newer WHERE newer.source_id=r.source_id AND newer.number>v.number
  AND newer.status='ready' AND newer.created_at<=at_time AND newer.finalized_at<=at_time));
$$;
CREATE FUNCTION intelligence.pr_time(vid uuid) RETURNS timestamptz LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path='' AS $$
DECLARE value text; BEGIN
 SELECT coalesce(s.locator->>'updated_at',substr(s.external_revision,83)) INTO value FROM integrations.github_snapshots s
 WHERE s.version_id=vid AND s.locator->>'kind'='pull' AND s.external_revision ~ '^[a-f0-9]{40}:[a-f0-9]{40}:';
 RETURN value::timestamptz;
EXCEPTION WHEN invalid_datetime_format OR datetime_field_overflow THEN RETURN NULL;
END $$;
CREATE FUNCTION intelligence.assessment_access(who uuid,aid uuid) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT EXISTS(SELECT 1 FROM intelligence.assessments a WHERE a.id=aid AND intelligence.source_access(who,a.workspace_id,a.source_id,a.version_id)
 AND NOT EXISTS(SELECT 1 FROM unnest(a.record_ids) rid WHERE NOT intelligence.record_access(who,rid,a.cutoff)));
$$;
CREATE FUNCTION intelligence.enqueue(w uuid,s uuid,v uuid,who uuid,k text,cut timestamptz,ai boolean) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE result uuid; BEGIN
 IF NOT EXISTS(SELECT 1 FROM operations.prevention_policy WHERE enabled) OR NOT EXISTS(SELECT 1 FROM intelligence.policies WHERE workspace_id=w AND enabled)
 OR NOT intelligence.source_access(who,w,s,v) THEN RAISE EXCEPTION 'Prevention disabled or access denied' USING ERRCODE='42501'; END IF;
 IF ai AND NOT EXISTS(SELECT 1 FROM intelligence.policies WHERE workspace_id=w AND allow_ai) THEN RAISE EXCEPTION 'AI consent required' USING ERRCODE='42501'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended('prevention:'||w::text,0));
 IF pg_database_size(current_database())>=419430400 OR (SELECT count(*) FROM processing.prevention_jobs WHERE workspace_id=w AND created_at>clock_timestamp()-interval '1 day')>=50 THEN RAISE EXCEPTION 'Prevention capacity pause' USING ERRCODE='PT429'; END IF;
 INSERT INTO processing.prevention_jobs(workspace_id,source_id,version_id,requested_by,kind,cutoff,use_ai) VALUES(w,s,v,who,k,cut,ai)
 ON CONFLICT(kind,version_id,cutoff,requested_by) DO NOTHING RETURNING id INTO result;
 IF result IS NULL THEN SELECT id INTO result FROM processing.prevention_jobs WHERE kind=k AND version_id=v AND cutoff=cut AND requested_by=who; END IF;
 RETURN result;
END $$;
CREATE FUNCTION intelligence.pr_ready() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE ver knowledge.versions;cut timestamptz; BEGIN
 IF NEW.deleted_at IS NOT NULL OR NEW.latest_version=OLD.latest_version THEN RETURN NEW; END IF;
 SELECT * INTO ver FROM knowledge.versions WHERE source_id=NEW.id AND number=NEW.latest_version AND status='ready';
 cut:=intelligence.pr_time(ver.id);
 IF cut IS NOT NULL AND EXISTS(SELECT 1 FROM operations.prevention_policy WHERE enabled)
 AND EXISTS(SELECT 1 FROM intelligence.policies WHERE workspace_id=NEW.workspace_id AND enabled AND automatic) THEN
  UPDATE processing.prevention_jobs SET state='cancelled',lease_token=NULL WHERE source_id=NEW.id AND kind='assess' AND NOT replay
   AND version_id<>ver.id AND state IN ('queued','running','quota_paused');
  BEGIN
   PERFORM intelligence.enqueue(NEW.workspace_id,NEW.id,ver.id,NEW.created_by,'assess',cut,false);
  EXCEPTION WHEN insufficient_privilege OR SQLSTATE 'PT429' THEN NULL;
  END;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER prevention_pr_ready AFTER UPDATE OF latest_version ON knowledge.sources FOR EACH ROW EXECUTE FUNCTION intelligence.pr_ready();

CREATE FUNCTION intelligence.job_access(j processing.prevention_jobs) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT intelligence.source_access(j.requested_by,j.workspace_id,j.source_id,j.version_id)
 AND EXISTS(SELECT 1 FROM operations.prevention_policy WHERE enabled)
 AND EXISTS(SELECT 1 FROM intelligence.policies WHERE workspace_id=j.workspace_id AND enabled AND (NOT j.use_ai OR allow_ai))
 AND (j.kind='extract' OR (intelligence.pr_time(j.version_id) IS NOT NULL AND j.cutoff<=intelligence.pr_time(j.version_id)))
 AND (j.replay OR EXISTS(SELECT 1 FROM knowledge.sources s JOIN knowledge.versions v ON v.source_id=s.id WHERE s.id=j.source_id AND v.id=j.version_id AND v.number=s.latest_version));
$$;

CREATE FUNCTION public.engram_prevention(command text,body jsonb DEFAULT '{}') RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();wid uuid:=(body->>'workspace_id')::uuid;sid uuid:=(body->>'source_id')::uuid;vid uuid:=(body->>'version_id')::uuid;
 aid uuid:=(body->>'assessment_id')::uuid;rid uuid:=(body->>'record_id')::uuid;ver knowledge.versions;job processing.prevention_jobs;
 result jsonb;cut timestamptz;chosen text;newid uuid;old_state text;is_owner boolean;
BEGIN
 IF actor IS NULL OR NOT workspace.is_member(wid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 SELECT owner_id=actor INTO is_owner FROM workspace.workspaces WHERE id=wid;
 IF command='policy' THEN
  IF body ? 'enabled' THEN
   IF NOT is_owner THEN RAISE EXCEPTION 'Owner only' USING ERRCODE='42501'; END IF;
   INSERT INTO intelligence.policies(workspace_id,enabled,automatic,allow_ai,updated_by)
    VALUES(wid,(body->>'enabled')::boolean,coalesce((body->>'automatic')::boolean,false),coalesce((body->>'use_ai')::boolean,false),actor)
   ON CONFLICT(workspace_id) DO UPDATE SET enabled=excluded.enabled,automatic=excluded.automatic,allow_ai=excluded.allow_ai,updated_by=actor;
  END IF;
  SELECT to_jsonb(p) INTO result FROM intelligence.policies p WHERE workspace_id=wid;
  RETURN coalesce(result,jsonb_build_object('enabled',false,'automatic',false,'allow_ai',false));
 ELSIF command='sources' THEN
  SELECT coalesce(jsonb_agg(row ORDER BY row.name),'[]') INTO result FROM (
   SELECT s.id,s.name,v.id AS version_id,v.number,g.locator->>'kind' AS github_kind,g.locator->>'component' AS component,
    g.locator->>'head_sha' AS head_sha,intelligence.pr_time(v.id) AS pr_time
   FROM knowledge.sources s JOIN knowledge.versions v ON v.source_id=s.id AND v.number=s.latest_version
   LEFT JOIN integrations.github_snapshots g ON g.version_id=v.id
   WHERE s.workspace_id=wid AND intelligence.source_access(actor,wid,s.id,v.id) ORDER BY s.id LIMIT 100) row;
  RETURN result;
 ELSIF command='records' THEN
  SELECT coalesce(jsonb_agg(row ORDER BY row.observed_at DESC),'[]') INTO result FROM (
   SELECT r.*,s.name,v.number FROM intelligence.records r JOIN knowledge.sources s ON s.id=r.source_id JOIN knowledge.versions v ON v.id=r.version_id
   WHERE r.workspace_id=wid AND intelligence.source_access(actor,wid,r.source_id,r.version_id) ORDER BY r.observed_at DESC LIMIT 50) row;
  RETURN result;
 ELSIF command='jobs' THEN
  SELECT coalesce(jsonb_agg(row ORDER BY row.created_at DESC),'[]') INTO result FROM (
   SELECT j.id,j.kind,j.source_id,j.state,j.use_ai,j.error_code,j.cutoff,j.created_at,s.name FROM processing.prevention_jobs j
   JOIN knowledge.sources s ON s.id=j.source_id WHERE j.workspace_id=wid AND j.requested_by=actor
    AND intelligence.source_access(actor,wid,j.source_id,j.version_id) ORDER BY j.created_at DESC LIMIT 30) row;
  RETURN result;
 ELSIF command IN ('list','detail','read') THEN
  IF command='read' THEN
   IF NOT EXISTS(SELECT 1 FROM intelligence.assessments WHERE id=aid AND workspace_id=wid) OR NOT intelligence.assessment_access(actor,aid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
   UPDATE operations.risk_notifications SET read_at=clock_timestamp() WHERE assessment_id=aid AND user_id=actor;
   RETURN '{}';
  END IF;
  SELECT coalesce(jsonb_agg(row ORDER BY row.created_at DESC),'[]') INTO result FROM (
   SELECT a.*,s.name,v.number,v.number<>s.latest_version AS superseded,j.replay,
    coalesce(n.read_at IS NULL,false) AND n.assessment_id IS NOT NULL AS unread,
    (SELECT coalesce(jsonb_agg(to_jsonb(f)||jsonb_build_object('record_quote',r.quote,'record_version_id',r.version_id,
       'record_ordinal',r.ordinal,'record_sha256',r.sha256,'record_source_id',r.source_id,'record_name',rs.name)), '[]')
     FROM intelligence.findings f JOIN intelligence.records r ON r.id=f.record_id JOIN knowledge.sources rs ON rs.id=r.source_id
     WHERE f.assessment_id=a.id) AS findings,
    (SELECT coalesce(jsonb_agg(jsonb_build_object('id',r.id,'decision',r.decision,'reason',r.reason,'created_at',r.created_at) ORDER BY r.created_at DESC),'[]') FROM intelligence.reviews r WHERE r.assessment_id=a.id) AS reviews
   FROM intelligence.assessments a JOIN knowledge.sources s ON s.id=a.source_id JOIN knowledge.versions v ON v.id=a.version_id
   JOIN processing.prevention_jobs j ON j.id=a.job_id LEFT JOIN operations.risk_notifications n ON n.assessment_id=a.id AND n.user_id=actor
   WHERE a.workspace_id=wid AND intelligence.assessment_access(actor,a.id) AND (aid IS NULL OR a.id=aid)
    AND (coalesce(body->>'filter','all')<>'unread' OR (n.assessment_id IS NOT NULL AND n.read_at IS NULL))
    AND (coalesce(body->>'filter','all')<>'reviewed' OR a.review<>'UNREVIEWED')
   ORDER BY a.created_at DESC LIMIT 30) row;
  IF command='detail' AND jsonb_array_length(result)<>1 THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
  RETURN CASE WHEN command='detail' THEN result->0 ELSE result END;
 ELSIF command IN ('extract','analyze') THEN
  SELECT * INTO ver FROM knowledge.versions WHERE source_id=sid AND workspace_id=wid AND id=vid;
  IF ver.id IS NULL OR body->>'development_data' IS DISTINCT FROM 'true' OR NOT intelligence.source_access(actor,wid,sid,vid) THEN RAISE EXCEPTION 'Explicit source consent required' USING ERRCODE='42501'; END IF;
  IF command='extract' THEN
   IF NOT knowledge.can_manage_source(wid,sid) THEN RAISE EXCEPTION 'Source owner only' USING ERRCODE='42501'; END IF;
   cut:=ver.created_at;
  ELSE
   cut:=intelligence.pr_time(vid);
   IF cut IS NULL THEN RAISE EXCEPTION 'Verified GitHub PR snapshot required' USING ERRCODE='22023'; END IF;
   IF body->>'cutoff' IS NOT NULL THEN
    IF (body->>'cutoff')::timestamptz>cut THEN RAISE EXCEPTION 'Replay cannot include future evidence' USING ERRCODE='22023'; END IF;
    cut:=(body->>'cutoff')::timestamptz;
   END IF;
  END IF;
  newid:=intelligence.enqueue(wid,sid,vid,actor,CASE WHEN command='extract' THEN 'extract' ELSE 'assess' END,cut,coalesce((body->>'use_ai')::boolean,false));
  IF command='analyze' AND coalesce((body->>'replay')::boolean,false) THEN UPDATE processing.prevention_jobs SET replay=true WHERE id=newid AND requested_by=actor; END IF;
  RETURN jsonb_build_object('state',(SELECT state FROM processing.prevention_jobs WHERE id=newid),'job_id',newid);
 ELSIF command='retry' THEN
  SELECT * INTO job FROM processing.prevention_jobs WHERE id=(body->>'job_id')::uuid AND workspace_id=wid AND requested_by=actor FOR UPDATE;
  IF job.id IS NULL OR job.state NOT IN ('failed','quota_paused','cancelled') OR job.attempts>=3 OR NOT intelligence.job_access(job) THEN RAISE EXCEPTION 'Retry unavailable' USING ERRCODE='42501'; END IF;
  UPDATE processing.prevention_jobs SET state='queued',lease_token=NULL,error_code=NULL,available_at=clock_timestamp() WHERE id=job.id;
  RETURN '{"state":"queued"}';
 ELSIF command IN ('review','record_review') THEN
  chosen:=body->>'review';
  IF length(coalesce(body->>'reason','')) NOT BETWEEN 1 AND 500 THEN RAISE EXCEPTION 'Review reason required' USING ERRCODE='22023'; END IF;
  IF command='review' THEN
   IF chosen NOT IN ('ACCEPT','INVESTIGATE','DISMISS') OR NOT EXISTS(SELECT 1 FROM intelligence.assessments WHERE id=aid AND workspace_id=wid) OR NOT intelligence.assessment_access(actor,aid) THEN RAISE EXCEPTION 'Review access denied' USING ERRCODE='42501'; END IF;
   UPDATE intelligence.assessments SET review=chosen WHERE id=aid;
   INSERT INTO intelligence.reviews(assessment_id,reviewer,decision,reason) VALUES(aid,actor,chosen,body->>'reason');
   UPDATE operations.risk_notifications SET read_at=clock_timestamp() WHERE assessment_id=aid AND user_id=actor;
  ELSE
   IF chosen NOT IN ('VERIFIED','REJECTED','UNREVIEWED') OR NOT EXISTS(SELECT 1 FROM intelligence.records WHERE id=rid AND workspace_id=wid AND intelligence.source_access(actor,wid,source_id,version_id)) THEN RAISE EXCEPTION 'Record access denied' USING ERRCODE='42501'; END IF;
   UPDATE intelligence.records SET review=chosen,reviewed_at=clock_timestamp(),reviewed_by=actor WHERE id=rid;
   INSERT INTO intelligence.reviews(record_id,reviewer,decision,reason) VALUES(rid,actor,chosen,body->>'reason');
  END IF;
  RETURN '{"state":"reviewed"}';
 END IF;
 RAISE EXCEPTION 'Unknown prevention action' USING ERRCODE='22023';
END $$;

CREATE FUNCTION public.engram_prevention_worker(command text,body jsonb DEFAULT '{}') RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();job processing.prevention_jobs;candidate uuid;result jsonb;chunks jsonb;records jsonb;entry jsonb;
 c knowledge.chunks;r intelligence.records;aid uuid;who uuid;snap integrations.github_snapshots;n integer:=0;total integer;
BEGIN
 IF actor IS NULL OR NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled) THEN RAISE EXCEPTION 'Worker required' USING ERRCODE='42501'; END IF;
 IF command='claim' THEN
  UPDATE processing.prevention_jobs SET state='failed',error_code='attempts_exhausted' WHERE state IN ('queued','quota_paused','running') AND attempts>=3 AND coalesce(lease_until,clock_timestamp())<=clock_timestamp();
  UPDATE processing.prevention_jobs j SET state='cancelled',lease_token=NULL WHERE state IN ('queued','running','quota_paused') AND NOT intelligence.job_access(j);
  SELECT j.id INTO candidate FROM processing.prevention_jobs j WHERE intelligence.job_access(j) AND j.attempts<3
   AND (j.kind='extract' OR body->>'github_ready'='true') AND (NOT j.use_ai OR body->>'allow_ai'='true') AND ((j.state IN ('queued','quota_paused') AND j.available_at<=clock_timestamp())
    OR (j.state='running' AND j.lease_until<clock_timestamp())) ORDER BY j.created_at FOR UPDATE SKIP LOCKED LIMIT 1;
  IF candidate IS NULL THEN RETURN NULL; END IF;
  UPDATE processing.prevention_jobs SET state='running',attempts=attempts+1,lease_version=lease_version+1,lease_token=gen_random_uuid(),lease_owner=actor,
   lease_until=clock_timestamp()+interval '120 seconds',error_code=NULL WHERE id=candidate RETURNING * INTO job;
  SELECT count(*) INTO total FROM knowledge.chunks WHERE version_id=job.version_id;
  SELECT coalesce(jsonb_agg(row ORDER BY row.ordinal),'[]') INTO chunks FROM (
   SELECT version_id,ordinal,sha256,text,location FROM knowledge.chunks WHERE version_id=job.version_id ORDER BY ordinal LIMIT 8) row;
  SELECT * INTO snap FROM integrations.github_snapshots WHERE version_id=job.version_id;
  IF job.kind='assess' THEN
   SELECT coalesce(jsonb_agg(row ORDER BY row.observed_at DESC),'[]') INTO records FROM (
    SELECT hist.* FROM intelligence.records hist WHERE hist.workspace_id=job.workspace_id AND lower(hist.component)=lower(snap.locator->>'component')
     AND intelligence.record_access(job.requested_by,hist.id,job.cutoff) ORDER BY hist.observed_at DESC,hist.id LIMIT 12) row;
   UPDATE processing.prevention_jobs SET record_ids=ARRAY(SELECT (value->>'id')::uuid FROM jsonb_array_elements(records)) WHERE id=job.id RETURNING * INTO job;
  ELSE records:='[]'; END IF;
  RETURN to_jsonb(job)||jsonb_build_object('chunks',chunks,'chunk_count',total,'records',records,'record_count',
    (SELECT count(*) FROM intelligence.records hist WHERE hist.workspace_id=job.workspace_id AND lower(hist.component)=lower(snap.locator->>'component') AND intelligence.record_access(job.requested_by,hist.id,job.cutoff)),'locator',snap.locator,'revision',snap.external_revision,'github_repository',
   (SELECT jsonb_build_object('installation_id',gc.installation_id,'github_id',gr.github_id,'full_name',gr.full_name,'prefixes',gr.prefixes)
    FROM integrations.github_repositories gr JOIN integrations.github_connections gc ON gc.id=gr.connection_id WHERE gr.id=snap.repository_id));
 END IF;
 SELECT * INTO job FROM processing.prevention_jobs WHERE id=(body->>'job_id')::uuid FOR UPDATE;
 IF job.id IS NULL OR NOT intelligence.job_access(job) OR job.state<>'running' OR job.lease_owner<>actor OR job.lease_until<=clock_timestamp()
  OR job.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid OR job.lease_version IS DISTINCT FROM (body->>'lease_version')::integer THEN RAISE EXCEPTION 'Stale prevention lease' USING ERRCODE='42501'; END IF;
 IF command='revoke' AND job.kind='assess' THEN
  SELECT * INTO snap FROM integrations.github_snapshots WHERE version_id=job.version_id;
  PERFORM integrations.retire_repository(snap.repository_id,'access_revoked');
  UPDATE processing.prevention_jobs SET state='cancelled',lease_token=NULL,error_code='access_revoked' WHERE id=job.id;
  RETURN '{"state":"cancelled"}';
 ELSIF command='fail' THEN
  UPDATE processing.prevention_jobs SET state=CASE WHEN body->>'code' IN ('quota_paused','provider_quota','disabled') THEN 'quota_paused' ELSE 'failed' END,
   error_code=CASE WHEN body->>'code' IN ('quota_paused','provider_quota','disabled','privacy_blocked','input_limit','invalid_output','provider_unavailable','capacity_paused') THEN body->>'code' ELSE 'analysis_failed' END,
   lease_token=NULL,available_at=clock_timestamp()+interval '5 minutes' WHERE id=job.id;
  RETURN '{"state":"saved"}';
 ELSIF command='complete_records' AND job.kind='extract' THEN
  IF jsonb_typeof(body->'records') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'records')>8 THEN RAISE EXCEPTION 'Record bounds' USING ERRCODE='22023'; END IF;
  FOR entry IN SELECT value FROM jsonb_array_elements(body->'records') LOOP
   SELECT * INTO c FROM knowledge.chunks WHERE version_id=job.version_id AND ordinal=(entry->>'ordinal')::integer;
   IF c.version_id IS NULL OR c.sha256 IS DISTINCT FROM entry->>'sha256' OR position(entry->>'quote' in c.text)<=0
    OR EXISTS(SELECT 1 FROM unnest(ARRAY['component','cause','constraint','recommendation']) k WHERE position(entry->>k in entry->>'quote')<=0)
    THEN RAISE EXCEPTION 'Record evidence mismatch' USING ERRCODE='42501'; END IF;
   INSERT INTO intelligence.records(workspace_id,source_id,version_id,ordinal,job_id,position,kind,title,component,mechanism,cause,constraint_text,recommendation,quote,sha256,stance,origin)
    VALUES(job.workspace_id,job.source_id,job.version_id,c.ordinal,job.id,n,entry->>'kind',entry->>'title',entry->>'component',entry->>'mechanism',entry->>'cause',entry->>'constraint',entry->>'recommendation',entry->>'quote',c.sha256,entry->>'stance',CASE WHEN job.use_ai THEN 'EXTRACTED' ELSE 'IMPORTED' END);
   n:=n+1;
  END LOOP;
  UPDATE processing.prevention_jobs SET state='success',lease_token=NULL,error_code=CASE WHEN n=0 THEN 'no_supported_record' END WHERE id=job.id;
  RETURN jsonb_build_object('state','success','records',n);
 ELSIF command='complete_assessment' AND job.kind='assess' THEN
  IF jsonb_typeof(body->'findings') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'findings')>3 OR body->>'state' NOT IN ('findings','no_supported_findings','insufficient_evidence','conflicting_evidence','analysis_unavailable')
   OR ((body->>'state'='findings')<>(jsonb_array_length(body->'findings')>0)) THEN RAISE EXCEPTION 'Finding bounds' USING ERRCODE='22023'; END IF;
  IF EXISTS(SELECT 1 FROM unnest(job.record_ids) id WHERE NOT intelligence.record_access(job.requested_by,id,job.cutoff)) THEN RAISE EXCEPTION 'Historical evidence changed' USING ERRCODE='42501'; END IF;
  SELECT * INTO snap FROM integrations.github_snapshots WHERE version_id=job.version_id;
  INSERT INTO intelligence.assessments(job_id,workspace_id,source_id,version_id,requested_by,cutoff,revision,component,record_ids,state,limitations,method)
   VALUES(job.id,job.workspace_id,job.source_id,job.version_id,job.requested_by,job.cutoff,snap.external_revision,coalesce(snap.locator->>'component',''),job.record_ids,body->>'state',body->>'limitations',CASE WHEN job.use_ai THEN 'model-v1' ELSE 'rules-v1' END) RETURNING id INTO aid;
  FOR entry IN SELECT value FROM jsonb_array_elements(body->'findings') LOOP
   SELECT * INTO r FROM intelligence.records WHERE id=(entry->>'record_id')::uuid AND id=ANY(job.record_ids) AND workspace_id=job.workspace_id;
   SELECT * INTO c FROM knowledge.chunks WHERE version_id=job.version_id AND ordinal=(entry->>'ordinal')::integer;
   IF r.id IS NULL OR c.version_id IS NULL OR c.sha256 IS DISTINCT FROM entry->>'sha256' OR position(entry->>'change_quote' in c.text)<=0
    OR r.stance<>'REQUIRED' OR r.mechanism IS DISTINCT FROM entry->>'mechanism' OR lower(r.component) IS DISTINCT FROM lower(snap.locator->>'component')
    OR (entry->>'strength'='strong' AND (r.review<>'VERIFIED' OR job.use_ai)) THEN RAISE EXCEPTION 'Finding evidence mismatch' USING ERRCODE='42501'; END IF;
   INSERT INTO intelligence.findings(assessment_id,record_id,version_id,ordinal,sha256,change_quote,file,mechanism,title,reason,recommendation,severity,strength)
    VALUES(aid,r.id,c.version_id,c.ordinal,c.sha256,entry->>'change_quote',entry->>'file',r.mechanism,entry->>'title',entry->>'reason',entry->>'recommendation',entry->>'severity',entry->>'strength');
  END LOOP;
  IF body->>'state'='findings' THEN
   FOR who IN SELECT user_id FROM workspace.memberships WHERE workspace_id=job.workspace_id LOOP
    IF intelligence.assessment_access(who,aid) THEN INSERT INTO operations.risk_notifications(assessment_id,user_id) VALUES(aid,who) ON CONFLICT DO NOTHING; END IF;
   END LOOP;
  END IF;
  UPDATE processing.prevention_jobs SET state='success',lease_token=NULL WHERE id=job.id;
  RETURN jsonb_build_object('state','success','assessment_id',aid);
 END IF;
 RAISE EXCEPTION 'Unknown prevention worker action' USING ERRCODE='22023';
END $$;

ALTER TABLE operations.ai_reservations DROP CONSTRAINT ai_reservations_purpose_check;
ALTER TABLE operations.ai_reservations ADD CONSTRAINT ai_reservations_purpose_check CHECK(purpose IN ('chat','index','extract','prevention'));
ALTER TABLE operations.ai_reservations ADD COLUMN prevention_job_id uuid REFERENCES processing.prevention_jobs(id);
CREATE UNIQUE INDEX prevention_one_model_call ON operations.ai_reservations(prevention_job_id) WHERE prevention_job_id IS NOT NULL;
CREATE OR REPLACE FUNCTION public.engram_ai_budget(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();wid uuid:=(body->>'workspace_id')::uuid;policy operations.ai_policy;
 reservation operations.ai_reservations;budget_now timestamptz:=clock_timestamp();day_start timestamptz;
 purpose text:=body->>'purpose';tokens integer:=(body->>'tokens')::integer;job processing.embedding_jobs;gjob processing.extraction_jobs;pjob processing.prevention_jobs;
BEGIN
 IF actor IS NULL THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command='settle' THEN
  SELECT * INTO reservation FROM operations.ai_reservations r WHERE r.id=(body->>'reservation_id')::uuid AND r.actor=iam.active_user() FOR UPDATE;
  IF reservation.id IS NULL THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
  IF reservation.settled_at IS NOT NULL THEN RETURN '{}'::jsonb; END IF;
  IF body->>'outcome' NOT IN ('success','failed','quota') THEN RAISE EXCEPTION 'Invalid outcome'; END IF;
  UPDATE operations.ai_reservations SET settled_at=budget_now,outcome=body->>'outcome',
   actual_input=CASE WHEN body->>'input_tokens' IS NOT NULL THEN greatest(0,(body->>'input_tokens')::integer) END,
   actual_output=CASE WHEN body->>'output_tokens' IS NOT NULL THEN greatest(0,(body->>'output_tokens')::integer) END
   WHERE id=reservation.id;
  -- Reservations are never refunded after an uncertain network outcome.
  IF body->>'outcome'='quota' THEN UPDATE operations.ai_policy SET paused_until=budget_now+interval '5 minutes' WHERE model=reservation.model; END IF;
  RETURN '{}'::jsonb;
 END IF;
 IF command<>'reserve' OR purpose NOT IN ('chat','index','extract','prevention') OR tokens IS NULL OR tokens NOT BETWEEN 1 AND 30000 THEN RAISE EXCEPTION 'Invalid reservation'; END IF;
 IF purpose='chat' THEN
  IF NOT workspace.is_member(wid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 ELSIF purpose='index' THEN
  SELECT * INTO job FROM processing.embedding_jobs WHERE id=(body->>'job_id')::uuid;
  IF job.id IS NULL OR job.workspace_id<>wid OR job.lease_owner<>actor OR job.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid
   OR job.lease_version IS DISTINCT FROM (body->>'lease_version')::integer OR job.state<>'running' OR job.lease_until<=budget_now
   OR NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled)
   OR NOT knowledge.embedding_access(job.requested_by,job.workspace_id,job.source_id,job.version_id)
   OR body->>'model'<>'gemini-embedding-001' THEN RAISE EXCEPTION 'Invalid lease' USING ERRCODE='42501'; END IF;
 ELSIF purpose='prevention' THEN
  SELECT * INTO pjob FROM processing.prevention_jobs WHERE id=(body->>'job_id')::uuid FOR UPDATE;
  IF pjob.id IS NULL OR pjob.workspace_id<>wid OR NOT pjob.use_ai OR pjob.lease_owner<>actor
   OR pjob.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid OR pjob.lease_version IS DISTINCT FROM (body->>'lease_version')::integer
   OR pjob.state<>'running' OR pjob.lease_until<=budget_now OR NOT intelligence.job_access(pjob)
   OR NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled)
   OR EXISTS(SELECT 1 FROM unnest(pjob.record_ids) rid WHERE NOT intelligence.record_access(pjob.requested_by,rid,pjob.cutoff))
   OR body->>'model'<>'gemini-3.1-flash-lite' THEN RAISE EXCEPTION 'Invalid prevention lease' USING ERRCODE='42501'; END IF;
  IF EXISTS(SELECT 1 FROM operations.ai_reservations WHERE prevention_job_id=pjob.id) THEN RETURN '{"state":"invalid_output"}'; END IF;
 ELSE
  SELECT * INTO gjob FROM processing.extraction_jobs WHERE id=(body->>'job_id')::uuid;
  IF gjob.id IS NULL OR gjob.workspace_id<>wid OR gjob.lease_owner<>actor OR gjob.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid
   OR gjob.lease_version IS DISTINCT FROM (body->>'lease_version')::integer OR gjob.state<>'running' OR gjob.lease_until<=budget_now
   OR NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled)
   OR NOT (SELECT enabled FROM operations.graph_policy)
   OR NOT knowledge.embedding_access(gjob.requested_by,wid,gjob.source_id,gjob.version_id)
   OR body->>'model'<>'gemini-3.1-flash-lite' THEN RAISE EXCEPTION 'Invalid extraction lease' USING ERRCODE='42501'; END IF;
 END IF;
 SELECT * INTO policy FROM operations.ai_policy WHERE model=body->>'model' FOR UPDATE;
 IF policy.model IS NULL OR NOT policy.enabled THEN RETURN jsonb_build_object('state','disabled'); END IF;
 IF policy.paused_until>budget_now OR (purpose='index' AND policy.index_paused_until>budget_now) THEN RETURN jsonb_build_object('state','quota_paused'); END IF;
 day_start:=date_trunc('day',budget_now AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'America/Los_Angeles';
 -- Extraction shares the existing generation caps and yields after recent chat.
 -- At most two background extraction reservations/day, without raising any cap.
 IF purpose IN ('extract','prevention') AND (
  (SELECT count(*) FROM operations.ai_reservations r WHERE r.model=policy.model AND r.purpose IN ('extract','prevention') AND r.created_at>=day_start)>=2
  OR EXISTS(SELECT 1 FROM operations.ai_reservations r WHERE r.model=policy.model AND r.purpose='chat' AND r.created_at>budget_now-interval '5 minutes')) THEN
  RETURN '{"state":"quota_paused"}'; END IF;

 IF (SELECT count(*) FROM operations.ai_reservations WHERE model=policy.model AND created_at>budget_now-interval '60 seconds')>=greatest(1,floor(policy.rpm*0.9))
  OR (SELECT coalesce(sum(reserved_tokens),0) FROM operations.ai_reservations WHERE model=policy.model AND created_at>budget_now-interval '60 seconds')+tokens>floor(policy.tpm*0.9)
  OR (SELECT count(*) FROM operations.ai_reservations WHERE model=policy.model AND created_at>=day_start)>=greatest(1,floor(policy.rpd*0.9))
  OR (SELECT count(*) FROM operations.ai_reservations WHERE workspace_id=wid AND model=policy.model AND created_at>=day_start)>=greatest(1,floor(policy.rpd*0.5))
  OR (SELECT count(*) FROM operations.ai_reservations r WHERE r.actor=iam.active_user() AND r.model=policy.model AND r.created_at>=day_start)>=greatest(1,floor(policy.rpd*0.25))
  OR (purpose='index' AND ((SELECT count(*) FROM operations.ai_reservations r WHERE r.model=policy.model AND r.purpose='index' AND created_at>budget_now-interval '60 seconds')>=greatest(1,floor(policy.rpm*0.25))
   OR (SELECT count(*) FROM operations.ai_reservations r WHERE r.model=policy.model AND r.purpose='index' AND created_at>=day_start)>=greatest(1,floor(policy.rpd*0.25))))
 THEN
  IF purpose='index' THEN
   UPDATE operations.ai_policy SET index_paused_until=CASE WHEN
    (SELECT count(*) FROM operations.ai_reservations r WHERE r.model=policy.model AND r.purpose='index' AND r.created_at>=day_start)>=greatest(1,floor(policy.rpd*0.25))
    OR (SELECT count(*) FROM operations.ai_reservations r WHERE r.model=policy.model AND r.created_at>=day_start)>=greatest(1,floor(policy.rpd*0.9))
    THEN ((budget_now AT TIME ZONE 'America/Los_Angeles')::date+1)::timestamp AT TIME ZONE 'America/Los_Angeles'
    ELSE budget_now+interval '65 seconds' END WHERE model=policy.model;
  END IF;
  RETURN jsonb_build_object('state','quota_paused'); END IF;
 DELETE FROM operations.ai_reservations WHERE created_at<budget_now-interval '90 days';
 INSERT INTO operations.ai_reservations(actor,workspace_id,model,purpose,reserved_tokens,prevention_job_id) VALUES(actor,wid,policy.model,purpose,tokens,pjob.id) RETURNING * INTO reservation;
 RETURN jsonb_build_object('state','reserved','reservation_id',reservation.id);
END $$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA intelligence FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.engram_prevention(text,jsonb),public.engram_prevention_worker(text,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.engram_prevention(text,jsonb),public.engram_prevention_worker(text,jsonb) TO authenticated;
