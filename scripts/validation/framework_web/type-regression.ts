// Compile-only regression cases for the narrow dependency declaration repairs.
import type { Camera, Scene, WebGLRenderer } from 'three';
import type { CSS2DRenderer } from 'three/addons/renderers/CSS2DRenderer.js';
import type { CSS3DRenderer } from 'three/addons/renderers/CSS3DRenderer.js';
import type { ConfigOptions } from '3d-force-graph';
import type ThreeForceGraph from 'three-forcegraph';

export function validExtraRenderers(webgl: WebGLRenderer, css2d: CSS2DRenderer, css3d: CSS3DRenderer): ConfigOptions {
  return { extraRenderers: [webgl, css2d, css3d] };
}

export function validGeneric(graph: ThreeForceGraph<{ id: number }, { source: number; target: number }>) {
  return graph.graphData();
}

export function invalidRenderer() {
  // @ts-expect-error A renderer must provide render, setSize and domElement.
  const options: ConfigOptions = { extraRenderers: [{}] };
  return options;
}

// @ts-expect-error A graph node must be an object, not a primitive string.
export type InvalidNode = ThreeForceGraph<string>;

export function structuralRenderer(element: HTMLElement): ConfigOptions {
  return { extraRenderers: [{ domElement: element,
    render(_scene: Scene, _camera: Camera) {}, setSize(_width: number, _height: number) {} }] };
}
