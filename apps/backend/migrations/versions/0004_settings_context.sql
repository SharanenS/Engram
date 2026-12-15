CREATE FUNCTION public.engram_settings_context(body jsonb DEFAULT '{}') RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $$
DECLARE snapshot jsonb; chosen jsonb; selected uuid := nullif(body->>'workspace_id','')::uuid;
BEGIN
  snapshot := public.engram_workspace('snapshot');
  SELECT item INTO chosen FROM jsonb_array_elements(snapshot->'workspaces') WITH ORDINALITY AS rows(item,position)
    ORDER BY (item->>'id'=selected::text) DESC NULLS LAST,position LIMIT 1;
  IF chosen IS NULL THEN RETURN snapshot; END IF;
  RETURN snapshot || jsonb_build_object('settings',jsonb_build_object(
    'members',public.engram_workspace('members',jsonb_build_object('workspace_id',chosen->>'id')),
    'invitations',CASE WHEN chosen->>'owner_id'=iam.active_user()::text
      THEN public.engram_workspace('invitations',jsonb_build_object('workspace_id',chosen->>'id'))
      ELSE '[]'::jsonb END));
END $$;
REVOKE ALL ON FUNCTION public.engram_settings_context(jsonb) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.engram_settings_context(jsonb) TO authenticated;
