# Phase 00 frontend and graph experiment

An isolated Next.js/React/TypeScript compatibility and rendering probe, not the
Phase 01 scaffold or final product design. No database, AI key, remote font,
external graph data, credentials or production routes. Next telemetry is disabled
by the launcher; the server binds only to 127.0.0.1:3015.

## Install and verify

Enter the probe directory from the Engram repository root first. Run each
command separately. Stop on failure; do not use force,
legacy-peer-deps, disable type checking or suppress dependency errors to pass.

```powershell
Set-Location .\scripts\validation\framework_web
npm.cmd install --no-fund
npm.cmd run typecheck
npm.cmd run build
npm.cmd ls --depth=0
```

Commit the generated package-lock.json after successful review. All selected core
versions are exact metadata candidates; @types/node is resolved within Node 24.
skipLibCheck is false. The experiment uses Webpack for the production build;
Turbopack compatibility is not implied. No Next font download is needed.

### Temporary upstream declaration repairs

The initially installed 3D stack failed strict checking: 3d-force-graph 1.80.3
imports a Renderer type absent from @types/three 0.187.0, and three-forcegraph
1.43.7 omits generic constraints required by its own base class. The renderer
declaration in three-render-objects 1.46.0 contains the same invalid import.

Exact overrides retain these observed dependency versions. The postinstall
script applies only the version/hash-checked declaration changes recorded in
graph-type-patches.json: a structural extra-renderer contract matching the
runtime's domElement/render/setSize usage and the missing node/link constraints.
All inputs are checked before any writes; patched inputs are accepted unchanged,
and unknown versions/contents are rejected for review. Runtime JavaScript,
skipLibCheck and build type-error enforcement are unchanged. type-regression.ts
checks valid WebGL/CSS renderers and graph nodes, and intentional invalid cases
must fail compilation; its expect-error directives are negative test assertions.
Review/remove these temporary patches when upstream declarations are corrected.
This is a local compatibility repair, not a claim of upstream support.

The probe now accepts Node 22 or 24. The user terminal reported Node 22.23.4
through fnm while the agent terminal reported system Node 24.15.0; record each
runtime with its own results. No Node installation/profile was changed. Ordinary
npm scripts keep the default .next output. The ignored .next-agent directory is
leftover generated output from an agent-only permission workaround; it is excluded
from the normal TypeScript project. No alternate build configuration is retained.

## Measure the production build

```powershell
npm.cmd run start
```

Run start from the probe directory above; Ctrl+C stops it. Return to the
repository root with `Set-Location ..\..\..` after stopping the server.
Open http://127.0.0.1:3015 in the laptop browser. Development mode is available
with `run dev`, but record performance from the production build, not hot reload.
Keep browser zoom 100%, note browser/hardware acceleration and power mode, and
keep the window at the same size across comparisons. Close developer tools while
measuring. Browser/device details and viewport/DPR are included in exported JSON.

1. In 2D, choose 100 nodes; wait five seconds, click Measure 10 seconds, keep
   the tab visible. Repeat for 200 nodes. Normal motion draws one particle per
   edge when Performance mode is off. The libraries retain their 15-second
   cooldownTime default despite cooldownTicks=Infinity, so layout physics can
   settle/stop during or before a run; this is not proof of continuous physics
   throughput. Workloads are 100 nodes/250 edges and 200/500.
2. Repeat in 3D for both sizes. Rotate/zoom and click nodes outside measurement
   windows. Repeat 200-node 3D with Performance mode on (lower geometry detail,
   no particles). Downloaded samples distinguish the modes.
3. Click Pause rendering; wait three seconds. Frames/window should settle at 0.
   Resume and verify frames advance. Uncheck Graph active and repeat; re-enable
   and verify resume. Test in both 2D/3D. Inactive means the canvas stays mounted
   but hidden with its renderer explicitly paused. Switching to Text unmounts it.
4. Switch browser tabs for five seconds and return. Record whether resume works;
   inspect captured pause samples if available. Background timer throttling may
   mean no sample was captured: absence of samples is not proof of a pause.
5. First turn Performance mode off, leave Graph active on and rendering resumed,
   and leave Reduce motion off. Observe particles moving along edges (the large
   nodes may already have settled). Then turn Reduce motion on. Physics ticks,
   particles and animated camera focus are disabled. The OS preference is also respected and cannot be overridden
   by the checkbox. Verify stationary layout/no path animation and instant focus;
   normal-motion measurements are disabled while reduced motion is active.
6. Choose Text alternative. Use Tab/Enter to select a node and inspect its
   explicit synthetic relationships. Check search, keyboard focus and scrolling.
   The text view remains available if WebGL fails. Record renderer failures rather
   than excluding them or silently treating fallback as a 3D pass.
7. Add notes, including power mode, acceleration, interactions, accessibility,
   pause observations and failures. Download results before refreshing/closing.
   Send ENGRAM_GRAPH_PROBE_RESULT.json for review. Measurements can be repeated
   and all runs are retained in the page until reload.

## Measurement interpretation

2D frames use onRenderFramePost callbacks; 3D uses the Three.js renderer's
info.render.frame counter. Samples cover actual elapsed time in approximately
one-second windows. Ten-second runs report total frames/time and minimum sampled
FPS, with raw samples. Interrupted/background/reduced-motion runs are flagged.
This does not measure per-frame time percentiles, p95 latency or user-input
response time. Compare the approved aim of 60 FPS and minimum 30 FPS to all runs
and report stutters; the average alone is not proof of smoothness.

JS heap is browser-reported and optional, not total browser process memory or GPU
bytes. 3D geometry/texture counts are counts, not memory sizes. CPU/RAM process
measurements and leak observations may need separate browser/OS tools. These are
public synthetic fixtures; graph authorization, provenance, real retrieval,
progressive application loading and final Second Brain acceptance are not tested.
Starting 2D is a probe convenience, not the final default-mode decision.

Renderer APIs and lifecycle references:
- https://github.com/vasturiano/react-force-graph
- https://nextjs.org/docs/app/guides/lazy-loading
- https://threejs.org/docs/#api/en/renderers/WebGLRenderer
