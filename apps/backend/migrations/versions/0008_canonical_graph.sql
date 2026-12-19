CREATE TABLE operations.graph_policy(singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),enabled boolean NOT NULL DEFAULT false);
INSERT INTO operations.graph_policy DEFAULT VALUES;
CREATE TABLE processing.extraction_jobs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),workspace_id uuid NOT NULL,source_id uuid NOT NULL,version_id uuid NOT NULL,ordinal integer NOT NULL,
 model text NOT NULL DEFAULT 'gemini-3.1-flash-lite' CHECK(model='gemini-3.1-flash-lite'),
 schema_version text NOT NULL DEFAULT 'graph-v1' CHECK(schema_version='graph-v1'),
 requested_by uuid NOT NULL REFERENCES auth.users(id),state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','running','quota_paused','success','failed','cancelled')),
 attempts integer NOT NULL DEFAULT 0,manual_retries integer NOT NULL DEFAULT 0,
 lease_owner uuid,lease_token uuid,lease_version integer NOT NULL DEFAULT 0,lease_until timestamptz,
 available_at timestamptz NOT NULL DEFAULT now(),error_code text,created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(version_id,ordinal),FOREIGN KEY(version_id,ordinal) REFERENCES knowledge.chunks(version_id,ordinal) ON DELETE CASCADE,
 FOREIGN KEY(workspace_id,source_id,version_id) REFERENCES knowledge.versions(workspace_id,source_id,id)
);
CREATE TABLE knowledge.graph_entities (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),workspace_id uuid NOT NULL,source_id uuid NOT NULL,
 kind text NOT NULL CHECK(kind IN ('PROJECT','SYSTEM','COMPONENT','TECHNOLOGY','INCIDENT','ROOT_CAUSE','DECISION','REQUIREMENT','CHANGE','PREVENTIVE_ACTION','LESSON','DOCUMENT')),
 name text NOT NULL CHECK(length(name) BETWEEN 2 AND 120 AND name=btrim(name)),
 normalized_name text GENERATED ALWAYS AS (regexp_replace(normalize(btrim(name),NFKC),'\s+',' ','g') COLLATE "C") STORED,
 UNIQUE(workspace_id,source_id,kind,normalized_name),UNIQUE(workspace_id,source_id,id),
 FOREIGN KEY(workspace_id,source_id) REFERENCES knowledge.sources(workspace_id,id)
);
CREATE TABLE knowledge.graph_facts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),workspace_id uuid NOT NULL,source_id uuid NOT NULL,version_id uuid NOT NULL,ordinal integer NOT NULL,
 job_id uuid NOT NULL REFERENCES processing.extraction_jobs(id) ON DELETE CASCADE,position integer NOT NULL,
 subject uuid NOT NULL,object uuid,predicate text,
 quote text NOT NULL CHECK(length(quote) BETWEEN 8 AND 1200),sha256 text NOT NULL,
 origin text NOT NULL DEFAULT 'EXTRACTED' CHECK(origin IN ('EXTRACTED','INFERRED','MANUAL','IMPORTED')),
 review text NOT NULL DEFAULT 'UNREVIEWED' CHECK(review IN ('UNREVIEWED','VERIFIED','REJECTED','SUPERSEDED','INVALIDATED')),
 reviewed_by uuid REFERENCES auth.users(id),reviewed_at timestamptz,reason text,
 observed_at timestamptz NOT NULL DEFAULT now(),valid_from timestamptz,valid_to timestamptz,
 CHECK((object IS NULL AND predicate IS NULL) OR (object IS NOT NULL AND predicate IS NOT NULL AND subject<>object AND predicate IN (
  'CONTAINS','DEPENDS_ON','USES','AFFECTED','CAUSED_BY','RESOLVED_BY','RESULTED_IN','AFFECTS','SUPERSEDES','DOCUMENTED_IN','IMPLEMENTED_BY','MODIFIES','POTENTIALLY_CONFLICTS_WITH','RELATED_TO','MITIGATES','APPLIES_TO'))),
 UNIQUE(job_id,position),FOREIGN KEY(version_id,ordinal) REFERENCES knowledge.chunks(version_id,ordinal) ON DELETE CASCADE,
 FOREIGN KEY(workspace_id,source_id,version_id) REFERENCES knowledge.versions(workspace_id,source_id,id),
 FOREIGN KEY(workspace_id,source_id,subject) REFERENCES knowledge.graph_entities(workspace_id,source_id,id),
 FOREIGN KEY(workspace_id,source_id,object) REFERENCES knowledge.graph_entities(workspace_id,source_id,id)
);
CREATE TABLE knowledge.graph_reviews (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),fact_id uuid NOT NULL REFERENCES knowledge.graph_facts(id) ON DELETE CASCADE,
 reviewer uuid NOT NULL REFERENCES auth.users(id),previous_review text NOT NULL,next_review text NOT NULL,
 reason text NOT NULL,created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE knowledge.graph_reviews ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON knowledge.graph_reviews FROM PUBLIC,anon,authenticated;
