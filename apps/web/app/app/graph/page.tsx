import { CanonicalGraph } from "../../../components/canonical-graph";
import { loadContext } from "../../../lib/context";
export default async function Graph() {
  const { active } = await loadContext();
  return active ? (
    <CanonicalGraph key={active.id} workspaceId={active.id} />
  ) : null;
}
