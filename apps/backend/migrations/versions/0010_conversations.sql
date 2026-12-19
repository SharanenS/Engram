CREATE SCHEMA assistant;
REVOKE ALL ON SCHEMA assistant FROM PUBLIC,anon,authenticated;
CREATE TABLE assistant.conversations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspace.workspaces(id) ON DELETE CASCADE,
 user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
 title text NOT NULL DEFAULT 'New conversation' CHECK(length(btrim(title)) BETWEEN 1 AND 80),
 attachment_ids jsonb NOT NULL DEFAULT '[]' CHECK(jsonb_typeof(attachment_ids)='array' AND jsonb_array_length(attachment_ids)<=20),
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX conversations_owner ON assistant.conversations(user_id,workspace_id,updated_at DESC);
CREATE TABLE assistant.turns (
 id uuid PRIMARY KEY, conversation_id uuid NOT NULL REFERENCES assistant.conversations(id) ON DELETE CASCADE,
 question text NOT NULL CHECK(length(btrim(question)) BETWEEN 1 AND 1200),
 options jsonb NOT NULL DEFAULT '{}', state text NOT NULL DEFAULT 'running' CHECK(state IN ('running','complete','cancelled','interrupted')),
 stage text NOT NULL DEFAULT 'ready', checkpoint jsonb NOT NULL DEFAULT '{}', result jsonb,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 CHECK(pg_column_size(options)<=5000), CHECK(pg_column_size(checkpoint)<=6000), CHECK(pg_column_size(result)<=60000)
);
CREATE INDEX turns_conversation ON assistant.turns(conversation_id,created_at,id);
CREATE TABLE assistant.feedback (
 turn_id uuid PRIMARY KEY REFERENCES assistant.turns(id) ON DELETE CASCADE,
 rating integer NOT NULL CHECK(rating IN (-1,1)), reason text NOT NULL DEFAULT '' CHECK(length(reason)<=500),
 updated_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE assistant.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant.turns ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant.feedback ENABLE ROW LEVEL SECURITY;
-- No raw history/checkpoint table grants: every read must pass live evidence checks.
REVOKE ALL ON ALL TABLES IN SCHEMA assistant FROM PUBLIC,anon,authenticated;

CREATE FUNCTION assistant.visible_result(wid uuid,payload jsonb) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path='' AS $$
DECLARE refs jsonb;current_rows jsonb;item jsonb;
BEGIN
 IF payload IS NULL THEN RETURN NULL; END IF;
 IF payload->>'state' NOT IN ('answered','search_results') THEN RETURN payload; END IF;
 IF jsonb_typeof(payload->'evidence') IS DISTINCT FROM 'array' OR jsonb_array_length(payload->'evidence') NOT BETWEEN 1 AND 8 THEN
  RETURN jsonb_build_object('state','evidence_changed','claims','[]'::jsonb,'evidence','[]'::jsonb); END IF;
 SELECT jsonb_agg(jsonb_build_object('version_id',e->'version_id','ordinal',e->'ordinal','sha256',e->'sha256')) INTO refs
 FROM jsonb_array_elements(payload->'evidence') e;
 current_rows:=public.engram_rag('evidence',jsonb_build_object('workspace_id',wid,'references',refs));
 IF jsonb_array_length(current_rows)<>jsonb_array_length(refs) OR EXISTS(
  SELECT 1 FROM jsonb_array_elements(refs) r WHERE NOT EXISTS(
   SELECT 1 FROM jsonb_array_elements(current_rows) c WHERE c->'version_id'=r->'version_id' AND c->'ordinal'=r->'ordinal' AND c->'sha256'=r->'sha256')) THEN
  RETURN jsonb_build_object('state','evidence_changed','claims','[]'::jsonb,'evidence','[]'::jsonb); END IF;
 -- Rehydrate source text/names from canonical storage, never from saved answer snapshots.
 SELECT jsonb_agg(c || jsonb_build_object('context_role','match')) INTO current_rows
 FROM jsonb_array_elements(payload->'evidence') old
 JOIN jsonb_array_elements(current_rows) c ON c->'version_id'=old->'version_id' AND c->'ordinal'=old->'ordinal' AND c->'sha256'=old->'sha256';
 FOR item IN SELECT value FROM jsonb_array_elements(coalesce(payload->'claims','[]')) LOOP
  IF NOT EXISTS(SELECT 1 FROM jsonb_array_elements(payload->'evidence') WITH ORDINALITY e(value,n)
   JOIN jsonb_array_elements(current_rows) c ON c->'version_id'=e.value->'version_id' AND c->'ordinal'=e.value->'ordinal'
   WHERE n=(item->>'evidence_id')::integer AND position(item->>'quote' IN c->>'text')>0) THEN
   RETURN jsonb_build_object('state','evidence_changed','claims','[]'::jsonb,'evidence','[]'::jsonb); END IF;
 END LOOP;
 -- Keep the original citation order while replacing each canonical row.
 SELECT jsonb_agg(jsonb_build_object('version_id',c->'version_id','ordinal',c->'ordinal','sha256',c->'sha256',
  'source_id',c->'source_id','name',c->'name','number',c->'number','location',c->'location','text',c->'text','context_role','match') ORDER BY old.n)
 INTO current_rows FROM jsonb_array_elements(payload->'evidence') WITH ORDINALITY old(value,n)
 JOIN jsonb_array_elements(current_rows) c ON c->'version_id'=old.value->'version_id' AND c->'ordinal'=old.value->'ordinal' AND c->'sha256'=old.value->'sha256';
 RETURN jsonb_set(payload,'{evidence}',current_rows);
END $$;
REVOKE ALL ON FUNCTION assistant.visible_result(uuid,jsonb) FROM PUBLIC,anon,authenticated;

CREATE FUNCTION public.engram_chat(command text,body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE u uuid:=iam.active_user();wid uuid:=(body->>'workspace_id')::uuid;
 cid uuid:=(body->>'conversation_id')::uuid;tid uuid:=(body->>'turn_id')::uuid;
 conv assistant.conversations;turn assistant.turns;rows jsonb;opts jsonb;outcome jsonb;
BEGIN
 IF u IS NULL OR NOT workspace.is_member(wid) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command='list' THEN
  IF length(coalesce(body->>'search',''))>80 THEN RAISE EXCEPTION 'Invalid search' USING ERRCODE='22023'; END IF;
  SELECT coalesce(jsonb_agg(row),'[]') INTO rows FROM (SELECT id,title,updated_at FROM assistant.conversations
   WHERE user_id=u AND workspace_id=wid AND position(lower(coalesce(body->>'search','')) IN lower(title))>0
   ORDER BY updated_at DESC,id LIMIT 50) row; RETURN rows;
 ELSIF command='create' THEN
  IF pg_database_size(current_database())>=419430400 THEN RETURN '{"state":"capacity_paused"}'; END IF;
  IF (SELECT count(*) FROM assistant.conversations WHERE user_id=u AND workspace_id=wid)>=50 THEN
   RAISE EXCEPTION 'Conversation limit' USING ERRCODE='22023'; END IF;
  INSERT INTO assistant.conversations(workspace_id,user_id) VALUES(wid,u) RETURNING * INTO conv;
  RETURN jsonb_build_object('id',conv.id,'title',conv.title);
 END IF;
 SELECT * INTO conv FROM assistant.conversations WHERE id=cid AND workspace_id=wid AND user_id=u FOR UPDATE;
 IF conv.id IS NULL THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command='rename' THEN
  UPDATE assistant.conversations SET title=btrim(body->>'title'),updated_at=now() WHERE id=cid;
  RETURN jsonb_build_object('state','renamed');
 ELSIF command='delete' THEN
  DELETE FROM assistant.conversations WHERE id=cid; RETURN jsonb_build_object('state','deleted');
 ELSIF command='attach' THEN
  IF jsonb_typeof(body->'source_ids') IS DISTINCT FROM 'array' OR jsonb_array_length(body->'source_ids')>20 OR EXISTS(
   SELECT 1 FROM jsonb_array_elements_text(body->'source_ids') x WHERE NOT EXISTS(
    SELECT 1 FROM knowledge.sources s WHERE s.id=x::uuid AND s.workspace_id=wid AND s.created_by=u
     AND s.visibility='private' AND knowledge.can_read_source(wid,s.id))) THEN
   RAISE EXCEPTION 'Private source attachment required' USING ERRCODE='42501'; END IF;
  UPDATE assistant.conversations SET attachment_ids=body->'source_ids',updated_at=now() WHERE id=cid;
  RETURN jsonb_build_object('state','attached');
 ELSIF command='history' THEN
  SELECT coalesce(jsonb_agg(row ORDER BY row.created_at,row.id),'[]') INTO rows FROM (
   SELECT t.id,t.question,t.state,t.stage,t.created_at,
    assistant.visible_result(wid,t.result) AS result,f.rating,f.reason
   FROM assistant.turns t LEFT JOIN assistant.feedback f ON f.turn_id=t.id WHERE t.conversation_id=cid
   AND ((body->>'before') IS NULL OR (t.created_at,t.id)<(SELECT older.created_at,older.id FROM assistant.turns older WHERE older.id=(body->>'before')::uuid AND older.conversation_id=cid))
   ORDER BY t.created_at DESC,t.id DESC LIMIT 12) row;
  RETURN jsonb_build_object('id',cid,'title',conv.title,'turns',rows,'attachments_changed',EXISTS(SELECT 1 FROM jsonb_array_elements_text(conv.attachment_ids) x WHERE NOT knowledge.can_read_source(wid,x::uuid)),'attachment_ids',
   (SELECT coalesce(jsonb_agg(x),'[]') FROM jsonb_array_elements(conv.attachment_ids) x
    WHERE knowledge.can_read_source(wid,(x#>>'{}')::uuid)));
 ELSIF command='begin' THEN
  SELECT * INTO turn FROM assistant.turns WHERE id=tid;
  IF turn.id IS NOT NULL THEN
   IF turn.conversation_id<>cid THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
   RETURN jsonb_build_object('state','existing','stage',turn.stage); END IF;
  IF EXISTS(SELECT 1 FROM assistant.turns WHERE conversation_id=cid AND state='running' AND updated_at>clock_timestamp()-interval '120 seconds') THEN
   RETURN jsonb_build_object('state','busy'); END IF;
  UPDATE assistant.turns SET state='interrupted',checkpoint='{}' WHERE conversation_id=cid AND state='running';
  IF (SELECT count(*) FROM assistant.turns WHERE conversation_id=cid)>=100 THEN RAISE EXCEPTION 'Turn limit' USING ERRCODE='22023'; END IF;
  IF pg_database_size(current_database())>=419430400 THEN RETURN '{"state":"capacity_paused"}'; END IF;
  opts:=coalesce(body->'options','{}');
  PERFORM public.engram_retrieve('lexical',jsonb_build_object('workspace_id',wid,'question','','filters',coalesce(opts->'filters','{}')));
  INSERT INTO assistant.turns(id,conversation_id,question,options) VALUES(tid,cid,body->>'question',opts);
  UPDATE assistant.conversations SET updated_at=now(),title=CASE WHEN title='New conversation' THEN left(body->>'question',80) ELSE title END WHERE id=cid;
  RETURN jsonb_build_object('state','started');
 END IF;
 SELECT * INTO turn FROM assistant.turns WHERE id=tid AND conversation_id=cid FOR UPDATE;
 IF turn.id IS NULL THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
 IF command='status' THEN
  RETURN jsonb_build_object('state',turn.state,'stage',turn.stage,'checkpoint',turn.checkpoint,'question',turn.question,'options',turn.options);
 ELSIF command='interrupt' THEN
  UPDATE assistant.turns SET state='interrupted',updated_at=clock_timestamp() WHERE id=tid AND state='running';
  RETURN jsonb_build_object('state','interrupted');
 ELSIF command='cancel' THEN
  UPDATE assistant.turns SET state='cancelled',checkpoint='{}',updated_at=clock_timestamp() WHERE id=tid AND state='running';
  RETURN jsonb_build_object('state','cancelled');
 ELSIF command='checkpoint' THEN
  IF turn.state<>'running' THEN RAISE EXCEPTION 'Run is not active' USING ERRCODE='42501'; END IF;
  IF body->>'stage' NOT IN ('ready','retrieving','retrieved','generating','validating') OR jsonb_typeof(body->'checkpoint') IS DISTINCT FROM 'object' THEN
   RAISE EXCEPTION 'Invalid checkpoint' USING ERRCODE='22023'; END IF;
  UPDATE assistant.turns SET stage=body->>'stage',checkpoint=body->'checkpoint',updated_at=clock_timestamp() WHERE id=tid;
  RETURN jsonb_build_object('state','running');
 ELSIF command='resume' THEN
  IF turn.state NOT IN ('running','interrupted') OR turn.stage NOT IN ('ready','retrieved') OR
   (turn.state='running' AND turn.updated_at>clock_timestamp()-interval '120 seconds') THEN
   RETURN jsonb_build_object('state','resume_blocked'); END IF;
  IF EXISTS(SELECT 1 FROM assistant.turns WHERE conversation_id=cid AND id<>tid AND state='running' AND updated_at>clock_timestamp()-interval '120 seconds') THEN
   RETURN jsonb_build_object('state','busy'); END IF;
  UPDATE assistant.turns SET state='running',updated_at=clock_timestamp() WHERE id=tid;
  RETURN jsonb_build_object('state','resumed','question',turn.question,'options',turn.options,'checkpoint',turn.checkpoint,'stage',turn.stage);
 ELSIF command='finish' THEN
  IF turn.state<>'running' THEN RAISE EXCEPTION 'Run is not active' USING ERRCODE='42501'; END IF;
  outcome:=assistant.visible_result(wid,body->'result');
  IF outcome IS NULL THEN RAISE EXCEPTION 'Missing result' USING ERRCODE='22023'; END IF;
  UPDATE assistant.turns SET state='complete',stage='complete',checkpoint='{}',result=outcome,updated_at=clock_timestamp() WHERE id=tid;
  RETURN outcome;
 ELSIF command='feedback' THEN
  IF turn.state<>'complete' THEN RAISE EXCEPTION 'Completed turn required' USING ERRCODE='22023'; END IF;
  INSERT INTO assistant.feedback(turn_id,rating,reason) VALUES(tid,(body->>'rating')::integer,coalesce(body->>'reason',''))
   ON CONFLICT(turn_id) DO UPDATE SET rating=excluded.rating,reason=excluded.reason,updated_at=now();
  RETURN jsonb_build_object('state','recorded');
 END IF;
 RAISE EXCEPTION 'Unknown chat command' USING ERRCODE='22023';
END $$;
REVOKE ALL ON FUNCTION public.engram_chat(text,jsonb) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.engram_chat(text,jsonb) TO authenticated;
