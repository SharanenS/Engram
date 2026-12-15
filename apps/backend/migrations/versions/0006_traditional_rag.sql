CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
CREATE SCHEMA operations;
REVOKE ALL ON SCHEMA operations FROM PUBLIC,anon,authenticated;
CREATE TABLE operations.ai_policy (
 model text PRIMARY KEY CHECK(model IN ('gemini-embedding-001','gemini-3.1-flash-lite')),
 enabled boolean NOT NULL DEFAULT false,
 rpm integer NOT NULL CHECK(rpm BETWEEN 1 AND 100),
 tpm integer NOT NULL CHECK(tpm BETWEEN 1000 AND 1000000),
 rpd integer NOT NULL CHECK(rpd BETWEEN 1 AND 1000),
 index_paused_until timestamptz,
 paused_until timestamptz
);
-- Deliberately conservative application caps, NOT provider quota observations.
INSERT INTO operations.ai_policy(model,rpm,tpm,rpd) VALUES
 ('gemini-embedding-001',5,20000,100),('gemini-3.1-flash-lite',2,30000,20);
CREATE TABLE operations.ai_reservations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), actor uuid NOT NULL REFERENCES auth.users(id),
 workspace_id uuid NOT NULL REFERENCES workspace.workspaces(id), model text NOT NULL REFERENCES operations.ai_policy(model),
 purpose text NOT NULL CHECK(purpose IN ('chat','index')), reserved_tokens integer NOT NULL CHECK(reserved_tokens BETWEEN 1 AND 30000),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), settled_at timestamptz,
 outcome text CHECK(outcome IN ('success','failed','quota')), actual_input integer, actual_output integer
);
CREATE INDEX ai_window ON operations.ai_reservations(model,created_at);
CREATE TABLE processing.embedding_jobs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL,
 source_id uuid NOT NULL,version_id uuid NOT NULL,ordinal integer NOT NULL,
 requested_by uuid NOT NULL REFERENCES auth.users(id),
 state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','running','quota_paused','success','failed','cancelled')),
 manual_retries integer NOT NULL DEFAULT 0,available_at timestamptz NOT NULL DEFAULT now(),
 attempts integer NOT NULL DEFAULT 0,lease_version integer NOT NULL DEFAULT 0,
 lease_token uuid,lease_owner uuid REFERENCES auth.users(id),lease_until timestamptz,
 error_code text,created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(version_id,ordinal),
 FOREIGN KEY(version_id,ordinal) REFERENCES knowledge.chunks(version_id,ordinal) ON DELETE CASCADE,
 FOREIGN KEY(workspace_id,source_id,version_id) REFERENCES knowledge.versions(workspace_id,source_id,id)
);
CREATE INDEX embedding_claim ON processing.embedding_jobs(state,created_at);
CREATE TABLE knowledge.embeddings (
 workspace_id uuid NOT NULL,source_id uuid NOT NULL,version_id uuid NOT NULL,ordinal integer NOT NULL,
 space text NOT NULL CHECK(space='gemini-embedding-001:768:retrieval:l2:v1'),
 sha256 text NOT NULL,embedding extensions.vector(768) NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(version_id,ordinal,space),
 FOREIGN KEY(version_id,ordinal) REFERENCES knowledge.chunks(version_id,ordinal) ON DELETE CASCADE,
 FOREIGN KEY(workspace_id,source_id,version_id) REFERENCES knowledge.versions(workspace_id,source_id,id)
);
ALTER TABLE operations.ai_policy ENABLE ROW LEVEL SECURITY;
ALTER TABLE operations.ai_reservations ENABLE ROW LEVEL SECURITY;
ALTER TABLE processing.embedding_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge.embeddings ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON operations.ai_policy,operations.ai_reservations,processing.embedding_jobs,knowledge.embeddings FROM PUBLIC,anon,authenticated;

