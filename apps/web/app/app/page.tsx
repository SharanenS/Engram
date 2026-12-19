import { ConversationAssistant } from "../../components/conversation-assistant";
import { loadContext } from "../../lib/context";
export default async function Assistant() {
  const { active } = await loadContext();
  if (!active) return null;
  return (
    <ConversationAssistant
      key={active.id}
      workspaceId={active.id}
      workspaceName={active.name}
    />
  );
}
