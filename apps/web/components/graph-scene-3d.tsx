"use client";
import { useEffect, useMemo, useRef } from "react";
import ForceGraph, { type ForceGraphMethods } from "react-force-graph-3d";
import {
  connected,
  endpoint,
  type GraphLink,
  type GraphNode,
  graphData,
  palette,
  type SceneProps,
} from "../lib/graph-model";
export default function GraphScene(props: SceneProps) {
  const ref = useRef<ForceGraphMethods<GraphNode, GraphLink> | undefined>(
    undefined,
  );
  const previous = useRef<ReturnType<typeof graphData> | null>(null);
  const fitted = useRef(false);
  const reset = useRef(props.viewReset);
  useEffect(() => {
    if (reset.current === props.viewReset) return;
    reset.current = props.viewReset;
    interacted.current = true;
    ref.current?.zoomToFit(props.reduced ? 0 : 300, 80);
  }, [props.viewReset, props.reduced]);
  const interacted = useRef(false);
  const focused = useRef<string | null>(null);
  const data = useMemo(() => {
    const next = graphData(props.facts, previous.current);
    previous.current = next;
    return next;
  }, [props.facts]);
  const neighbors = connected(props.selected, data.links);
  useEffect(() => {
    ref.current?.d3Force("cluster", (alpha: number) => {
      for (const node of data.nodes) {
        node.vx = (node.vx || 0) + (node.clusterX - node.x) * alpha * 0.015;
        node.vy = (node.vy || 0) + (node.clusterY - node.y) * alpha * 0.015;
        node.vz = (node.vz || 0) + (node.clusterZ - node.z) * alpha * 0.015;
      }
    });
  }, [data]);
  useEffect(() => {
    if (props.paused) ref.current?.pauseAnimation();
    else ref.current?.resumeAnimation();
  }, [props.paused]);
  useEffect(() => {
    if (focused.current === props.selected) return;
    focused.current = props.selected;
    if (props.selected) interacted.current = true;
    const node = data.nodes.find((n) => n.id === props.selected);
    if (node)
      ref.current?.cameraPosition(
        { x: node.x, y: node.y, z: node.z + 180 },
        node,
        props.reduced ? 0 : 500,
      );
  }, [props.selected, props.reduced, data]);
  useEffect(() => {
    const controls = ref.current?.controls() as
      | {
          addEventListener: (event: string, callback: () => void) => void;
          removeEventListener: (event: string, callback: () => void) => void;
        }
      | undefined;
    if (!controls) return;
    const start = () => {
      interacted.current = true;
    };
    controls.addEventListener("start", start);
    return () => controls.removeEventListener("start", start);
  }, []);
  useEffect(() => {
    const scene = ref.current?.scene();
    if (!scene || !props.onFrame) return;
    const before = scene.onBeforeRender;
    const measure = (...args: Parameters<typeof before>) => {
      before.apply(scene, args);
      props.onFrame?.();
    };
    scene.onBeforeRender = measure;
    return () => {
      if (scene.onBeforeRender === measure) scene.onBeforeRender = before;
    };
  }, [props.onFrame]);
  useEffect(() => {
    const element = ref.current?.renderer().domElement;
    if (!element) return;
    const lost = (event: Event) => {
      event.preventDefault();
      props.onUnavailable?.();
    };
    element.addEventListener("webglcontextlost", lost);
    return () => element.removeEventListener("webglcontextlost", lost);
  }, [props.onUnavailable]);
  return (
    <ForceGraph<GraphNode, GraphLink>
      ref={ref}
      graphData={data}
      width={props.width}
      height={props.height}
      backgroundColor={props.background || "#111214"}
      nodeLabel={() => ""}
      linkLabel={() => ""}
      nodeColor={(n) =>
        props.selected && !neighbors.has(n.id)
          ? "#383a46"
          : props.query &&
              n.name.toLowerCase().includes(props.query.toLowerCase())
            ? "#f1df9b"
            : palette[n.kind] || "#a5a2e9"
      }
      nodeVal={(n) => 2 + Math.min(n.degree, 8)}
      nodeResolution={props.performance ? 4 : 10}
      linkColor={(link) =>
        neighbors.has(endpoint(link.source)) &&
        neighbors.has(endpoint(link.target))
          ? "#a5a2e9"
          : "#414354"
      }
      linkOpacity={0.45}
      linkWidth={1}
      linkDirectionalArrowLength={3}
      linkDirectionalParticles={(link) =>
        !props.reduced &&
        !props.performance &&
        props.selected &&
        [endpoint(link.source), endpoint(link.target)].includes(props.selected)
          ? 2
          : 0
      }
      cooldownTicks={
        props.reduced || props.selected ? 0 : props.performance ? 80 : 240
      }
      onEngineStop={() => {
        if (fitted.current) return;
        fitted.current = true;
        if (!props.selected && !interacted.current)
          ref.current?.zoomToFit(props.reduced ? 0 : 400, 40);
      }}
      onNodeClick={(node) => props.onSelect(node.id)}
    />
  );
}
