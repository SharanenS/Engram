'use client';
import { useCallback, useEffect, useMemo, useRef } from 'react';
import ForceGraph2D, { type ForceGraphMethods } from 'react-force-graph-2d';
import { COLORS, endpoint, fixture, type Link, type Node, type SceneProps } from './model';
import { useSampling } from './sampling';

export default function Scene(props: SceneProps) {
  const graph = useRef<ForceGraphMethods<Node, Link> | undefined>(undefined);
  const frames = useRef(0);
  const data = useMemo(() => fixture(props.count), [props.count]);
  const read = useCallback(() => graph.current ? { frames: frames.current } : null, []);
  useSampling(read, props.paused, props.reducedMotion, props.onSample);
  useEffect(() => {
    if (props.paused) graph.current?.pauseAnimation();
    else graph.current?.resumeAnimation();
  }, [props.paused]);
  const related = (node: Node) => props.selected === null || node.id === props.selected || data.links.some(
    link => (endpoint(link.source) === props.selected && endpoint(link.target) === node.id) ||
      (endpoint(link.target) === props.selected && endpoint(link.source) === node.id));
  return <ForceGraph2D<Node, Link> ref={graph} graphData={data}
    width={props.width} height={props.height} backgroundColor="#111214"
    nodeLabel="name" nodeColor={node => related(node) ? COLORS[node.group] : '#303238'}
    nodeVal={node => node.id === props.selected ? 5 : 2}
    linkColor={() => '#555767'} linkWidth={0.6}
    linkDirectionalParticles={props.reducedMotion || props.performanceMode ? 0 : 1}
    cooldownTicks={props.reducedMotion ? 0 : Infinity}
    autoPauseRedraw={props.reducedMotion}
    onRenderFramePost={() => { frames.current += 1; }}
    onNodeClick={node => {
      props.onSelect(node.id);
      graph.current?.centerAt(node.x, node.y, props.reducedMotion ? 0 : 500);
    }} />;
}
