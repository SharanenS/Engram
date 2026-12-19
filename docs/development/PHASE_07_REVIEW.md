# Phase 07: GraphRAG and Second Brain

Status: implementation prepared on feature/phase-07-graphrag-second-brain from accepted Phase 06 merge 47198b0. Native migration 0009 was applied successfully by the user; the native comparative retrieval pilot passed its functional checks; corrected browser functionality was accepted by the user. Scoped source cleanup passed; hosted CI/audit remains pending. Rendering samples retain the limitations below. Master specification unchanged; Git staging/commit/push remain manual.

## Developed

- Authenticated canonical graph snapshot/seed/resolve functions, current ACL/source/version/hash/review checks and fixed bounded Neo4j traversal.
- Opt-in GraphRAG fused with Hybrid evidence, original-source citations, final graph revision revalidation and explicit graph-outage Hybrid fallback.
- Lazy 3D and organic 2D explorer, meaningful type groups, focus/neighbor highlighting, selected-link particles, search/filters, progressive loading, evidence/source inspection and entity-to-chat drafts.
- Performance/reduced-motion/hidden-tab pause, render-failure/list fallback and retained human review controls.
- Resumable three-case paired retrieval evaluation using one shared query embedding per case; no generation. A separate MANUAL synthetic graph supports approximately 200-node browser measurements.

See ../decisions/0007-graphrag-second-brain.md for limits and security boundaries. Graph evidence is not a confidence score or automatic human verification. Cross-source automatic entity merging remains deliberately absent.

## Local checks

Local verification passed: 204 backend tests (one native-PostgreSQL test skipped), strict backend typing and lint/formatting, isolated PostgreSQL migration/authorization contracts, 12 frontend tests, frontend strict typing and production webpack build. Native PostgreSQL and full dependency/advisory audits remain hosted CI gates. Routine local checks make no provider/model requests. The agent made no Gemini requests. The subsequent user-run live pilot results are recorded below.

New frontend packages use the exact Phase 00 probe lock versions: three/@types/three 0.187.0; react-force-graph-2d/3d 1.29.3; pinned graph transitives and SHA-checked declaration-only fixes. Shared existing app/probe package versions matched. User native npm ci validated the merged lock and installed 137 platform-relevant packages; audit intentionally deferred to CI. No backend package additions.

## One-time native setup, services stopped

The agent prepared ignored ENGRAM_GRAPH_READ_ENABLED=true locally. Existing HTTPS transport, database, credentials and Free-tier limits are retained. Graph reads pass credentials to API/worker only; the browser gets none. No new account, key or paid resource is needed.

From the repository root:

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/development/phase07_setup.py --apply
```

This applies forward migration 0009 only, reloads PostgREST metadata and makes no model request. The agent environment cannot reach hosted PostgreSQL; use the native terminal. No dependency resync is needed after the completed npm install, and there are no new backend requirements. Do not repeat successful Phase 06 setup or schema recovery.

## Start services, one terminal each

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase07.py api
.\.venv\Scripts\python.exe scripts/development/run_phase07.py web
.\.venv\Scripts\python.exe scripts/development/run_phase07.py worker
```

Web: http://localhost:58240/app ; API: http://127.0.0.1:8001/health/live . Keep API and worker running while parsing/indexing/projecting. Web is needed for manual review. All can stop with Ctrl+C between sessions; state/jobs resume without a new extraction. Existing embedding admission is conservative, so indexing may take several minutes.

## Controlled paired comparison

In a fourth terminal, repository root:

```powershell
.\apps\backend\.venv\Scripts\python.exe -I scripts/validation/phase07_live.py --live --confirm-free-tier
```

Uses existing synthetic A/B users from private .env. It creates exactly two fixed sources and 103 MANUAL annotations in one named synthetic workspace; no knowledge extraction or generation call is made. The bridge source is bounded to eight indexing chunks, normally fewer; the performance source is never sent to Gemini. Three cached query vectors are reused across Hybrid and GraphRAG. This is genuine Hybrid/vector+keyword vs graph enrichment, not a keyword-only substitute. Quote/citation validation remains but no model answer is generated.

The script keeps fixture/run state in ignored tmp/phase07_live_state.json and writes evaluation/reports/phase07_comparison.json. Do not delete state or run two instances. A completed comparison will not repeat embeddings. An uncertain provider outcome retains its marker and needs review before manual retry; no automatic paid/model fallback. Successful indexing is reused on resume. Bounded local budget admission polling sends no Gemini request. Reported ranking regressions and multi-hop observations need review before acceptance.

## Browser checklist after comparison

Sign in with synthetic account A, using the locally saved credentials without sharing them. Select the workspace named in the comparison report. The MANUAL fixtures are intentionally retained; do not request AI extraction on them.

