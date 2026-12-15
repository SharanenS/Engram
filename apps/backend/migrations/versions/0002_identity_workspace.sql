-- One authoritative Alembic migration. No direct writes to managed auth/storage.
CREATE SCHEMA iam;
CREATE SCHEMA workspace;
REVOKE ALL ON SCHEMA iam, workspace FROM PUBLIC, anon;
GRANT USAGE ON SCHEMA iam, workspace TO authenticated;

CREATE TABLE iam.profiles (
  user_id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  display_name text NOT NULL DEFAULT '' CHECK (length(display_name) <= 80),
  theme text NOT NULL DEFAULT 'dark' CHECK (theme IN ('dark','light','system')),
  revoked_before timestamptz NOT NULL DEFAULT 'epoch',
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE iam.revoked_sessions (
  session_id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  revoked_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE workspace.workspaces (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL CHECK (length(btrim(name)) BETWEEN 2 AND 80),
  owner_id uuid NOT NULL REFERENCES auth.users(id),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE workspace.memberships (
  workspace_id uuid NOT NULL REFERENCES workspace.workspaces(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (workspace_id, user_id)
);
CREATE INDEX memberships_user ON workspace.memberships(user_id, workspace_id);
CREATE TABLE workspace.invitations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  workspace_id uuid NOT NULL REFERENCES workspace.workspaces(id) ON DELETE CASCADE,
  email text NOT NULL CHECK (length(email) <= 254),
  token_hash text NOT NULL UNIQUE CHECK (token_hash ~ '^[a-f0-9]{64}$'),
  created_by uuid NOT NULL REFERENCES auth.users(id),
  expires_at timestamptz NOT NULL DEFAULT now() + interval '48 hours',
  consumed_at timestamptz,
  revoked_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX invitations_workspace ON workspace.invitations(workspace_id);

-- Verified PostgREST claims, live user and application revocation. Never trust
-- user_metadata for identity, membership, ownership or authorization.
CREATE FUNCTION iam.active_user() RETURNS uuid LANGUAGE plpgsql STABLE
SECURITY DEFINER SET search_path = '' AS $$
DECLARE u uuid := auth.uid(); s uuid;
BEGIN
  IF u IS NULL OR auth.jwt()->>'role' IS DISTINCT FROM 'authenticated' THEN RETURN NULL; END IF;
  s := (auth.jwt()->>'session_id')::uuid;
  IF s IS NULL OR NOT EXISTS (SELECT 1 FROM auth.users WHERE id=u AND email_confirmed_at IS NOT NULL)
    OR EXISTS (SELECT 1 FROM iam.revoked_sessions WHERE session_id=s AND user_id=u)
    OR EXISTS (SELECT 1 FROM iam.profiles WHERE user_id=u
      AND to_timestamp((auth.jwt()->>'iat')::double precision) <= revoked_before)
  THEN RETURN NULL; END IF;
  RETURN u;
EXCEPTION WHEN invalid_text_representation THEN RETURN NULL;
END $$;
CREATE FUNCTION workspace.is_member(w uuid) RETURNS boolean LANGUAGE sql STABLE
SECURITY DEFINER SET search_path = '' AS $$
  SELECT EXISTS (SELECT 1 FROM workspace.memberships
    WHERE workspace_id=w AND user_id=iam.active_user());
$$;

ALTER TABLE iam.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.revoked_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace.workspaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace.memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace.invitations ENABLE ROW LEVEL SECURITY;
CREATE POLICY profiles_self ON iam.profiles FOR SELECT TO authenticated
  USING (user_id=iam.active_user());
CREATE POLICY workspaces_member ON workspace.workspaces FOR SELECT TO authenticated
  USING (workspace.is_member(id));
CREATE POLICY memberships_member ON workspace.memberships FOR SELECT TO authenticated
  USING (workspace.is_member(workspace_id));
CREATE POLICY invitations_owner ON workspace.invitations FOR SELECT TO authenticated
  USING (EXISTS (SELECT 1 FROM workspace.workspaces w
    WHERE w.id=workspace_id AND w.owner_id=iam.active_user()));
-- Explicit grants: mutations go only through the audited command function.
REVOKE ALL ON ALL TABLES IN SCHEMA iam, workspace FROM PUBLIC, anon, authenticated;
GRANT SELECT ON iam.profiles, workspace.workspaces, workspace.memberships TO authenticated;
-- Invitation hashes are not readable through table grants.

CREATE FUNCTION public.engram_workspace(command text, body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE u uuid := iam.active_user(); w uuid; owner uuid; invitation workspace.invitations;
  result jsonb; email_address text;
BEGIN
  IF u IS NULL THEN RAISE EXCEPTION 'Authentication required' USING ERRCODE='42501'; END IF;
  IF command='snapshot' THEN
    RETURN jsonb_build_object(
      'profile', coalesce((SELECT to_jsonb(p)-'revoked_before' FROM iam.profiles p WHERE user_id=u),
        jsonb_build_object('display_name','','theme','dark')),
      'workspaces',coalesce((SELECT jsonb_agg(to_jsonb(w) ORDER BY w.created_at)
        FROM workspace.workspaces w JOIN workspace.memberships m ON m.workspace_id=w.id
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
REVOKE ALL ON FUNCTION iam.active_user(), workspace.is_member(uuid),
  public.engram_workspace(text,jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION iam.active_user(), workspace.is_member(uuid),
  public.engram_workspace(text,jsonb) TO authenticated;