CREATE FUNCTION knowledge.vector768(value jsonb) RETURNS extensions.vector
LANGUAGE plpgsql IMMUTABLE SET search_path='' AS $$
DECLARE norm double precision; vector_value extensions.vector;
BEGIN
 IF jsonb_typeof(value) IS DISTINCT FROM 'array' OR jsonb_array_length(value)<>768 THEN
  RAISE EXCEPTION 'Invalid vector' USING ERRCODE='22023'; END IF;
 IF EXISTS(SELECT 1 FROM jsonb_array_elements(value) x WHERE jsonb_typeof(x)<>'number' OR abs(x::text::double precision)>1) THEN
  RAISE EXCEPTION 'Invalid vector' USING ERRCODE='22023'; END IF;
 SELECT sqrt(sum(power(x::text::double precision,2))) INTO norm FROM jsonb_array_elements(value) x;
 IF norm NOT BETWEEN 0.999 AND 1.001 THEN RAISE EXCEPTION 'Invalid normalization' USING ERRCODE='22023'; END IF;
 vector_value:=value::text::extensions.vector(768); RETURN vector_value;
END $$;

CREATE FUNCTION public.engram_rag(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();wid uuid:=(body->>'workspace_id')::uuid;
 sid uuid:=(body->>'source_id')::uuid;ver knowledge.versions; result jsonb; query_vector extensions.vector;
BEGIN
 IF actor IS NULL OR NOT workspace.is_member(wid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command='index' THEN
  PERFORM 1 FROM knowledge.sources WHERE id=sid AND workspace_id=wid FOR UPDATE;
  IF NOT FOUND OR NOT knowledge.can_manage_source(wid,sid) OR body->>'development_data' IS DISTINCT FROM 'true' THEN
   RAISE EXCEPTION 'Explicit consent and source access required' USING ERRCODE='42501'; END IF;
  SELECT v.* INTO ver FROM knowledge.versions v JOIN knowledge.sources s ON s.id=v.source_id
   WHERE s.id=sid AND s.workspace_id=wid AND v.number=s.latest_version AND v.status='ready';
  IF ver.id IS NULL THEN RAISE EXCEPTION 'Parse first' USING ERRCODE='22023'; END IF;
  IF NOT EXISTS(SELECT 1 FROM operations.ai_policy WHERE model='gemini-embedding-001' AND enabled) THEN
   RETURN jsonb_build_object('state','disabled'); END IF;
  IF pg_database_size(current_database())>=419430400 THEN RETURN jsonb_build_object('state','capacity_paused'); END IF;
  INSERT INTO processing.embedding_jobs(workspace_id,source_id,version_id,ordinal,requested_by)
   SELECT wid,sid,ver.id,c.ordinal,actor FROM knowledge.chunks c WHERE c.version_id=ver.id
   ON CONFLICT(version_id,ordinal) DO UPDATE SET state='queued',requested_by=actor,attempts=0,available_at=now(),
    manual_retries=processing.embedding_jobs.manual_retries+1,
    lease_token=NULL,lease_version=processing.embedding_jobs.lease_version+1
    WHERE processing.embedding_jobs.state IN ('quota_paused','failed','cancelled') AND processing.embedding_jobs.manual_retries<3;
  RETURN jsonb_build_object('state','queued');
 ELSIF command='status' THEN
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (
   SELECT s.id AS source_id,s.name,v.sha256,count(c.ordinal) AS chunks,
    count(e.ordinal) AS indexed,
    count(j.id) FILTER(WHERE j.state='quota_paused') AS paused,
    count(j.id) FILTER(WHERE j.state='failed') AS failed,
    count(j.id) FILTER(WHERE j.state IN ('queued','running')) AS pending
   FROM knowledge.sources s JOIN knowledge.versions v ON v.source_id=s.id AND v.number=s.latest_version
   LEFT JOIN knowledge.chunks c ON c.version_id=v.id
   LEFT JOIN knowledge.embeddings e ON e.version_id=c.version_id AND e.ordinal=c.ordinal
   LEFT JOIN processing.embedding_jobs j ON j.version_id=c.version_id AND j.ordinal=c.ordinal
   WHERE s.workspace_id=wid AND knowledge.can_read_source(wid,s.id) AND (sid IS NULL OR s.id=sid)
   GROUP BY s.id,v.sha256 ORDER BY s.id LIMIT 100) row;
  RETURN jsonb_build_object('sources',result,'enabled',EXISTS(SELECT 1 FROM operations.ai_policy WHERE enabled));
 ELSIF command='search' THEN
  query_vector:=knowledge.vector768(body->'vector');
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (
   SELECT c.version_id,c.ordinal,c.source_id,c.text,c.location,c.sha256,s.name,v.number,
    1-(e.embedding OPERATOR(extensions.<=>) query_vector) AS score
   FROM knowledge.embeddings e JOIN knowledge.chunks c ON c.version_id=e.version_id AND c.ordinal=e.ordinal AND c.sha256=e.sha256
   JOIN knowledge.versions v ON v.id=c.version_id JOIN knowledge.sources s ON s.id=c.source_id
   WHERE e.workspace_id=wid AND v.status='ready' AND v.number=s.latest_version
    AND knowledge.can_read_source(wid,s.id) AND v.development_data_attested_at IS NOT NULL
    AND e.space='gemini-embedding-001:768:retrieval:l2:v1'
   ORDER BY e.embedding OPERATOR(extensions.<=>) query_vector,c.version_id,c.ordinal LIMIT 20) row;
  RETURN result;
 ELSIF command='evidence' THEN
  IF jsonb_typeof(body->'references') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'references') NOT BETWEEN 1 AND 8 THEN
   RAISE EXCEPTION 'Invalid references' USING ERRCODE='22023'; END IF;
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (
   SELECT c.*,s.name,v.number FROM knowledge.chunks c JOIN knowledge.versions v ON v.id=c.version_id
   JOIN knowledge.sources s ON s.id=c.source_id
   WHERE c.workspace_id=wid AND v.status='ready' AND v.number=s.latest_version
    AND knowledge.can_read_source(wid,s.id) AND EXISTS(SELECT 1 FROM jsonb_array_elements(body->'references') r
      WHERE r->>'version_id'=c.version_id::text AND (r->>'ordinal')::integer=c.ordinal AND r->>'sha256'=c.sha256)
   ORDER BY c.version_id,c.ordinal) row;
  RETURN result;
 ELSIF command='usage' THEN
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (
   SELECT model,count(*) AS requests,sum(reserved_tokens) AS reserved_token_upper_bound,
    sum(actual_input) AS reported_input_tokens,sum(actual_output) AS reported_output_tokens,
    count(actual_input) AS input_reporting_requests,count(actual_output) AS output_reporting_requests
   FROM operations.ai_reservations WHERE workspace_id=wid AND created_at>=date_trunc('day',clock_timestamp() AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'America/Los_Angeles'
   GROUP BY model) row;
  RETURN result;
 END IF;
 RAISE EXCEPTION 'Unknown command' USING ERRCODE='22023';
END $$;

CREATE FUNCTION public.engram_ai_budget(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();wid uuid:=(body->>'workspace_id')::uuid;policy operations.ai_policy;
 reservation operations.ai_reservations;budget_now timestamptz:=clock_timestamp();day_start timestamptz;
 purpose text:=body->>'purpose';tokens integer:=(body->>'tokens')::integer;job processing.embedding_jobs;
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
 IF command<>'reserve' OR purpose NOT IN ('chat','index') OR tokens IS NULL OR tokens NOT BETWEEN 1 AND 30000 THEN RAISE EXCEPTION 'Invalid reservation'; END IF;
 IF purpose='chat' THEN
  IF NOT workspace.is_member(wid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 ELSE
  SELECT * INTO job FROM processing.embedding_jobs WHERE id=(body->>'job_id')::uuid;
  IF job.id IS NULL OR job.workspace_id<>wid OR job.lease_owner<>actor OR job.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid
   OR job.lease_version IS DISTINCT FROM (body->>'lease_version')::integer OR job.state<>'running' OR job.lease_until<=budget_now
   OR NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled)
   OR NOT knowledge.embedding_access(job.requested_by,job.workspace_id,job.source_id,job.version_id)
   OR body->>'model'<>'gemini-embedding-001' THEN RAISE EXCEPTION 'Invalid lease' USING ERRCODE='42501'; END IF;
 END IF;
 SELECT * INTO policy FROM operations.ai_policy WHERE model=body->>'model' FOR UPDATE;
 IF policy.model IS NULL OR NOT policy.enabled THEN RETURN jsonb_build_object('state','disabled'); END IF;
 IF policy.paused_until>budget_now OR (purpose='index' AND policy.index_paused_until>budget_now) THEN RETURN jsonb_build_object('state','quota_paused'); END IF;
 day_start:=date_trunc('day',budget_now AT TIME ZONE 'America/Los_Angeles') AT TIME ZONE 'America/Los_Angeles';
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
 INSERT INTO operations.ai_reservations(actor,workspace_id,model,purpose,reserved_tokens) VALUES(actor,wid,policy.model,purpose,tokens) RETURNING * INTO reservation;
 RETURN jsonb_build_object('state','reserved','reservation_id',reservation.id);
END $$;

CREATE FUNCTION knowledge.embedding_access(requester uuid,wid uuid,sid uuid,vid uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path='' AS $$
 SELECT EXISTS(SELECT 1 FROM knowledge.sources s JOIN knowledge.versions v ON v.source_id=s.id
  JOIN workspace.memberships m ON m.workspace_id=s.workspace_id AND m.user_id=requester
  WHERE s.id=sid AND s.workspace_id=wid AND s.deleted_at IS NULL AND v.id=vid AND v.number=s.latest_version AND v.status='ready'
   AND v.development_data_attested_at IS NOT NULL AND (s.created_by=requester OR s.visibility='workspace'));
$$;
CREATE FUNCTION public.engram_embedding_worker(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();job processing.embedding_jobs;c knowledge.chunks;result jsonb;cached extensions.vector;
BEGIN
 IF NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command='claim' THEN
  IF pg_database_size(current_database())>=419430400 THEN RETURN NULL; END IF;
  UPDATE processing.embedding_jobs SET state='failed',error_code='attempts_exhausted' WHERE state='quota_paused' AND attempts>=3;
  IF NOT EXISTS(SELECT 1 FROM operations.ai_policy WHERE model='gemini-embedding-001' AND enabled
    AND coalesce(paused_until,clock_timestamp())<=clock_timestamp() AND coalesce(index_paused_until,clock_timestamp())<=clock_timestamp()) THEN RETURN NULL; END IF;
  UPDATE processing.embedding_jobs j SET state='cancelled',lease_token=NULL WHERE state IN ('queued','running','quota_paused')
   AND NOT knowledge.embedding_access(j.requested_by,j.workspace_id,j.source_id,j.version_id);
  UPDATE processing.embedding_jobs SET state='failed',error_code='attempts_exhausted',lease_token=NULL WHERE state='running' AND lease_until<clock_timestamp() AND attempts>=3;
  SELECT * INTO job FROM processing.embedding_jobs j WHERE (state IN ('queued','quota_paused') OR (state='running' AND lease_until<clock_timestamp()))
   AND available_at<=clock_timestamp()
   AND attempts<3 AND knowledge.embedding_access(j.requested_by,j.workspace_id,j.source_id,j.version_id)
   ORDER BY created_at,id FOR UPDATE SKIP LOCKED LIMIT 1;
  IF job.id IS NULL THEN RETURN NULL; END IF;
  UPDATE processing.embedding_jobs SET state='running',attempts=attempts+1,lease_owner=actor,lease_token=gen_random_uuid(),
   lease_version=lease_version+1,lease_until=clock_timestamp()+interval '90 seconds' WHERE id=job.id RETURNING * INTO job;
  SELECT * INTO c FROM knowledge.chunks WHERE version_id=job.version_id AND ordinal=job.ordinal;
  SELECT embedding INTO cached FROM knowledge.embeddings e WHERE e.source_id=job.source_id AND e.workspace_id=job.workspace_id AND e.sha256=c.sha256 LIMIT 1;
  RETURN to_jsonb(job)||jsonb_build_object('text',c.text,'sha256',c.sha256,'cached',cached::text::jsonb);
 END IF;
 -- Same source-before-job lock order as deletion.
 SELECT * INTO job FROM processing.embedding_jobs WHERE id=(body->>'job_id')::uuid;
 PERFORM 1 FROM knowledge.sources WHERE id=job.source_id FOR UPDATE;
 SELECT * INTO job FROM processing.embedding_jobs WHERE id=(body->>'job_id')::uuid FOR UPDATE;
 IF job.id IS NULL OR job.state<>'running' OR job.lease_owner<>actor OR job.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid
  OR job.lease_version IS DISTINCT FROM (body->>'lease_version')::integer OR job.lease_until<=clock_timestamp() THEN RAISE EXCEPTION 'Invalid lease' USING ERRCODE='42501'; END IF;
 IF NOT knowledge.embedding_access(job.requested_by,job.workspace_id,job.source_id,job.version_id) THEN
  UPDATE processing.embedding_jobs SET state='cancelled',lease_token=NULL WHERE id=job.id; RETURN jsonb_build_object('state','cancelled'); END IF;
 IF command='complete' THEN
  IF pg_database_size(current_database())>=471859200 THEN
   UPDATE processing.embedding_jobs SET state='quota_paused',error_code='capacity_pause',lease_token=NULL WHERE id=job.id; RETURN jsonb_build_object('state','quota_paused'); END IF;
  SELECT * INTO c FROM knowledge.chunks WHERE version_id=job.version_id AND ordinal=job.ordinal;
  INSERT INTO knowledge.embeddings(workspace_id,source_id,version_id,ordinal,space,sha256,embedding)
   VALUES(job.workspace_id,job.source_id,job.version_id,job.ordinal,'gemini-embedding-001:768:retrieval:l2:v1',c.sha256,knowledge.vector768(body->'vector'))
   ON CONFLICT(version_id,ordinal,space) DO NOTHING;
  UPDATE processing.embedding_jobs SET state='success',lease_token=NULL,error_code=NULL WHERE id=job.id;
 ELSIF command='fail' THEN
  UPDATE processing.embedding_jobs SET state=CASE WHEN body->>'code' IN ('quota_paused','provider_quota','disabled') THEN 'quota_paused' ELSE 'failed' END,
   attempts=CASE WHEN body->>'code' IN ('quota_paused','disabled') THEN greatest(0,attempts-1) ELSE attempts END,
   available_at=clock_timestamp()+interval '65 seconds',
   error_code=CASE WHEN body->>'code' IN ('quota_paused','provider_quota','disabled','privacy_blocked','provider_unavailable','invalid_output') THEN body->>'code' ELSE 'worker_error' END,
   lease_token=NULL WHERE id=job.id;
 ELSE RAISE EXCEPTION 'Unknown command'; END IF;
 RETURN jsonb_build_object('state','saved');
END $$;

-- Immediate derivative cleanup is in the same source deletion transaction.
CREATE FUNCTION knowledge.invalidate_embeddings() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
BEGIN
 IF NEW.deleted_at IS NOT NULL THEN
  DELETE FROM knowledge.embeddings WHERE source_id=NEW.id;
  DELETE FROM processing.embedding_jobs WHERE source_id=NEW.id;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER invalidate_embeddings AFTER UPDATE OF deleted_at ON knowledge.sources FOR EACH ROW EXECUTE FUNCTION knowledge.invalidate_embeddings();
REVOKE ALL ON FUNCTION knowledge.vector768(jsonb),knowledge.embedding_access(uuid,uuid,uuid,uuid),knowledge.invalidate_embeddings() FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.engram_rag(text,jsonb),public.engram_ai_budget(text,jsonb),public.engram_embedding_worker(text,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.engram_rag(text,jsonb),public.engram_ai_budget(text,jsonb),public.engram_embedding_worker(text,jsonb) TO authenticated;
