'use client';
import dynamic from 'next/dynamic';
import { Component, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { endpoint, fixture, type Sample } from './model';

const Scene2D = dynamic(() => import('./scene-2d'), { ssr: false, loading: () => <p>Loading 2D renderer…</p> });
const Scene3D = dynamic(() => import('./scene-3d'), { ssr: false, loading: () => <p>Loading 3D renderer…</p> });
type Mode = '2d' | '3d' | 'text';
type Run = { mode: Mode; nodes: number; edges: number; performanceMode: boolean;
  width: number; height: number; dpr: number; samples: Sample[];
  status: 'complete' | 'interrupted'; averageFps: number; minimumSampleFps: number;
  meets30FpsAverage: boolean; everySampleAtLeast30: boolean };

class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? <p role="alert">Renderer failed. Select 2D or Text view above. Record this failure with the results.</p> : this.props.children;
  }
}

export default function Probe() {
  const [mode, setMode] = useState<Mode>('2d');
  const [count, setCount] = useState(100);
  const [selected, setSelected] = useState<number | null>(null);
  const [query, setQuery] = useState('');
  const [systemReduced, setSystemReduced] = useState(true);
  const [manualReduced, setManualReduced] = useState(false);
  const [performanceMode, setPerformanceMode] = useState(false);
  const [hidden, setHidden] = useState(false);
  const [active, setActive] = useState(true);
  const [manualPause, setManualPause] = useState(false);
  const [width, setWidth] = useState(800);
  const [sample, setSample] = useState<Sample | null>(null);
  const [recording, setRecording] = useState(false);
  const [runs, setRuns] = useState<Run[]>([]);
  const [observations, setObservations] = useState('');
  const [pauseSamples, setPauseSamples] = useState<Sample[]>([]);
  const container = useRef<HTMLDivElement>(null);
  const pending = useRef<Omit<Run, 'status' | 'averageFps' | 'minimumSampleFps' | 'meets30FpsAverage' | 'everySampleAtLeast30'> | null>(null);
  const reducedMotion = systemReduced || manualReduced;
  const paused = hidden || !active || manualPause;
  const height = 480;
  const data = useMemo(() => fixture(count), [count]);
  const matches = data.nodes.filter(node => node.name.toLowerCase().includes(query.toLowerCase()));
  const selection = data.nodes.find(node => node.id === selected);

  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const motion = () => setSystemReduced(media.matches);
    const visibility = () => setHidden(document.hidden);
    motion(); visibility();
    media.addEventListener('change', motion);
    document.addEventListener('visibilitychange', visibility);
    const observer = new ResizeObserver(entries => setWidth(Math.max(260, Math.floor(entries[0].contentRect.width))));
    if (container.current) observer.observe(container.current);
    return () => {
      media.removeEventListener('change', motion);
      document.removeEventListener('visibilitychange', visibility);
      observer.disconnect();
    };
  }, []);

  const onSample = useCallback((next: Sample) => {
    setSample(next);
    if (next.paused) setPauseSamples(previous => [...previous.slice(-29), next]);
    const run = pending.current;
    if (!run) return;
    run.samples.push(next);
    const interrupted = next.paused || next.reducedMotion;
    const seconds = run.samples.reduce((total, item) => total + item.seconds, 0);
    if (seconds >= 10 || interrupted) {
      const averageFps = run.samples.reduce((total, item) => total + item.frames, 0) / seconds;
      const minimumSampleFps = Math.min(...run.samples.map(item => item.fps));
      setRuns(previous => [...previous, { ...run, status: interrupted ? 'interrupted' : 'complete',
        averageFps, minimumSampleFps, meets30FpsAverage: !interrupted && averageFps >= 30,
        everySampleAtLeast30: !interrupted && minimumSampleFps >= 30 }]);
      pending.current = null;
      setRecording(false);
    }
  }, []);

  const select = useCallback((id: number) => setSelected(id), []);
  function changeMode(value: Mode) { setMode(value); setSample(null); setSelected(null); }
  function startRun() {
    pending.current = { mode, nodes: count, edges: data.links.length, performanceMode,
      width, height, dpr: window.devicePixelRatio, samples: [] };
    setRecording(true);
  }
  function exportResults() {
    const result = { experiment: 'Engram Phase 00 synthetic graph probe',
      exportedAt: new Date().toISOString(), userAgent: navigator.userAgent,
      hardwareConcurrency: navigator.hardwareConcurrency,
      systemReducedMotion: systemReduced, runs, pauseSamples, observations,
      measurement: '2D render callbacks; 3D renderer.info.render.frame. One-second windows. JS heap is browser-reported and may be unavailable; not total process or GPU memory.',
      limitations: 'Synthetic renderer experiment; not production UI, authorization, real-data retrieval, p95 performance or security acceptance.' };
    const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' }));
    const anchor = document.createElement('a');
    anchor.href = url; anchor.download = 'ENGRAM_GRAPH_PROBE_RESULT.json'; anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <>
    <section className="controls" aria-label="Experiment controls">
      <label>View <select value={mode} disabled={recording} onChange={event => changeMode(event.target.value as Mode)}>
        <option value="2d">2D Canvas</option><option value="3d">3D WebGL</option><option value="text">Text alternative</option>
      </select></label>
      <label>Visible nodes <select value={count} disabled={recording} onChange={event => { setCount(Number(event.target.value)); setSample(null); setSelected(null); }}>
        <option value={100}>100</option><option value={200}>200</option>
      </select></label>
      <label><input type="checkbox" checked={performanceMode} disabled={recording}
        onChange={event => setPerformanceMode(event.target.checked)} /> Performance mode</label>
      <label><input type="checkbox" checked={manualReduced} disabled={recording}
        onChange={event => setManualReduced(event.target.checked)} /> Reduce motion</label>
      <label><input type="checkbox" checked={active} disabled={recording}
        onChange={event => setActive(event.target.checked)} /> Graph active</label>
      <button disabled={mode === 'text' || recording} onClick={() => setManualPause(value => !value)}>{manualPause ? 'Resume' : 'Pause'} rendering</button>
      <button disabled={!sample || paused || reducedMotion || mode === 'text' || recording} onClick={startRun}>
        {recording ? 'Measuring… keep this tab visible' : 'Measure 10 seconds'}</button>
      <button disabled={recording} onClick={exportResults}>Download results</button>
    </section>
    <p className="status" aria-live="polite">{count} nodes · {data.links.length} edges · Motion: {reducedMotion ? 'reduced' : 'normal'}
      {' '}· {paused ? 'render pause requested' : 'active'} · System motion preference: {systemReduced ? 'reduce' : 'no preference'}</p>
    <div className="metrics" aria-label="Live renderer measurements">
      <p>Renderer FPS <strong>{sample ? sample.fps.toFixed(1) : 'waiting'}</strong></p>
      <p>Frames / window <strong>{sample ? `${sample.frames} / ${sample.seconds.toFixed(2)}s` : 'waiting'}</strong></p>
      <p>JS heap <strong>{sample?.heapBytes != null ? `${(sample.heapBytes / 1048576).toFixed(1)} MiB` : 'unavailable'}</strong></p>
      <p>3D geometries / textures <strong>{sample?.geometries != null ? `${sample.geometries} / ${sample.textures}` : 'not available'}</strong></p>
    </div>
    <div ref={container} className="canvas-host">
      {mode !== 'text' && <div style={{ display: active ? 'block' : 'none' }} aria-label={`${mode} synthetic graph`}>
        <Boundary key={`${mode}-${count}`}>
          {mode === '2d' ? <Scene2D key={count} count={count} width={width} height={height} paused={paused}
            reducedMotion={reducedMotion} performanceMode={performanceMode} selected={selected} onSelect={select} onSample={onSample} />
            : <Scene3D key={count} count={count} width={width} height={height} paused={paused}
              reducedMotion={reducedMotion} performanceMode={performanceMode} selected={selected} onSelect={select} onSample={onSample} />}
        </Boundary>
      </div>}
      {!active && mode !== 'text' && <p>Graph inactive. After a settling window, renderer frames should remain at zero.</p>}
    </div>
    <section aria-labelledby="text-title"><h2 id="text-title">Text alternative and selection</h2>
      <label>Search synthetic nodes <input value={query} onChange={event => setQuery(event.target.value)} placeholder="For example: incident 11" /></label>
      <p>{matches.length} matches. Graph click or keyboard selection displays the same synthetic relationships.</p>
      <ul className="node-list">{matches.map(node => <li key={node.id}><button
        aria-pressed={selected === node.id} onClick={() => setSelected(node.id)}>{node.name}</button></li>)}</ul>
      {selection && <aside><h3>{selection.name}</h3><p>Synthetic fixture. No real source evidence.</p>
        <ul>{data.links.filter(link => endpoint(link.source) === selected || endpoint(link.target) === selected)
          .map((link, index) => <li key={index}>{endpoint(link.source)} → {endpoint(link.target)}</li>)}</ul></aside>}
    </section>
    <section><h2>Recorded runs</h2><p>Wait five seconds after switching workloads, then measure. Aim 60 FPS; assess the ≥30 FPS target using the actual results.</p>
      <table><thead><tr><th>View</th><th>Nodes / edges</th><th>Performance mode</th><th>Average FPS</th><th>Minimum window FPS</th><th>Status</th></tr></thead>
        <tbody>{runs.map((run, index) => <tr key={index}><td>{run.mode}</td><td>{run.nodes} / {run.edges}</td>
          <td>{run.performanceMode ? 'on' : 'off'}</td><td>{run.averageFps.toFixed(1)}</td>
          <td>{run.minimumSampleFps.toFixed(1)}</td><td>{run.status}</td></tr>)}</tbody></table>
      <label>Manual observations: drag/zoom, selection, reduced motion, hidden-tab pause/resume, text keyboard access, failures
        <textarea rows={4} value={observations} onChange={event => setObservations(event.target.value)} /></label>
      <p>Results remain in this page until downloaded; refreshing clears them. Downloads contain browser/device details, synthetic measurements and your notes.</p>
    </section>
  </>;
}
