-- Isolated synthetic role contract. The caller rolls the whole fixture back.
RESET ROLE;
DO $$
DECLARE a uuid:=gen_random_uuid();b uuid:=gen_random_uuid();w uuid:=gen_random_uuid();
 s uuid:=gen_random_uuid();v uuid:=gen_random_uuid();c uuid;t uuid:=gen_random_uuid();other uuid:=gen_random_uuid();
 claims jsonb;answer jsonb;rows jsonb;
BEGIN
 INSERT INTO auth.users(id,email,email_confirmed_at) VALUES(a,a||'@example.com',now()),(b,b||'@example.com',now());
 INSERT INTO workspace.workspaces(id,name,owner_id) VALUES(w,'Phase08 private fixture',a);
 INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(w,a),(w,b);
 INSERT INTO knowledge.sources(id,workspace_id,created_by,name,latest_version) VALUES(s,w,a,'private-chat.txt',1);
 INSERT INTO knowledge.versions(id,workspace_id,source_id,number,uploaded_by,original_name,kind,sha256,byte_size,object_path,status)
 VALUES(v,w,s,1,a,'private-chat.txt','txt',repeat('a',64),50,'phase08/'||v,'ready');
 INSERT INTO knowledge.chunks(workspace_id,source_id,version_id,ordinal,text,location,sha256,estimated_tokens)
 VALUES(w,s,v,0,'Synthetic RetryPolicy prevents duplicate charges.','{}',repeat('b',64),10);
 claims:=jsonb_build_object('sub',a,'session_id',gen_random_uuid(),'role','authenticated','iat',extract(epoch FROM now())::integer);
 PERFORM set_config('request.jwt.claims',claims::text,true);
 EXECUTE 'SET LOCAL ROLE authenticated';
 c:=(public.engram_chat('create',jsonb_build_object('workspace_id',w))->>'id')::uuid;
 PERFORM public.engram_chat('attach',jsonb_build_object('workspace_id',w,'conversation_id',c,'source_ids',jsonb_build_array(s)));
 rows:=public.engram_chat('begin',jsonb_build_object('workspace_id',w,'conversation_id',c,'turn_id',t,'question','How does RetryPolicy help?'));
 IF rows->>'state'<>'started' THEN RAISE EXCEPTION 'Turn admission failed'; END IF;
 rows:=public.engram_chat('begin',jsonb_build_object('workspace_id',w,'conversation_id',c,'turn_id',t,'question','Duplicate'));
 IF rows->>'state'<>'existing' THEN RAISE EXCEPTION 'Duplicate replay admitted'; END IF;
 rows:=public.engram_chat('begin',jsonb_build_object('workspace_id',w,'conversation_id',c,'turn_id',other,'question','Concurrent'));
 IF rows->>'state'<>'busy' THEN RAISE EXCEPTION 'Concurrent run admitted'; END IF;
 answer:=jsonb_build_object('state','answered','claims',jsonb_build_array(jsonb_build_object('evidence_id',1,'quote','RetryPolicy prevents duplicate charges.')),
  'evidence',jsonb_build_array(jsonb_build_object('version_id',v,'ordinal',0,'sha256',repeat('b',64))));
 PERFORM public.engram_chat('finish',jsonb_build_object('workspace_id',w,'conversation_id',c,'turn_id',t,'result',answer));
 PERFORM public.engram_chat('feedback',jsonb_build_object('workspace_id',w,'conversation_id',c,'turn_id',t,'rating',1));
 rows:=public.engram_chat('history',jsonb_build_object('workspace_id',w,'conversation_id',c));
 IF rows#>>'{turns,0,result,state}'<>'answered' OR rows#>>'{turns,0,rating}'<>'1' THEN RAISE EXCEPTION 'Private history or feedback missing'; END IF;
 IF rows#>>'{turns,0,result,evidence,0,text}'<>'Synthetic RetryPolicy prevents duplicate charges.' THEN RAISE EXCEPTION 'Canonical source rehydration failed'; END IF;
 claims:=jsonb_set(claims,'{sub}',to_jsonb(b));PERFORM set_config('request.jwt.claims',claims::text,true);
 rows:=public.engram_chat('list',jsonb_build_object('workspace_id',w));
 IF jsonb_array_length(rows)<>0 THEN RAISE EXCEPTION 'Private history visible to member'; END IF;
 BEGIN
  PERFORM public.engram_chat('history',jsonb_build_object('workspace_id',w,'conversation_id',c));
  RAISE EXCEPTION 'Member read private conversation';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  EXECUTE 'SELECT * FROM assistant.turns';RAISE EXCEPTION 'Raw history granted';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 claims:=jsonb_set(claims,'{sub}',to_jsonb(a));PERFORM set_config('request.jwt.claims',claims::text,true);
 PERFORM public.engram_chat('begin',jsonb_build_object('workspace_id',w,'conversation_id',c,'turn_id',other,'question','Another question'));
 PERFORM public.engram_chat('checkpoint',jsonb_build_object('workspace_id',w,'conversation_id',c,'turn_id',other,'stage','generating','checkpoint','{}'::jsonb));
 PERFORM public.engram_chat('interrupt',jsonb_build_object('workspace_id',w,'conversation_id',c,'turn_id',other));
 rows:=public.engram_chat('resume',jsonb_build_object('workspace_id',w,'conversation_id',c,'turn_id',other));
 IF rows->>'state'<>'resume_blocked' THEN RAISE EXCEPTION 'Uncertain model call replayed'; END IF;
 EXECUTE 'RESET ROLE';
 UPDATE knowledge.sources SET deleted_at=now() WHERE id=s;
 EXECUTE 'SET LOCAL ROLE authenticated';
 rows:=public.engram_chat('history',jsonb_build_object('workspace_id',w,'conversation_id',c));
 IF rows#>>'{turns,0,result,state}'<>'evidence_changed' OR rows#>>'{turns,0,result,evidence}'<>'[]' THEN RAISE EXCEPTION 'Deleted source leaked through history'; END IF;
 IF rows->>'attachments_changed'<>'true' THEN RAISE EXCEPTION 'Revoked attachment silently broadened scope'; END IF;
 PERFORM public.engram_chat('delete',jsonb_build_object('workspace_id',w,'conversation_id',c));
 EXECUTE 'RESET ROLE';
 IF EXISTS(SELECT 1 FROM assistant.turns WHERE conversation_id=c) OR EXISTS(SELECT 1 FROM assistant.feedback WHERE turn_id=t) THEN RAISE EXCEPTION 'Delete retained private checkpoints/feedback'; END IF;
END $$;
RESET ROLE;
