'use client';
import { useEffect } from 'react';
import type { Sample } from './model';

type Counters = { frames: number; geometries?: number; textures?: number };
export function useSampling(read: () => Counters | null, paused: boolean,
  reducedMotion: boolean, onSample: (sample: Sample) => void) {
  useEffect(() => {
    let previous = read();
    let started = performance.now();
    const timer = window.setInterval(() => {
      const current = read();
      const now = performance.now();
      if (current && previous) {
        const seconds = (now - started) / 1000;
        const frames = Math.max(0, current.frames - previous.frames);
        const memory = (performance as Performance & { memory?: { usedJSHeapSize: number } }).memory;
        onSample({ observedAt: new Date().toISOString(), frames, seconds,
          fps: frames / seconds, paused, reducedMotion,
          heapBytes: memory?.usedJSHeapSize ?? null,
          geometries: current.geometries ?? null, textures: current.textures ?? null });
      }
      previous = current;
      started = now;
    }, 1000);
    return () => window.clearInterval(timer);
  }, [read, paused, reducedMotion, onSample]);
}
