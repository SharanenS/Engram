# Phase 00 graph rendering observations

Observed 14 December 2026 on the user's laptop using the production probe.
Source: attached ENGRAM_GRAPH_PROBE_RESULT (2).json, exported at
2026-12-14T16:30:18.772Z. Data retained in GRAPH_PROBE_RESULT.json with normalized
JSON formatting. Earlier empty-run export is retained separately as initial evidence.

## Workload and environment

- Synthetic deterministic graphs, normal motion, no cloud data or model calls.
- Normal-mode particles are enabled only when Performance mode is off. Installed
  libraries retain a 15-second physics cooldown even with infinite tick count;
  layouts may have settled/stopped before or during captured runs. Results are
  rendering-throughput observations, not a continuous-physics stress benchmark.
- Canvas size 1150 x 480 CSS pixels; device pixel ratio 2 for every run.
- Browser reports Chrome 159 on Windows, 12 hardware-concurrency units; exact
  GPU, physical RAM, power mode and browser acceleration settings not recorded.
- System reduced-motion preference reported false during these runs.
- Two-dimensional rendering uses Canvas callbacks; 3D uses the Three renderer's
  frame counter. Values below were recomputed from raw frames and elapsed time.
- Latest successful user production build, strict type check and audit are
  recorded in INFRASTRUCTURE_VALIDATION.md; temporary declaration patches apply.

## Verified results

| View | Nodes / edges | Performance mode | Seconds | Average FPS | Minimum sampled FPS |
| --- | --- | --- | --- | --- | --- |
| 2D | 100 / 250 | Off | 10.003 | 59.58 | 58.01 |
| 2D | 200 / 500 | Off | 10.000 | 60.00 | 59.97 |
| 3D | 100 / 250 | Off | 11.002 | 59.35 | 52.15 |
| 3D | 200 / 500 | Off | 10.005 | 56.07 | 42.88 |
| 3D | 200 / 500 | On | 10.001 | 60.00 | 59.22 |
| 2D (additional run) | 100 / 250 | On | 10.999 | 60.01 | 59.90 |

All five required configurations are present, plus one additional run. All six
are complete, each covers at least 10 seconds, and all 62 samples contain finite
positive durations, nonnegative integer frames, normal motion and no paused flag.
Recomputed aggregate FPS and minimum-window FPS match the exported values.
Every recorded window exceeds the provisional 30 FPS threshold. This supports
the rendering target for this synthetic workload and viewport in these runs;
it does not establish a guaranteed frame-rate floor for all interactions/devices.
Most observations approach the 60 FPS aim; 200-node normal 3D is slower than its
performance-mode observation. Single runs do not establish a causal speedup or
justify the final product's default mode.

## Pause and memory evidence

The final export retains 30 paused samples, all with zero rendered frames.
They demonstrate inactivity in those windows, but omit mode/workload/pause
reason; do not infer which trigger or renderer each validates. The user later
confirmed the explicit inactive-view/background pause and resume checks passed.

JS heap values are browser-reported and optional, not total process RAM or GPU
memory. Allocation/garbage-collection variation in these short runs does not prove
or disprove a leak. Geometry/texture counters are resource counts, not bytes.
No p95 frame times, interaction latency, long-duration soak or lifecycle leak
measurement is claimed.

## Manual checks: user-confirmed pass

After clarification that Performance mode must be off to observe edge particles,
the user replied "okay then all pass" to checks A-D. Record these as manual,
user-confirmed results, not independent automation or full accessibility certification.

1. In both 2D/3D, make Graph active false, verify frames stop, then restore it
   and verify rendering and interaction resume.
2. Leave the tab for five seconds and return; verify automatic resume.
3. Enable reduced motion in both renderers: layout/particles stop animating and
   node focus is instant. First disable Performance mode to establish visible
   edge-particle motion; large node positions can already be settled. No claim
   of OS preference-change testing yet.
4. In Text alternative, Tab to a node and use Enter; verify visible keyboard
   focus, selected state and relationship details without relying on the canvas.

No manual observation notes were included in the original export; the later
chat confirmation supplies the manual evidence above. Rendering throughput and
these scoped lifecycle/reduced-motion/keyboard checks are complete for this probe.
OS preference-change events, forced WebGL context failure, full WCAG auditing,
long-duration memory behavior and final production Second Brain acceptance are
not claimed. Phase 00 was subsequently accepted with documented constraints on
14 December 2026; see PHASE_00_REVIEW.md.