CREATE SEQUENCE processing.graph_revision;
CREATE TABLE processing.graph_outbox (
 fact_id uuid PRIMARY KEY,workspace_id uuid NOT NULL REFERENCES workspace.workspaces(id),source_id uuid NOT NULL,
 revision bigint NOT NULL DEFAULT nextval('processing.graph_revision'),payload jsonb NOT NULL,
 state text NOT NULL DEFAULT 'queued' CHECK(state IN ('queued','running','success','failed')),
 attempts integer NOT NULL DEFAULT 0,lease_owner uuid,lease_token uuid,lease_until timestamptz,
 available_at timestamptz NOT NULL DEFAULT now(),error_code text
);
CREATE INDEX graph_outbox_claim ON processing.graph_outbox(state,available_at);
CREATE INDEX extraction_claim ON processing.extraction_jobs(state,available_at);
CREATE INDEX graph_facts_source ON knowledge.graph_facts(workspace_id,source_id);
ALTER TABLE operations.graph_policy ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge.graph_entities ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge.graph_facts ENABLE ROW LEVEL SECURITY;
ALTER TABLE processing.extraction_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE processing.graph_outbox ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON operations.graph_policy,knowledge.graph_entities,knowledge.graph_facts,processing.extraction_jobs,processing.graph_outbox FROM PUBLIC,anon,authenticated;

CREATE FUNCTION knowledge.graph_changed() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE f knowledge.graph_facts;payload jsonb;sk text;ok text;
BEGIN
 IF TG_OP='DELETE' THEN f:=OLD; ELSE f:=NEW; END IF;
 SELECT kind INTO sk FROM knowledge.graph_entities WHERE id=f.subject;
 SELECT kind INTO ok FROM knowledge.graph_entities WHERE id=f.object;
 payload:=jsonb_build_object('deleted',TG_OP='DELETE' OR f.review IN ('REJECTED','SUPERSEDED','INVALIDATED'),
  'subject',f.subject,'object',f.object,'subject_kind',sk,'object_kind',ok,'predicate',f.predicate,
  'source_id',f.source_id,'version_id',f.version_id,'ordinal',f.ordinal,'review',f.review,'origin',f.origin);
 INSERT INTO processing.graph_outbox(fact_id,workspace_id,source_id,payload) VALUES(f.id,f.workspace_id,f.source_id,payload)
 ON CONFLICT(fact_id) DO UPDATE SET revision=nextval('processing.graph_revision'),payload=EXCLUDED.payload,
  state='queued',attempts=0,lease_token=NULL,error_code=NULL,available_at=now();
 RETURN f;
