-- Append inside the canonical offline migration transaction, then ROLLBACK.
-- Disposable synthetic users only; claims are simulated by this trusted harness.
DO $contract$
DECLARE a uuid:=gen_random_uuid(); b uuid:=gen_random_uuid(); c uuid:=gen_random_uuid();
  sa uuid:=gen_random_uuid(); sb uuid:=gen_random_uuid(); sc uuid:=gen_random_uuid();
  wa uuid; wb uuid; inv uuid; payload jsonb;
BEGIN
  INSERT INTO auth.users(id,email,email_confirmed_at) VALUES
    (a,a::text||'@example.com',now()),(b,b::text||'@example.com',now()),(c,c::text||'@example.com',now());
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,
    'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
  SET LOCAL ROLE authenticated;
  payload:=public.engram_workspace('snapshot');
  IF jsonb_array_length(payload->'workspaces')<>0 OR payload->'profile'->>'theme'<>'dark'
    THEN RAISE EXCEPTION 'Empty workspace snapshot failed'; END IF;
  wa:=(public.engram_workspace('create','{"name":"Synthetic A"}')->>'id')::uuid;
  payload:=public.engram_workspace('snapshot');
  IF payload->'workspaces'->0->>'id'<>wa::text
    OR payload->'workspaces'->0->>'name'<>'Synthetic A'
    THEN RAISE EXCEPTION 'Populated workspace snapshot failed'; END IF;
  PERFORM public.engram_workspace('profile','{"display_name":"Synthetic A","theme":"light"}');
  IF public.engram_workspace('snapshot')->'profile'->>'theme'<>'light'
    THEN RAISE EXCEPTION 'Profile snapshot failed'; END IF;
  RESET ROLE;
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',b,'session_id',sb,
    'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
  SET LOCAL ROLE authenticated;
  wb:=(public.engram_workspace('create','{"name":"Synthetic B"}')->>'id')::uuid;
  IF (SELECT count(*) FROM workspace.workspaces)<>1 THEN RAISE EXCEPTION 'Cross-tenant RLS read'; END IF;
  BEGIN
    PERFORM public.engram_workspace('rename',jsonb_build_object('workspace_id',wa,'name','Attack'));
    RAISE EXCEPTION 'Cross-tenant mutation allowed';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(wa,b);
    RAISE EXCEPTION 'Direct membership write allowed';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RESET ROLE;
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,
    'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
  SET LOCAL ROLE authenticated;
  payload:=public.engram_workspace('invite',jsonb_build_object('workspace_id',wa,
    'email',b::text||'@example.com','token_hash',repeat('a',64)));
  RESET ROLE;
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',c,'session_id',sc,
    'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
  SET LOCAL ROLE authenticated;
  BEGIN
    PERFORM public.engram_workspace('accept',jsonb_build_object('token_hash',repeat('a',64)));
    RAISE EXCEPTION 'Wrong invitation recipient allowed';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RESET ROLE;
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',b,'session_id',sb,
    'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
  SET LOCAL ROLE authenticated;
  PERFORM public.engram_workspace('accept',jsonb_build_object('token_hash',repeat('a',64)));
  BEGIN
    PERFORM public.engram_workspace('accept',jsonb_build_object('token_hash',repeat('a',64)));
    RAISE EXCEPTION 'Invitation replay allowed';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    PERFORM public.engram_workspace('invite',jsonb_build_object('workspace_id',wa,
      'email',c::text||'@example.com','token_hash',repeat('b',64)));
    RAISE EXCEPTION 'Nonowner invitation allowed';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RESET ROLE;
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,
    'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
  SET LOCAL ROLE authenticated;
  IF public.engram_workspace('invitations',jsonb_build_object('workspace_id',wa))->0 ? 'token_hash'
    THEN RAISE EXCEPTION 'Invitation hash exposed'; END IF;
  BEGIN
    PERFORM public.engram_workspace('remove_member',jsonb_build_object('workspace_id',wa,'user_id',a));
    RAISE EXCEPTION 'Owner removal allowed';
  EXCEPTION WHEN invalid_parameter_value THEN NULL; END;
  PERFORM public.engram_workspace('remove_member',jsonb_build_object('workspace_id',wa,'user_id',b));
  inv:=(public.engram_workspace('invite',jsonb_build_object('workspace_id',wa,
    'email',b::text||'@example.com','token_hash',repeat('c',64)))->>'id')::uuid;
  PERFORM public.engram_workspace('revoke_invitation',jsonb_build_object('workspace_id',wa,'invitation_id',inv));
  RESET ROLE;
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',b,'session_id',sb,
    'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
  SET LOCAL ROLE authenticated;
  BEGIN
    PERFORM public.engram_workspace('members',jsonb_build_object('workspace_id',wa));
    RAISE EXCEPTION 'Revoked member retained access';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN
    PERFORM public.engram_workspace('accept',jsonb_build_object('token_hash',repeat('c',64)));
    RAISE EXCEPTION 'Revoked invitation accepted';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  PERFORM public.engram_workspace('revoke_session');
  BEGIN
    PERFORM public.engram_workspace('snapshot'); RAISE EXCEPTION 'Revoked session retained access';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RESET ROLE;
  PERFORM set_config('request.jwt.claims',jsonb_build_object('sub',a,'session_id',sa,
    'role','authenticated','iat',floor(extract(epoch from now()))::bigint)::text,true);
  SET LOCAL ROLE authenticated;
  PERFORM public.engram_workspace('revoke_all');
  BEGIN
    PERFORM public.engram_workspace('snapshot'); RAISE EXCEPTION 'Global revocation failed';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RESET ROLE;
  SET LOCAL ROLE anon;
  BEGIN
    PERFORM public.engram_workspace('snapshot'); RAISE EXCEPTION 'Anonymous RPC allowed';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  RESET ROLE;
END $contract$;
