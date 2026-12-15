import { RagAssistant } from "../../components/rag-assistant";
import { loadContext } from "../../lib/context";
export default async function Assistant() {
  const { active } = await loadContext();
  if (!active) return null;
  return (
    <RagAssistant
      key={active.id}
      workspaceId={active.id}
      workspaceName={active.name}
    />
  );
}