1. Open Knowledge Graph: verify real nodes/links, honest loaded counts, initial 2D, type/source/review filters and search. Load the remaining page and expand a selected node's authorized neighbors.
2. Select a bridge node, inspect its relation quote/original evidence, then use Ask the assistant. Confirm the draft and source scope populate without automatically sending a model request.
3. Test 3D rotation/zoom, node focus, selected-link animation, unrelated-node fade, then switch to 2D/list. The list must work with Tab/Enter. Review facts must retain the existing decision/reason controls.
4. Pause/resume, toggle performance mode, hide/restore the tab, and enable system/browser reduced motion. Reduced motion removes particles and animated focus. Layout settles normally; link particles animate only for selected connections.
5. For both 2D and 3D at approximately 200 loaded nodes, press Measure rendering, leave the tab visible for 20 seconds and record the reported callback FPS/p95 interval with the mode, node/link counts and performance/reduced-motion settings. This is browser/hardware-specific and excludes GPU timing. Do not infer a large-graph performance pass from the small bridge alone. Prefer 2D/performance/list if 3D is constrained.
6. Switch workspaces/session and verify prior graph/details disappear. Existing document search and Hybrid mode remain available without graph selection.

Keep the test fixtures until browser metrics are reviewed. Do not stage generated node_modules, .next, ignored state, .env, certificates or agent instructions.

## Scoped cleanup after browser review

```powershell
.\apps\backend\.venv\Scripts\python.exe -I scripts/validation/phase07_live.py --live --cleanup
```

Verifies exact workspace owner/name and fixed source names/hashes before deleting only these sources. Canonical/explorer access disappears immediately. Source originals and projection tombstones are asynchronous; the helper does not claim provider file purge is complete. Empty synthetic workspace/tombstone metadata remain. Keep the worker running to finish cleanup; all services may close while resting. Hosted CI/audit and user acceptance are required before manual merge. PR description remains 3-5 lines.

User native phase07_setup.py --apply passed: authorized graph retrieval migration committed; AI limits unchanged and no Gemini requests made. No further migration application is needed in the current workspace.


## Native paired pilot outcome

User-run pilot 136d2465 completed. Three paired cases each retained all annotated evidence in both Hybrid and GraphRAG; context precision was identical (1.0, 0.667, 0.333), with no target-rank improvement or evidence-recall regression. Authorized paths reached three hops. GraphRAG retrieval took 1.68–2.36 seconds versus 0.74–1.08 seconds for Hybrid; these are three observations, not a latency percentile or general quality benchmark. This fixture demonstrates functioning graph enrichment, not improved retrieval quality.

Usage records show three indexing and three query embedding reservations, three cached query vectors and zero generation requests. Provider token usage was unavailable; reservation estimates are not actual token usage. The 103 graph relations were MANUAL annotations, so this is not extraction evaluation. Fixtures remain in workspace `Engram Phase07 validation 136d2465` for browser and rendering checks. Do not repeat the completed pilot.


## Browser feedback and view-stability repair

User observed background resets, lost detail selection and camera jumps, including in 3D/performance mode. Initial samples at 204 nodes/103 links were 2D 6.5 render callbacks/s (p95 interval 17.6 ms) and 3D 60.0 callbacks/s (p95 17.5 ms). The 2D renderer can stop redrawing an idle scene, so average callback rate is not continuous interaction FPS; neither sample proves interaction smoothness. Browser acceptance remains pending these repairs.

Background permission checks now revalidate all loaded fact IDs, preserve unchanged fact objects, selection and source context, and do not pause rendering while network requests run. Changed or denied evidence still clears protected context. Surviving nodes retain simulation positions across data updates. Automatic fit runs at most once per mounted renderer and yields to user interaction; selecting a node stops layout drift. Finished timing results remain visible after view changes. Workspace switching reloads the current section under the new workspace rather than always navigating to chat. Four focused model/refresh regression tests and strict frontend typing passed; no additional model pilot is required.


## User-confirmed corrected browser behavior

User confirmed all four focused post-repair checks work as expected: reading selected evidence for over one minute preserves the loaded view/selection/zoom; 3D exploration and performance mode avoid sudden automatic refitting; workspace changes retain the graph section with scoped data; graph-to-assistant handoff populates the draft without automatic submission. Final production build passed after the repairs. Prior rendering samples remain observations rather than a general interaction-performance guarantee. Scoped fixture cleanup and hosted CI/dependency audit remain outstanding.


## Scoped cleanup confirmed

User-run --live --cleanup passed exact workspace/owner/source/hash checks and confirmed deleted fixture evidence is inaccessible in explorer. Report fixture_retained is false. The previous generic completion line incorrectly said fixtures remained; corrected cleanup-specific output without repeating live requests. This is logical deletion/access invalidation, not proof that asynchronous original storage cleanup and Neo4j tombstones have finished. Empty synthetic workspaces and metadata may remain. Ready for manual Git checkpoint; hosted CI/audit must pass before merge.
