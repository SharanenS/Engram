import { RiskAlerts } from "../../../components/risk-alerts";
import { loadContext } from "../../../lib/context";
export default async function Alerts() {
  const { active, user } = await loadContext();
  return active ? (
    <RiskAlerts
      key={active.id}
      workspaceId={active.id}
      owner={active.owner_id === user.id}
    />
  ) : null;
}
