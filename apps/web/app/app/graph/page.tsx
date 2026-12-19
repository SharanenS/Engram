import { GraphExplorer } from "../../../components/graph-explorer";
import { loadContext } from "../../../lib/context";
export default async function Graph() {
  const { active } = await loadContext();
  return active ? (
    <GraphExplorer key={active.id} workspaceId={active.id} />
  ) : null;
}