END $$;
CREATE TRIGGER graph_changed AFTER INSERT OR UPDATE OR DELETE ON knowledge.graph_facts FOR EACH ROW EXECUTE FUNCTION knowledge.graph_changed();
CREATE FUNCTION knowledge.graph_source_changed() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
BEGIN
 IF NEW.deleted_at IS NOT NULL THEN
  DELETE FROM knowledge.graph_facts WHERE source_id=NEW.id;
  DELETE FROM processing.extraction_jobs WHERE source_id=NEW.id;
  DELETE FROM knowledge.graph_entities WHERE source_id=NEW.id;
 ELSIF NEW.latest_version<>OLD.latest_version THEN
  UPDATE knowledge.graph_facts SET review='SUPERSEDED' WHERE source_id=NEW.id AND review NOT IN ('SUPERSEDED','INVALIDATED');
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER graph_source_changed AFTER UPDATE OF deleted_at,latest_version ON knowledge.sources FOR EACH ROW EXECUTE FUNCTION knowledge.graph_source_changed();

CREATE FUNCTION public.engram_graph(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE wid uuid:=(body->>'workspace_id')::uuid;sid uuid:=(body->>'source_id')::uuid;
 actor uuid:=iam.active_user();ver knowledge.versions;result jsonb;reviewed_fact knowledge.graph_facts;
BEGIN
 IF actor IS NULL OR NOT workspace.is_member(wid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command='extract' THEN
  PERFORM 1 FROM knowledge.sources WHERE id=sid AND workspace_id=wid FOR UPDATE;
  IF NOT FOUND OR NOT knowledge.can_manage_source(wid,sid) OR body->>'development_data' IS DISTINCT FROM 'true' THEN
   RAISE EXCEPTION 'Explicit consent and source access required' USING ERRCODE='42501'; END IF;
  IF NOT (SELECT enabled FROM operations.graph_policy) THEN RETURN '{"state":"disabled"}'; END IF;
  SELECT v.* INTO ver FROM knowledge.versions v JOIN knowledge.sources s ON s.id=v.source_id WHERE s.id=sid AND s.workspace_id=wid AND v.number=s.latest_version AND v.status='ready' AND v.development_data_attested_at IS NOT NULL;
  IF ver.id IS NULL THEN RAISE EXCEPTION 'Parse first' USING ERRCODE='22023'; END IF;
  IF pg_database_size(current_database())>=419430400 THEN RETURN '{"state":"capacity_paused"}'; END IF;
  IF (SELECT count(*) FROM knowledge.chunks WHERE version_id=ver.id)>20 THEN RAISE EXCEPTION 'Select a smaller source for this bounded pilot' USING ERRCODE='22023'; END IF;
  INSERT INTO processing.extraction_jobs(workspace_id,source_id,version_id,ordinal,requested_by)
   SELECT wid,sid,ver.id,ordinal,actor FROM knowledge.chunks WHERE version_id=ver.id
   ON CONFLICT(version_id,ordinal) DO UPDATE SET state='queued',attempts=0,requested_by=actor,lease_token=NULL,
    lease_version=processing.extraction_jobs.lease_version+1,manual_retries=processing.extraction_jobs.manual_retries+1,available_at=now()
    WHERE processing.extraction_jobs.state IN ('failed','cancelled','quota_paused') AND processing.extraction_jobs.manual_retries<3;
  RETURN '{"state":"queued"}';
 ELSIF command='status' THEN
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (SELECT j.state,count(*) AS count FROM processing.extraction_jobs j
   JOIN knowledge.versions v ON v.id=j.version_id JOIN knowledge.sources s ON s.id=j.source_id
   WHERE j.workspace_id=wid AND knowledge.can_read_source(wid,j.source_id) AND v.number=s.latest_version AND (sid IS NULL OR sid=j.source_id)
   GROUP BY j.state) row;
  RETURN jsonb_build_object('jobs',result,'enabled',(SELECT enabled FROM operations.graph_policy));
 ELSIF command='list' THEN
  SELECT coalesce(jsonb_agg(row),'[]') INTO result FROM (SELECT f.*,e.name AS subject_name,e.kind AS subject_kind,o.name AS object_name,o.kind AS object_kind,s.name AS source_name,
   c.location,EXISTS(SELECT 1 FROM processing.graph_outbox p WHERE p.fact_id=f.id AND p.state='success') AS projected,
   (SELECT p.state FROM processing.graph_outbox p WHERE p.fact_id=f.id) AS projection_state,knowledge.can_manage_source(wid,f.source_id) AS can_manage
   FROM knowledge.graph_facts f JOIN knowledge.graph_entities e ON e.id=f.subject LEFT JOIN knowledge.graph_entities o ON o.id=f.object
   JOIN knowledge.chunks c ON c.version_id=f.version_id AND c.ordinal=f.ordinal AND c.sha256=f.sha256
   JOIN knowledge.versions v ON v.id=f.version_id JOIN knowledge.sources s ON s.id=f.source_id
   WHERE f.workspace_id=wid AND knowledge.can_read_source(wid,f.source_id) AND v.number=s.latest_version AND v.status='ready'
    AND (sid IS NULL OR sid=f.source_id) AND ((body->>'cursor') IS NULL OR f.id>(body->>'cursor')::uuid)
   ORDER BY f.id LIMIT 100) row;
  RETURN result;
 ELSIF command='review' THEN
  SELECT * INTO reviewed_fact FROM knowledge.graph_facts WHERE id=(body->>'fact_id')::uuid AND workspace_id=wid;
  PERFORM 1 FROM knowledge.sources WHERE id=reviewed_fact.source_id FOR UPDATE;
  IF reviewed_fact.id IS NULL OR NOT knowledge.can_manage_source(wid,reviewed_fact.source_id) OR NOT knowledge.embedding_access(actor,wid,reviewed_fact.source_id,reviewed_fact.version_id) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
  IF NOT EXISTS(SELECT 1 FROM knowledge.chunks c WHERE c.version_id=reviewed_fact.version_id AND c.ordinal=reviewed_fact.ordinal AND c.sha256=reviewed_fact.sha256 AND position(reviewed_fact.quote IN c.text)>0) THEN RAISE EXCEPTION 'Evidence changed' USING ERRCODE='42501'; END IF;
  IF body->>'review' NOT IN ('VERIFIED','REJECTED','UNREVIEWED') OR length(btrim(coalesce(body->>'reason','')) ) NOT BETWEEN 3 AND 500 THEN RAISE EXCEPTION 'Review reason required' USING ERRCODE='22023'; END IF;
  SELECT * INTO reviewed_fact FROM knowledge.graph_facts WHERE id=reviewed_fact.id FOR UPDATE;
  INSERT INTO knowledge.graph_reviews(fact_id,reviewer,previous_review,next_review,reason)
   VALUES(reviewed_fact.id,actor,reviewed_fact.review,body->>'review',body->>'reason');
  UPDATE knowledge.graph_facts SET review=body->>'review',reviewed_by=actor,reviewed_at=clock_timestamp(),reason=body->>'reason' WHERE id=reviewed_fact.id;
  RETURN '{"state":"saved"}';
 ELSIF command='rebuild' THEN
  IF NOT EXISTS(SELECT 1 FROM workspace.workspaces WHERE id=wid AND owner_id=actor) THEN RAISE EXCEPTION 'Owner required' USING ERRCODE='42501'; END IF;
  -- Owners only requeue metadata for sources they can manage, including their tombstones.
  WITH batch AS (SELECT p.fact_id FROM processing.graph_outbox p JOIN knowledge.sources s ON s.id=p.source_id
   WHERE p.workspace_id=wid AND s.created_by=actor AND (sid IS NULL OR sid=p.source_id)
    AND (body->>'cursor' IS NULL OR p.fact_id>(body->>'cursor')::uuid) ORDER BY p.fact_id LIMIT 100),
   updated AS (UPDATE processing.graph_outbox SET revision=nextval('processing.graph_revision'),state='queued',attempts=0,lease_token=NULL,error_code=NULL,available_at=now()
    WHERE fact_id IN (SELECT fact_id FROM batch) RETURNING fact_id)
  SELECT jsonb_build_object('count',count(*),'next_cursor',max(fact_id::text)) INTO result FROM updated;
  RETURN result;
 END IF;
 RAISE EXCEPTION 'Unknown command' USING ERRCODE='22023';
END $$;

CREATE FUNCTION public.engram_graph_worker(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();j processing.extraction_jobs;p processing.graph_outbox;c knowledge.chunks;
 value jsonb;item jsonb;keys jsonb:='{}';eid uuid;sub uuid;obj uuid;pos integer:=0;pred text;result jsonb;
BEGIN
 IF NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled) THEN RAISE EXCEPTION 'Worker required' USING ERRCODE='42501'; END IF;
 IF command='project_claim' THEN
  UPDATE processing.graph_outbox SET state='failed',error_code='attempts_exhausted',lease_token=NULL WHERE state='running' AND attempts>=3 AND lease_until<clock_timestamp();
  SELECT * INTO p FROM processing.graph_outbox WHERE (state='queued' OR (state='running' AND lease_until<clock_timestamp()))
   AND available_at<=clock_timestamp() AND attempts<3 ORDER BY revision FOR UPDATE SKIP LOCKED LIMIT 1;
  IF p.fact_id IS NULL THEN RETURN NULL; END IF;
  UPDATE processing.graph_outbox SET state='running',attempts=attempts+1,lease_owner=actor,lease_token=gen_random_uuid(),lease_until=clock_timestamp()+interval '60 seconds' WHERE fact_id=p.fact_id RETURNING * INTO p;
  RETURN to_jsonb(p);
 ELSIF command IN ('project_complete','project_fail') THEN
  UPDATE processing.graph_outbox SET state=CASE WHEN command='project_complete' THEN 'success' WHEN attempts>=3 THEN 'failed' ELSE 'queued' END,
   error_code=CASE WHEN command='project_fail' THEN 'projection_unavailable' END,available_at=clock_timestamp()+interval '60 seconds',lease_token=NULL
   WHERE fact_id=(body->>'fact_id')::uuid AND revision=(body->>'revision')::bigint AND state='running' AND lease_owner=actor
    AND lease_token=(body->>'lease_token')::uuid AND lease_until>clock_timestamp();
  IF NOT FOUND THEN RAISE EXCEPTION 'Stale projection lease' USING ERRCODE='42501'; END IF;
  RETURN '{}';
 ELSIF command='claim' THEN
  IF NOT (SELECT enabled FROM operations.graph_policy) OR pg_database_size(current_database())>=419430400 THEN RETURN NULL; END IF;
  UPDATE processing.extraction_jobs SET state='cancelled',lease_token=NULL WHERE state IN ('queued','running','quota_paused') AND NOT knowledge.embedding_access(requested_by,workspace_id,source_id,version_id);
  UPDATE processing.extraction_jobs SET state='failed',error_code='attempts_exhausted' WHERE attempts>=3 AND state IN ('quota_paused','running') AND (lease_until IS NULL OR lease_until<clock_timestamp());
  SELECT * INTO j FROM processing.extraction_jobs WHERE (state IN ('queued','quota_paused') OR (state='running' AND lease_until<clock_timestamp()))
   AND available_at<=clock_timestamp() AND attempts<3 ORDER BY created_at,id FOR UPDATE SKIP LOCKED LIMIT 1;
  IF j.id IS NULL THEN RETURN NULL; END IF;
  UPDATE processing.extraction_jobs SET state='running',attempts=attempts+1,lease_owner=actor,lease_token=gen_random_uuid(),lease_version=lease_version+1,lease_until=clock_timestamp()+interval '90 seconds' WHERE id=j.id RETURNING * INTO j;
  SELECT * INTO c FROM knowledge.chunks WHERE version_id=j.version_id AND ordinal=j.ordinal;
  RETURN to_jsonb(j)||jsonb_build_object('job_id',j.id,'text',c.text,'sha256',c.sha256);
 END IF;
 SELECT * INTO j FROM processing.extraction_jobs WHERE id=(body->>'job_id')::uuid;
 PERFORM 1 FROM knowledge.sources WHERE id=j.source_id FOR UPDATE;
 SELECT * INTO j FROM processing.extraction_jobs WHERE id=(body->>'job_id')::uuid FOR UPDATE;
 IF j.id IS NULL OR j.state<>'running' OR j.lease_owner<>actor OR j.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid OR j.lease_version IS DISTINCT FROM (body->>'lease_version')::integer OR j.lease_until<=clock_timestamp() THEN RAISE EXCEPTION 'Invalid lease' USING ERRCODE='42501'; END IF;
 IF NOT knowledge.embedding_access(j.requested_by,j.workspace_id,j.source_id,j.version_id) THEN UPDATE processing.extraction_jobs SET state='cancelled',lease_token=NULL WHERE id=j.id; RETURN '{"state":"cancelled"}'; END IF;
 IF command='fail' THEN
  UPDATE processing.extraction_jobs SET state=CASE WHEN body->>'code' IN ('disabled','quota_paused','provider_quota') THEN 'quota_paused' ELSE 'failed' END,
   attempts=CASE WHEN body->>'code' IN ('disabled','quota_paused') THEN greatest(0,attempts-1) ELSE attempts END,
   error_code=CASE WHEN body->>'code' IN ('disabled','quota_paused','provider_quota','privacy_blocked','invalid_output','provider_unavailable') THEN body->>'code' ELSE 'worker_error' END,
   available_at=clock_timestamp()+interval '5 minutes',lease_token=NULL WHERE id=j.id;
  RETURN '{}';
 ELSIF command<>'complete' THEN RAISE EXCEPTION 'Unknown command' USING ERRCODE='22023'; END IF;
 value:=body->'extraction';
 IF jsonb_typeof(value->'entities') IS DISTINCT FROM 'array' OR jsonb_typeof(value->'relationships') IS DISTINCT FROM 'array'
  OR jsonb_array_length(value->'entities')>12 OR jsonb_array_length(value->'relationships')>16 THEN RAISE EXCEPTION 'Invalid extraction' USING ERRCODE='22023'; END IF;
 SELECT * INTO c FROM knowledge.chunks WHERE version_id=j.version_id AND ordinal=j.ordinal;
 FOR item IN SELECT * FROM jsonb_array_elements(value->'entities') LOOP
  IF item->>'key' !~ '^[a-z][a-z0-9_]{0,23}$' OR keys ? (item->>'key') OR length(item->>'quote') NOT BETWEEN 8 AND 1200
   OR position(item->>'quote' IN c.text)=0 OR position(item->>'name' IN item->>'quote')=0 THEN RAISE EXCEPTION 'Invalid entity evidence' USING ERRCODE='22023'; END IF;
  INSERT INTO knowledge.graph_entities(workspace_id,source_id,kind,name) VALUES(j.workspace_id,j.source_id,item->>'kind',item->>'name')
   ON CONFLICT(workspace_id,source_id,kind,normalized_name) DO UPDATE SET name=knowledge.graph_entities.name RETURNING id INTO eid;
  keys:=keys||jsonb_build_object(item->>'key',eid);
  INSERT INTO knowledge.graph_facts(workspace_id,source_id,version_id,ordinal,job_id,position,subject,quote,sha256)
   VALUES(j.workspace_id,j.source_id,j.version_id,j.ordinal,j.id,pos,eid,item->>'quote',c.sha256);pos:=pos+1;
 END LOOP;
 FOR item IN SELECT * FROM jsonb_array_elements(value->'relationships') LOOP
  sub:=(keys->>(item->>'subject'))::uuid;obj:=(keys->>(item->>'object'))::uuid;pred:=item->>'predicate';
  IF sub IS NULL OR obj IS NULL OR sub=obj OR length(item->>'quote') NOT BETWEEN 8 AND 1200 OR position(item->>'quote' IN c.text)=0
   OR NOT EXISTS(SELECT 1 FROM knowledge.graph_entities WHERE id=sub AND position(name IN item->>'quote')>0)
   OR NOT EXISTS(SELECT 1 FROM knowledge.graph_entities WHERE id=obj AND position(name IN item->>'quote')>0) THEN RAISE EXCEPTION 'Invalid relationship evidence' USING ERRCODE='22023'; END IF;
  INSERT INTO knowledge.graph_facts(workspace_id,source_id,version_id,ordinal,job_id,position,subject,object,predicate,quote,sha256)
   VALUES(j.workspace_id,j.source_id,j.version_id,j.ordinal,j.id,pos,sub,obj,pred,item->>'quote',c.sha256);pos:=pos+1;
 END LOOP;
 UPDATE processing.extraction_jobs SET state='success',lease_token=NULL,error_code=NULL WHERE id=j.id;
 RETURN jsonb_build_object('state','saved','facts',pos);
END $$;
REVOKE ALL ON FUNCTION knowledge.graph_changed(),knowledge.graph_source_changed() FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION public.engram_graph(text,jsonb),public.engram_graph_worker(text,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.engram_graph(text,jsonb),public.engram_graph_worker(text,jsonb) TO authenticated;

ALTER TABLE operations.ai_reservations DROP CONSTRAINT ai_reservations_purpose_check;
ALTER TABLE operations.ai_reservations ADD CONSTRAINT ai_reservations_purpose_check CHECK(purpose IN ('chat','index','extract'));
CREATE OR REPLACE FUNCTION public.engram_ai_budget(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE actor uuid:=iam.active_user();wid uuid:=(body->>'workspace_id')::uuid;policy operations.ai_policy;
 reservation operations.ai_reservations;budget_now timestamptz:=clock_timestamp();day_start timestamptz;
 purpose text:=body->>'purpose';tokens integer:=(body->>'tokens')::integer;job processing.embedding_jobs;gjob processing.extraction_jobs;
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
 IF command<>'reserve' OR purpose NOT IN ('chat','index','extract') OR tokens IS NULL OR tokens NOT BETWEEN 1 AND 30000 THEN RAISE EXCEPTION 'Invalid reservation'; END IF;
 IF purpose='chat' THEN
  IF NOT workspace.is_member(wid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 ELSIF purpose='index' THEN
  SELECT * INTO job FROM processing.embedding_jobs WHERE id=(body->>'job_id')::uuid;
  IF job.id IS NULL OR job.workspace_id<>wid OR job.lease_owner<>actor OR job.lease_token IS DISTINCT FROM (body->>'lease_token')::uuid
   OR job.lease_version IS DISTINCT FROM (body->>'lease_version')::integer OR job.state<>'running' OR job.lease_until<=budget_now
   OR NOT EXISTS(SELECT 1 FROM processing.worker_grants WHERE user_id=actor AND enabled)
   OR NOT knowledge.embedding_access(job.requested_by,job.workspace_id,job.source_id,job.version_id)
   OR body->>'model'<>'gemini-embedding-001' THEN RAISE EXCEPTION 'Invalid lease' USING ERRCODE='42501'; END IF;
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
 IF purpose='extract' AND (
  (SELECT count(*) FROM operations.ai_reservations r WHERE r.model=policy.model AND r.purpose='extract' AND r.created_at>=day_start)>=2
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
 INSERT INTO operations.ai_reservations(actor,workspace_id,model,purpose,reserved_tokens) VALUES(actor,wid,policy.model,purpose,tokens) RETURNING * INTO reservation;
 RETURN jsonb_build_object('state','reserved','reservation_id',reservation.id);
END $$;
