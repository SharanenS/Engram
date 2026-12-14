export type Node = { id: number; name: string; group: number; x: number; y: number; z: number };
export type Link = { source: number | Node; target: number | Node };
export type Graph = { nodes: Node[]; links: Link[] };
export type Sample = {
  observedAt: string; frames: number; seconds: number; fps: number;
  paused: boolean; reducedMotion: boolean; heapBytes: number | null;
  geometries: number | null; textures: number | null;
};
export type SceneProps = {
  count: number; width: number; height: number; paused: boolean;
  reducedMotion: boolean; performanceMode: boolean; selected: number | null;
  onSelect: (id: number) => void; onSample: (sample: Sample) => void;
};
export const COLORS = ['#a5a2e9', '#459b84', '#d6a34c', '#7186c9', '#d65d5d'];
export function endpoint(value: number | Node) { return typeof value === 'number' ? value : value.id; }

export function fixture(count: number): Graph {
  const nodes = Array.from({ length: count }, (_, id) => {
    const group = id % 5;
    const angle = id * 2.3999632297;
    const clusterAngle = group * Math.PI * 2 / 5;
    return { id, name: `Synthetic ${['system', 'incident', 'decision', 'lesson', 'document'][group]} ${id}`,
      group, x: Math.cos(clusterAngle) * 150 + Math.cos(angle) * 55,
      y: Math.sin(clusterAngle) * 150 + Math.sin(angle) * 55,
      z: Math.sin(id * 1.7) * 80 };
  });
  const links: Link[] = [];
  // Unique directed edges: two intra-cluster offsets plus a cross-cluster edge
  // from half the nodes. Fixed workload: 100/250 or 200/500 nodes/edges.
  for (let id = 0; id < count; id++) {
    links.push({ source: id, target: (id + 5) % count });
    links.push({ source: id, target: (id + 10) % count });
    if (id % 2 === 0) links.push({ source: id, target: (id + 1) % count });
  }
  return { nodes, links };
}
