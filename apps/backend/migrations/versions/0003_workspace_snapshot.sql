-- Preserve the function signature, grants and authorization checks.
CREATE OR REPLACE FUNCTION public.engram_workspace(command text, body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE u uuid := iam.active_user(); w uuid; owner uuid; invitation workspace.invitations;
  result jsonb; email_address text;
BEGIN
  IF u IS NULL THEN RAISE EXCEPTION 'Authentication required' USING ERRCODE='42501'; END IF;
  IF command='snapshot' THEN
    RETURN jsonb_build_object(
      'profile', coalesce((SELECT to_jsonb(p)-'revoked_before' FROM iam.profiles p WHERE user_id=u),
        jsonb_build_object('display_name','','theme','dark')),
      'workspaces',coalesce((SELECT jsonb_agg(to_jsonb(workspace_row) ORDER BY workspace_row.created_at)
        FROM workspace.workspaces workspace_row JOIN workspace.memberships m ON m.workspace_id=workspace_row.id
        WHERE m.user_id=u),'[]'::jsonb));
  ELSIF command='profile' THEN
    IF length(coalesce(body->>'display_name','')) > 80 OR body->>'theme' NOT IN ('dark','light','system')
      OR body->>'theme' IS NULL THEN RAISE EXCEPTION 'Invalid profile' USING ERRCODE='22023'; END IF;
    INSERT INTO iam.profiles(user_id,display_name,theme) VALUES(u,btrim(body->>'display_name'),body->>'theme')
      ON CONFLICT(user_id) DO UPDATE SET display_name=excluded.display_name,theme=excluded.theme,updated_at=now();
    RETURN '{}'::jsonb;
  ELSIF command='revoke_session' THEN
    INSERT INTO iam.revoked_sessions(session_id,user_id) VALUES((auth.jwt()->>'session_id')::uuid,u)
      ON CONFLICT DO NOTHING;
    RETURN '{}'::jsonb;
  ELSIF command='revoke_all' THEN
    INSERT INTO iam.profiles(user_id,revoked_before) VALUES(u,clock_timestamp())
      ON CONFLICT(user_id) DO UPDATE SET revoked_before=excluded.revoked_before;
    RETURN '{}'::jsonb;
  ELSIF command='create' THEN
    IF length(btrim(coalesce(body->>'name',''))) NOT BETWEEN 2 AND 80 THEN
      RAISE EXCEPTION 'Invalid workspace name' USING ERRCODE='22023'; END IF;
    INSERT INTO workspace.workspaces(name,owner_id) VALUES(btrim(body->>'name'),u) RETURNING id INTO w;
    INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(w,u);
    RETURN jsonb_build_object('id',w);
  ELSIF command='accept' THEN
    SELECT * INTO invitation FROM workspace.invitations WHERE token_hash=body->>'token_hash' FOR UPDATE;
    SELECT lower(email) INTO email_address FROM auth.users WHERE id=u;
    IF invitation.id IS NULL OR invitation.expires_at <= now() OR invitation.revoked_at IS NOT NULL
      OR invitation.consumed_at IS NOT NULL OR invitation.email IS DISTINCT FROM email_address THEN
      RAISE EXCEPTION 'Invitation unavailable' USING ERRCODE='42501'; END IF;
    INSERT INTO workspace.memberships(workspace_id,user_id) VALUES(invitation.workspace_id,u)
      ON CONFLICT DO NOTHING;
    UPDATE workspace.invitations SET consumed_at=now() WHERE id=invitation.id;
    RETURN jsonb_build_object('id',invitation.workspace_id);
  END IF;
  w := (body->>'workspace_id')::uuid;
  IF NOT workspace.is_member(w) THEN RAISE EXCEPTION 'Access denied' USING ERRCODE='42501'; END IF;
  -- Serialize membership/owner changes with invitation issuance.
  SELECT owner_id INTO owner FROM workspace.workspaces WHERE id=w FOR UPDATE;
  IF command='members' THEN
    SELECT coalesce(jsonb_agg(jsonb_build_object('user_id',m.user_id,
      'display_name',coalesce(p.display_name,''),'owner',m.user_id=owner)),'[]'::jsonb)
      INTO result FROM workspace.memberships m LEFT JOIN iam.profiles p ON p.user_id=m.user_id
      WHERE m.workspace_id=w;
    RETURN result;
  ELSIF command='leave' AND owner<>u THEN
    DELETE FROM workspace.memberships WHERE workspace_id=w AND user_id=u;
    RETURN '{}'::jsonb;
  END IF;
  IF owner<>u THEN RAISE EXCEPTION 'Owner access required' USING ERRCODE='42501'; END IF;
  IF command='rename' THEN
    IF length(btrim(coalesce(body->>'name',''))) NOT BETWEEN 2 AND 80 THEN
      RAISE EXCEPTION 'Invalid workspace name' USING ERRCODE='22023'; END IF;
    UPDATE workspace.workspaces SET name=btrim(body->>'name') WHERE id=w;
  ELSIF command='invite' THEN
    email_address := lower(btrim(body->>'email'));
    IF email_address IS NULL OR length(email_address)>254 OR email_address !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$' THEN
      RAISE EXCEPTION 'Invalid invitation' USING ERRCODE='22023'; END IF;
    INSERT INTO workspace.invitations(workspace_id,email,token_hash,created_by)
      VALUES(w,email_address,body->>'token_hash',u) RETURNING id INTO w;
    RETURN jsonb_build_object('id',w);
  ELSIF command='invitations' THEN
    SELECT coalesce(jsonb_agg(to_jsonb(i)-'token_hash'),'[]'::jsonb) INTO result
      FROM workspace.invitations i WHERE i.workspace_id=w;
    RETURN result;
  ELSIF command='revoke_invitation' THEN
    UPDATE workspace.invitations SET revoked_at=now()
      WHERE id=(body->>'invitation_id')::uuid AND workspace_id=w;
  ELSIF command='remove_member' AND (body->>'user_id')::uuid<>owner THEN
    DELETE FROM workspace.memberships WHERE workspace_id=w AND user_id=(body->>'user_id')::uuid;
  ELSE RAISE EXCEPTION 'Unsupported action' USING ERRCODE='22023';
  END IF;
  RETURN '{}'::jsonb;
END $$;
