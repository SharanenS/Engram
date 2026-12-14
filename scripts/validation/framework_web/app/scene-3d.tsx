'use client';
import { useCallback, useEffect, useMemo, useRef } from 'react';
import ForceGraph3D, { type ForceGraphMethods } from 'react-force-graph-3d';
import { COLORS, fixture, type Link, type Node, type SceneProps } from './model';
import { useSampling } from './sampling';

export default function Scene(props: SceneProps) {
  const graph = useRef<ForceGraphMethods<Node, Link> | undefined>(undefined);
  const data = useMemo(() => fixture(props.count), [props.count]);
  const read = useCallback(() => {
    const renderer = graph.current?.renderer();
    return renderer ? { frames: renderer.info.render.frame,
      geometries: renderer.info.memory.geometries, textures: renderer.info.memory.textures } : null;
  }, []);
  useSampling(read, props.paused, props.reducedMotion, props.onSample);
  useEffect(() => {
    if (props.paused) graph.current?.pauseAnimation();
    else graph.current?.resumeAnimation();
  }, [props.paused]);
  return <ForceGraph3D<Node, Link> ref={graph} graphData={data}
    width={props.width} height={props.height} backgroundColor="#111214"
    nodeLabel="name" nodeColor={node => props.selected === null || node.id === props.selected
      ? COLORS[node.group] : '#303238'}
    nodeResolution={props.performanceMode ? 4 : 8} nodeVal={2}
    linkOpacity={0.25} linkWidth={0}
    linkDirectionalParticles={props.reducedMotion || props.performanceMode ? 0 : 1}
    cooldownTicks={props.reducedMotion ? 0 : Infinity}
    onNodeClick={node => {
      props.onSelect(node.id);
      graph.current?.cameraPosition({ x: node.x, y: node.y, z: node.z + 200 },
        { x: node.x, y: node.y, z: node.z }, props.reducedMotion ? 0 : 500);
    }} />;
}
