"use client";
import { useEffect, useMemo, useRef } from "react";
import ForceGraph, { type ForceGraphMethods } from "react-force-graph-2d";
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
    if (node) {
      ref.current?.centerAt(node.x, node.y, props.reduced ? 0 : 500);
      ref.current?.zoom(1.8, props.reduced ? 0 : 500);
    }
  }, [props.selected, props.reduced, data]);
  return (
    <ForceGraph<GraphNode, GraphLink>
      ref={ref}
      graphData={data}
      width={props.width}
      height={props.height}
      backgroundColor="rgba(0,0,0,0)"
      nodeLabel={() => ""}
      linkLabel={() => ""}
      nodeVal={(n) => 2 + Math.min(n.degree, 8)}
      nodeColor={(n) =>
        props.query && n.name.toLowerCase().includes(props.query.toLowerCase())
          ? "#f1df9b"
          : props.selected && !neighbors.has(n.id)
            ? "#383a46"
            : palette[n.kind] || "#a5a2e9"
      }
      nodeCanvasObjectMode={() => "after"}
      nodeCanvasObject={(node, ctx, scale) => {
        const matched =
          props.query &&
          node.name.toLowerCase().includes(props.query.toLowerCase());
        if (
          node.id !== props.selected &&
          !matched &&
          (props.performance || scale < 1.4)
        )
          return;
        ctx.font = `${12 / scale}px Inter`;
        ctx.fillStyle = props.textColor || "#c8c8d4";
        ctx.fillText(node.name, (node.x || 0) + 8, node.y || 0);
      }}
      linkColor={(link) =>
        neighbors.has(endpoint(link.source)) &&
        neighbors.has(endpoint(link.target))
          ? "#a5a2e9"
          : "#414354"
      }
      linkDirectionalParticles={(link) =>
        !props.reduced &&
        !props.performance &&
        props.selected &&
        [endpoint(link.source), endpoint(link.target)].includes(props.selected)
          ? 2
          : 0
      }
      linkDirectionalArrowLength={4}
      linkWidth={1}
      cooldownTicks={
        props.reduced || props.selected ? 0 : props.performance ? 80 : 240
      }
      onEngineStop={() => {
        if (fitted.current) return;
        fitted.current = true;
        if (!props.selected && !interacted.current)
          ref.current?.zoomToFit(props.reduced ? 0 : 400, 40);
      }}
      onZoom={() => {
        interacted.current = true;
      }}
      onNodeDrag={() => {
        interacted.current = true;
      }}
      onNodeClick={(node) => props.onSelect(node.id)}
      onRenderFramePost={() => props.onFrame?.()}
    />
  );
}
