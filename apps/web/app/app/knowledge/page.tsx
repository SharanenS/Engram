import { KnowledgeLibrary } from "../../../components/knowledge-library";
import { loadContext } from "../../../lib/context";
export default async function Knowledge({
  searchParams,
}: {
  searchParams: Promise<{ source?: string; version?: string }>;
}) {
  const params = await searchParams;
  const identifier =
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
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
        initialSourceId={
          params.source && identifier.test(params.source)
            ? params.source
            : undefined
        }
        initialVersionId={
          params.version && identifier.test(params.version)
            ? params.version
            : undefined
        }
      />
    </div>
  );
}
