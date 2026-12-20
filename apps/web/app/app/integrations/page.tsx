import { GitHubIntegrations } from "../../../components/github-integrations";
import { loadContext } from "../../../lib/context";
export default async function Integrations() {
  const context = await loadContext();
  if (!context.active) return null;
  return (
    <GitHubIntegrations
      key={context.active.id}
      workspaceId={context.active.id}
      owner={context.active.owner_id === context.user.id}
    />
  );
}
