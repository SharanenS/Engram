import { KnowledgeLibrary } from "../../../components/knowledge-library";
import { loadContext } from "../../../lib/context";
export default async function Knowledge() {
  const context = await loadContext();
  if (!context.active) return null;
  return (
    <div className="section-page knowledge-page">
      <p className="eyebrow">YOUR TEAM'S MEMORY</p>
      <h1>Knowledge</h1>
      <p className="muted">
        Documents, versions and the evidence they contain.
      </p>
      <KnowledgeLibrary
        key={context.active.id}
        workspaceId={context.active.id}
        userId={context.user.id}
      />
    </div>
  );
}
