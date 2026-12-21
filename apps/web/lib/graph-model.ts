export type GraphFact = {
  id: string;
  subject: string;
  object: string | null;
  subject_name: string;
  subject_kind: string;
  object_name: string | null;
  object_kind: string | null;
  predicate: string | null;
  quote: string;
  review: string;
  origin: string;
  source_id: string;
  version_id: string;
  ordinal: number;
  sha256: string;
  name: string;
  projected: boolean;
};
export type GraphNode = {
  id: string;
  name: string;
  kind: string;
  degree: number;
  x: number;
  y: number;
  z: number;
  clusterX: number;
  clusterY: number;
  clusterZ: number;
  vx?: number;
  vy?: number;
  vz?: number;
};
export type GraphLink = {
  id: string;
  source: string | GraphNode;
  target: string | GraphNode;
  predicate: string;
  review: string;
};
export const palette: Record<string, string> = {
  SYSTEM: "#a5a2e9",
  TECHNOLOGY: "#78b4cb",
  COMPONENT: "#71b59a",
  INCIDENT: "#df976e",
  DECISION: "#c6a5d9",
  PREVENTIVE_ACTION: "#b6c57d",
  LESSON: "#d3bb77",
};
export function graphData(
  facts: GraphFact[],
  previous?: { nodes: GraphNode[] } | null,
) {
  const nodes = new Map<string, GraphNode>();
  const links: GraphLink[] = [];
  for (const fact of facts) {
    for (const [id, name, kind] of [
      [fact.subject, fact.subject_name, fact.subject_kind],
      [fact.object, fact.object_name, fact.object_kind],
    ]) {
      if (!id || !name || !kind || nodes.has(id)) continue;
      const group =
        [...kind].reduce((total, c) => total + c.charCodeAt(0), 0) % 12;
      const offset = [...id].reduce(
        (total, c) => (total * 31 + c.charCodeAt(0)) >>> 0,
        0,
      );
      const radius = 20 + (offset % 160) / 2;
      nodes.set(id, {
        id,
        name,
        kind,
        degree: 0,
        x: Math.cos(group) * 150 + Math.cos(offset) * radius,
        y: Math.sin(group) * 150 + Math.sin(offset) * radius,
        z: ((group % 3) - 1) * 80,
        clusterX: Math.cos(group) * 150,
        clusterY: Math.sin(group) * 150,
        clusterZ: ((group % 3) - 1) * 80,
      });
    }
    if (
      fact.object &&
      fact.predicate &&
      nodes.has(fact.subject) &&
      nodes.has(fact.object)
    ) {
      links.push({
        id: fact.id,
        source: fact.subject,
        target: fact.object,
        predicate: fact.predicate,
        review: fact.review,
      });
      for (const id of [fact.subject, fact.object]) {
        const node = nodes.get(id);
        if (node) node.degree++;
      }
    }
  }
  const old = new Map(previous?.nodes.map((node) => [node.id, node]));
  return {
    nodes: [...nodes.values()].map((node) => {
      const existing = old.get(node.id);
      return existing
        ? Object.assign(existing, {
            name: node.name,
            kind: node.kind,
            degree: node.degree,
          })
        : node;
    }),
    links,
  };
}
export function endpoint(value: string | GraphNode) {
  return typeof value === "string" ? value : value.id;
}
export function connected(selected: string | null, links: GraphLink[]) {
  const ids = new Set<string>();
  if (selected) ids.add(selected);
  for (const link of links)
    if (
      [endpoint(link.source), endpoint(link.target)].includes(selected || "")
    ) {
      ids.add(endpoint(link.source));
      ids.add(endpoint(link.target));
    }
  return ids;
}
export type SceneProps = {
  viewReset?: number;
  facts: GraphFact[];
  selected: string | null;
  query: string;
  paused: boolean;
  reduced: boolean;
  performance: boolean;
  width: number;
  height: number;
  onSelect: (id: string) => void;
  onFrame?: (frames?: number) => void;
  onUnavailable?: () => void;
  background?: string;
  textColor?: string;
};

export function sameGraphFacts(left: GraphFact[], right: GraphFact[]) {
  if (left.length !== right.length) return false;
  const byId = new Map(left.map((fact) => [fact.id, fact]));
  return right.every(
    (fact) => JSON.stringify(byId.get(fact.id)) === JSON.stringify(fact),
  );
}
