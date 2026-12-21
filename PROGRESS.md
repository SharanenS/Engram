# Engram progress

Current status (21 December 2026): Phases 00-10 are merged; Phase 10 and the
workspace UI changes are on main at 2bb1661, confirmed by the user's clean checkout.
Phase 10 native acceptance is complete: saved positive/negative model-free cases,
immutable cutoffs, separate review audit, historical cutoff isolation, same-workspace
private-source isolation and rejected-history invalidation. The last two browser
checks are user confirmed; the read-only inspection recorded six assessments and
zero AI reservations before rejection. Hosted merge was user confirmed after the
CI formatting fix; final hosted logs were not independently inspected in this
closeout. Phase 11 (Slack and Gmail) is next and has not started.
See [Phase 10 review](docs/development/PHASE_10_REVIEW.md).

The UI follow-up notes below are a chronological implementation record. Their
pending browser/acceptance statements describe those earlier checkpoints; this
closeout supersedes them. Native GitHub timeout recovery itself is not independently
established by the prevention inspection.

21 December UI follow-up: Risk Alerts has compact review rows, history cards,
an outcome-aware activity list, search/filters, newest-first recent results and
page-size navigation. Review decisions use spaced action cards and reason dialogs.
Removed first-use guidance for now. Follow-up browser feedback prompted a top-menu
icon rail that expands in place, explicit workspace-name truncation and a stable
Graph tool/canvas layout. The graph empty state distinguishes synced documents
from explicitly extracted relationships; no extraction is automatically requested.
Removed the redundant GitHub provider banner. Knowledge now has a dedicated command
header, source overview and document reading workspace with expandable processing
actions. Document deletion uses a modal with safe initial focus and preserves a
failed request for retry. The upload dialog stays compact with a short-screen
scrolling fallback. No dependencies, provider/model requests or backend policy
changes were introduced. Biome static component checks pass; CSS has non-blocking
cascade warnings. Native browser review and fresh hosted CI remain required before
merge.

Latest UI follow-up: compacted repository metadata/status/actions, moved graph
view/performance/measurement controls into the footer, and fixed rail row heights
to avoid vertical movement during collapse. Investigated missing GitHub sources
and risk results in code: the existing source-access predicates exclude imports
when repository authorization is expired/unavailable, and prevention reads reuse
those predicates. The user's screenshot shows access recheck needed with a provider
unavailable pause; this explains a possible shared cause, not proof of database
record retention. Added an owner-only saved-connection-state notice in Knowledge
and Risk Alerts. No access predicate, ingestion behavior, database data or retention
policy changed. A successful native sync/access recheck and refreshed lists remain
to be verified; no provider requests or AI calls were made by the agent.


Further browser follow-up: Graph source choice and fact review now use large
in-place dialogs. Source links in prevention cards use an authenticated version
preview with a friendly unavailable state, original download and passage paging.
Already-verified history records retain a visible Verified action state. GitHub
sync state and access state are displayed independently, progress polling is
faster while queued/running, and duplicate queue resets are disabled. Fixed the
sidebar bottom stack and workspace avatar anchor to avoid reflow while toggling.
The native worker log identifies a pull-request planning ReadTimeout followed by
three service failures and worker shutdown. Pull listing read timeout is now
bounded at 20 seconds (other requests stay at eight); no automatic HTTP retry was
added. Non-fence HTTP failures propagate to the bounded supervisor, which now
prints only safe stage/category/status diagnostics. Added mock regression cases
for timeout bounds and 403 versus 503 handling. Runtime suites remain deferred to
hosted CI under the established telemetry restriction; native recovery and browser
acceptance remain pending. No agent-side provider/model request or Git mutation.


Document opening regression fixed: detail source metadata was incorrectly typed
as a document-list row, and the redesigned heading called source.kind.toUpperCase()
even though the detail RPC returns kind on version. The detail type now models
source metadata separately and the heading uses version.kind, matching migration
0005. This was a render failure, not evidence that the source was unavailable.
Completed the remaining UI follow-up: equal decision targets with descriptions,
a contextual rejection/verification dialog, content-sized fact review with one
loaded fact per page, centered private chat history with search/dates/status and
race-guarded list requests, and a hidden composer scrollbar without disabling
scrolling. Historical cards retain their existing two-column desktop layout and
single-column narrow-screen layout. Component static checks and whitespace checks
passed; native build/browser acceptance and hosted CI remain pending. No new
provider/model request, migration, dependency or Git mutation was made.


Settings/onboarding UI follow-up: fact review now uses explicit fit-content height
rather than stretched fixed-position auto sizing, with a compact evidence toolbar
and empty state. Settings has account/workspace/security/usage navigation, native
radio theme choices, grouped membership/invitation controls, matched loading
placeholders and password recovery inside Security. Recovery uses the existing
reset endpoint only after an explicit button click and does not claim confirmed
email delivery. Onboarding uses a compact two-card create/join layout sized for a
normal desktop viewport; short/mobile screens and validation messages retain
natural scrolling so fields are not clipped. Existing form actions, owner checks,
invitation handling, session revocation and AI usage semantics are preserved.
Static checks passed; browser acceptance and hosted CI remain pending.


Settings selection/spacing follow-up: Account is now the default in a keyboard-
navigable tab menu; only the selected section is visible. Previously visited form
panels stay mounted and hidden to preserve drafts, while AI usage is not mounted
until opened. Removed the decorative Settings heading icon and redundant workspace
caption below the section menu. Widened onboarding's symmetric create/join cards
and their controls, and enlarged fact review while retaining fit-content height.
AI usage calculation/display and quota policy were not changed; remaining-allowance
UI is a discussion item only. Component/static checks passed; native build/browser
review and hosted CI remain pending.


No new dependencies, GitHub permissions, model choices or AI cap changes.
Model-free operation is the default. No agent-side provider request, cloud
migration, service launch or Git mutation was made for Phase 10.

Phase 09's final native inspection confirmed nine fixture sources deleted, zero chunks
and zero AI reservations. Original-file cleanup remains asynchronous; physical
object absence was not verified. One provider_unavailable pause recovered after
an explicit retry; its original cause is unclassified. Safe diagnostics are now
available. No agent-side Gemini/GitHub calls or Git mutations. Master specification,
model caps and LKR 0 operating constraints are unchanged.

The user was instructed to deactivate the temporary GitHub webhook and stop all
five services after the checkpoint; completion is not assumed. All may close
between sessions. Cleanup jobs remain recoverable. Future GitHub ingestion needs
API/worker; browser review also needs web; real local webhook delivery additionally
needs the opt-in receiver and a deliberately activated temporary tunnel.

Local test/typecheck execution remains blocked following automatic approval
review of Application Insights egress. The user chose hosted CI with telemetry
blocked. Phase 09 is now merged; the new Phase 10 changes need a fresh hosted run. Staging, commit, push and merge remain manual.

## Authoritative baseline

Engram_Master_Project_Specification(1).docx â€” version 1.0, 14 December 2026.

Preserve approved scope, architecture, UI, budget, security and acceptance criteria. Report blockers and conflicts; obtain explicit authorization before changing approved decisions.

## Repository preparation

Repository history below is chronological. Current authoritative status is at
the top of this file; earlier pending statements are retained as historical notes.

- Local Git repository initialized on `main` by the user.
- Origin configured as `https://github.com/SharanenS/Engram.git`.
- Initial README, ignore rules, progress record and changelog prepared.
- Initial checkpoint committed and pushed by the user: `6d6b177`.
- Phase 00 branch created by the user: `feature/phase-00-infrastructure-validation`.

Repository preparation does not complete Phase 00 or Phase 01. Local tool checks and the user-run Gemini model-discovery and synthetic smoke experiments have passed. No application functionality has been implemented. See [the validation report](docs/development/INFRASTRUCTURE_VALIDATION.md).

## Phase 00 milestone: local tools and Gemini

- uv 0.13.15 installed and independently verified locally.
- Engram Free-tier dashboard and model quotas recorded.
- User-run authenticated model listing passed.
- User-run gemini-3.1-flash-lite structured JSON test passed: 3.34 seconds, 27 prompt tokens, 35 output tokens, 62 total tokens.
- User-run gemini-embedding-001 test passed: 768 finite values, nonzero vector, 0.80 seconds, L2 norm 0.586346.
- Embedding token usage unavailable from the response; not assumed zero. Normalization remains an implementation requirement.
- These are single smoke observations, not quality or p95 benchmarks. Final production model selection remains pending evaluation.
- Milestone committed and pushed by the user: `ad76d85`; working tree was clean afterward.
- Supabase Free project healthy in South Asia (Mumbai), Nano compute, with no repository connected. User-run inventory confirmed PostgreSQL 17.12; vector 0.8.2 and PGMQ 1.5.1 installed.
- User-run vector check passed (768 dimensions, cosine distances 0 and 1); six PGMQ single-session checks passed including enqueue rollback, visibility, redelivery, acknowledgement and test queue cleanup.
- User-run local database check passed in 1.14 seconds: configured root CA, verify-full TLS, PostgreSQL 17.12, read-only transaction on, expected extension versions/schemas.
- Supabase infrastructure milestone committed and pushed by the user: `cf2f0fa`; working tree was clean afterward.
- User-run Auth suite passed in 10 requests: both identities, incorrect-password and malformed-JWT rejection, refresh, logout/refresh revocation and session cleanup; no immediate access-JWT invalidation claim.
- User-run SQL-role RLS capability test passed for both synthetic workspaces: own access, cross-workspace denials, membership revocation and anonymous denial; fixture schema rollback confirmed. Production policies and HTTP/JWT integration for application tables remain untested.
- User-run private Storage suite passed: both users' own uploads/downloads, bidirectional cross-user download denial, anonymous/public-URL denial and cross-user upload/delete denial. Six Auth and 14 Storage requests; test-file metadata absence and test-policy cleanup confirmed.
- User confirmed deletion of the empty engram-phase00-private bucket and both synthetic Auth users. Agent verified that all four local test credential entries are absent, without displaying other .env contents. Remote bucket/user deletion is user-confirmed, not independently inspected.
- Auth/RLS/Storage milestone committed and pushed by the user: `ce755fc`; working tree was clean afterward.
- Current Engram Aura instance is `7a0b82d2`; earlier instance screenshots are historical. User-run Aura Query returned node_count 0 and SHOW DATABASES confirmed `7a0b82d2`, matching local configuration.
- User-run direct Neo4j diagnostic passed in 0.93 seconds: DNS/TCP, certificate-verified TLS/authentication and parameterized query against configured database. Normal neo4j+s routing and graph capabilities remain pending; no permanent connection-mode change made.
- User-run `neo4j_connection.py --home-database-diagnostic` passed in 1.48 seconds with driver 6.4.1: routed neo4j+s, verified TLS/authentication, actual graph MATCH and exact bound parameter results, transaction rollback. No .env change. This is one successful home-database observation; explicit database routing failures remain unexplained. Graph writes/constraints/cleanup are pending via `neo4j_graph_smoke.py --home-database`.
- User-run `neo4j_graph_smoke.py --home-database` passed (fixture `299c3a016582494a83578f525ee50fef`): composite uniqueness, IDs reused across workspaces, bounded tenant-filtered traversal rejecting a deliberately cross-workspace edge, bound quoted input and duplicate rejection. Node rollback and temporary constraint removal/absence verified. These validate prototype query capabilities, not production authorization, projection recovery or sustained reliability. Neo4j milestone ready for manual Git review; Phase 00 remains in progress.
- Next: Neo4j and remaining Phase 00 gates. Phase 00 is not complete.
- Neo4j milestone committed and pushed by the user: `7b4ce22`; working tree was clean afterward.
- Supabase organization Usage screenshots confirm Free Plan, billing cycle 14 December 2026 to 14 January 2027, no exceeded quota and no overage billing. All-projects usage: database 0.027/0.5 GB, file storage 0/1 GB, egress 0/5 GB, cached egress 0/5 GB, MAU 3/50,000; these are dashboard readings, subject to display rounding and refresh delay.
- GitHub billing overview screenshot shows GitHub Pro and Copilot Student at $0.00/month, $10.02 gross metered usage matched by $10.02 included usage discounts, and $0 Copilot additional usage. Budget enforcement is not shown; Budgets and alerts inspection remains pending. No billing settings changed.
- Subsequent GitHub Budgets and alerts screenshot confirms five account-scoped $0 budgets with Usage blocked: Codespaces, All AI Credit SKUs, Packages, Actions and Git LFS. Included usage alerts are On. This supersedes pending budget inspection above; no settings change required. Azure reserve and remaining Phase 00 compatibility/rendering checks remain open.
- Azure Overview screenshot shows subscription named Azure for Students, Active, Owner role, Plan Azure Plan and no active resource emitted usage yet. Credit balance, expiry and spending-limit state are not visible; reserve validation remains pending those details. No resources created or subscription changes made.
- User reports Sponsorships portal has no active Sponsorship. Credit reserve is unverified; no assumed balance recorded. Read-only Education Hub Overview check is next; no new subscription, upgrade or Azure usage.
- Subsequent Education Hub screenshot confirms US$100 out of US$100 available, 365 days to expiry on 14 December 2027 and December costs US$0.00. This supersedes the unknown balance/expiry above. Sponsorships discrepancy remains unexplained; spending-limit state not displayed. Azure remains unused reserve.
- Account quota/reserve documentation checkpoint committed and pushed by the user: `d1de3bc`; working tree clean afterward. Framework inventory then collected 20/23 public metadata candidates; SQLAlchemy, uv and Ruff blocked by collector validation/size limit. Prepared bounded PyPI info-only parsing and resume of the three blocked entries; no installs or dependency compatibility claim. Offline parser checks passed.
- User-run inventory resume completed all 23 candidates. Prepared isolated backend dependency inputs and offline runtime smoke probe; candidate pins checked against inventory and syntax validation passed. Actual resolution/install/runtime, frontend compatibility and graph performance remain pending. Root validation environment is not the install target.
- User resolved/installed 111 backend probe dependencies with hashes and wheels on Python 3.13.5. Five initial smoke groups passed; FastAPI/Pydantic failed because the probe's blanket network guard conflicts with Windows asyncio socketpair setup. Prepared a narrow stdlib-only loopback exception, bounded internal listener and explicit network denial checks. Agent-local denial checks passed; full agent-local run waited at socketpair accept and was stopped. Updated full user-terminal rerun pending; dependency versions unchanged.
- Updated user-run backend probe passed all seven groups in 3.319 seconds. Agent read result JSON and independently checked dependency consistency: 111 packages, all compatible per uv pip check. Exact experiment versions/scope recorded in docs/development/VERSION_MATRIX.md. Backend milestone ready for manual Git review; frontend build, 2D/3D performance and remaining Phase 00 gates are still pending.
- Python compatibility milestone committed and pushed by the user: `2686bc6`; working tree clean afterward.
- Prepared isolated `scripts/validation/framework_web` Next.js/React/TypeScript and lazy-loaded 2D/3D graph probe. Synthetic workloads 100/250 and 200/500 nodes/edges; actual renderer frame samples, optional heap/count metrics, motion/performance/pause controls, text selection and downloadable observations. Launcher/config syntax and 10 candidate pins checked. Agent npm install blocked by DNS ENOTFOUND; no successful frontend install, type check, build or performance result yet. User-terminal install/build is next.
- User frontend install succeeded with 0 audit vulnerabilities reported under fnm Node 22.23.4/npm 10.9.9, but strict typecheck/build found upstream graph declaration defects. Prepared hash/version-guarded type-only repairs and compile regression cases; no runtime changes or type-check suppression. Strict typecheck passed on agent Node 24.15.0; build TypeScript stage passed but prerender output hit EPERM. Default config restored; user lock refresh/full build on Node 22 remain pending. No Node installation change, final graph-library acceptance or measured FPS claim.
- User rerun passed install/postinstall, 93-package audit with 0 reported vulnerabilities, strict typecheck and full Next.js production build, including static prerendering. Agent verified refreshed package-lock metadata and versions. This supersedes pending frontend build above. Browser 2D/3D measurements and lifecycle/accessibility checks are next; Phase 00 remains in progress.
- User browser screenshots show live renderer samples around 60 FPS (60.0 and 59.5), with reported JS heap 21.6 and 18.6 MiB. Full controls/Recorded runs are not shown; these are preliminary observations, not completed workload benchmark evidence. Raw exported runs and lifecycle/accessibility observations remain pending.
- Read initial graph JSON export: runs=[], blank notes; 30 paused samples all have zero renderer frames/FPS. Retained initial evidence in GRAPH_PROBE_INITIAL_RESULT.json. Additional workload screenshots show live readings around 60 FPS, but no completed benchmark run is recorded. Need a completed 10-second Recorded runs row for each configuration before performance acceptance; captured pause windows are retained.
- Subsequent screenshot confirms completed 2D 100-node/250-edge run with Performance mode on: average 60.0 FPS, minimum window 59.9 FPS. Recording works; retain this additional run. Requested performance-off baseline/configurations and refreshed raw export remain pending.
- Final graph JSON verified: 6 complete >=10-second runs, 62 valid raw samples, all 5 required configurations covered, recomputed averages/minima match. Required averages 59.58/60.00 FPS (2D 100/200), 59.35/56.07 FPS (3D 100/200), 60.00 FPS (3D 200 performance mode); lowest window 42.88 FPS. Saved raw data and GRAPH_RENDERING_VALIDATION.md. Throughput target supported for measured workload; remaining manual lifecycle/reduced-motion/keyboard checks and other Phase 00 gates not yet accepted.
- After motion-test clarification, user confirmed A-D all pass: inactive view stop/resume, background-tab resume, reduced motion/instant focus in both renderers and text-view keyboard relationship access. These are manual user confirmations. Frontend/graph milestone ready for manual Git checkpoint; Phase 00 final review and acceptance are still pending.
- Frontend/graph milestone committed and pushed manually by the user: `6622183`; working tree clean afterward. Prepared PHASE_00_REVIEW.md with scoped outcomes, evidence, constraints and proposed next-phase boundary. Awaiting explicit Phase 00 acceptance; no Phase 01 implementation.
- User accepted Phase 00 after the operating constraints were restated and requested staging the review checkpoint. Phase 00 accepted with documented constraints on 14 December 2026. Manual Git checkpoint and branch merge are next; Phase 01 remains unstarted.

## Phase tracker

Phase 01: user merged Phase 00 into main at 5f58b7b and created
feature/phase-01-engineering-foundation. The engineering foundation now includes
independent web/API/idle worker entry points, explicit configuration, health/error
contracts, one Alembic history, app locks and read-only CI. Latest local checks:
12 backend tests passed without warnings; Ruff lint/security/format and strict
mypy passed; frontend install/lint/typegen/types/build and served-page checks
passed; Python/npm audits reported no known vulnerabilities; redacted Gitleaks
history/current-file scans found no leaks. Windows sandbox build/cache limitations
and unexecuted hosted CI are documented in PHASE_01_REVIEW.md. No cloud calls,
remote migrations, deployment or Git writes. User confirmed all requested browser
checks matched expectations and authorized the Git checkpoint on 14 December
2026. Manual Git checkpoint and hosted checks remain pending. Phase 02 unstarted.

Phase 01 milestone committed/pushed manually as d39473a. First hosted run
49350939243 passed secrets but foundation failed before application checks:
ubuntu-latest selected Ubuntu 26.04 without a Python 3.13.5 artifact. Official
actions/python-versions manifest confirms 24.04 support. Foundation runner pinned
to ubuntu-24.04; Python/dependency versions unchanged. Workflow YAML and diff
checks passed locally. Fix commit/push and successful hosted checks pending.

| Phase | Scope | Status |
| --- | --- | --- |
| 00 | Infrastructure validation | Accepted with documented constraints, 14 December 2026 |
| 01 | Engineering foundation | Accepted/merged; PR and main CI passed |
| 02 | Authentication and app shell | Accepted/merged at ff7ed4d; invitation SMTP remains a documented limitation |
| 03 | Document ingestion | User accepted and merged at 8b37ef9 |
| 04 | Traditional RAG | User accepted baseline with documented quality limits, 16 December 2026; manual Git/CI/merge pending |
| 05 | Hybrid RAG | Merged; see phase review and changelog for scope/limitations |
| 06 | Canonical knowledge graph | Merged; see phase review and changelog for scope/limitations |
| 07 | GraphRAG and Second Brain | Merged; see phase review and changelog for scope/limitations |
| 08 | Conversational intelligence | Merged; see phase review and changelog for scope/limitations |
| 09 | GitHub integration | Merged; see phase review and changelog for scope/limitations |
| 10 | Prevention Engine | Merged at 2bb1661; native acceptance user confirmed, 21 December 2026 |
| 11 | Slack and Gmail | Not started |
| 12 | Historical intelligence | Not started |
| 13 | Comprehensive QA | Not started |
| 14 | Portfolio release | Not started |

## Checkpoint workflow

For each important working milestone and completed phase:

1. Implement the authorized scope and run relevant checks.
2. Record actual changes, test results, limitations and blockers here.
3. Review `git status` and `git diff`; check for secrets and unrelated files.
4. Manually stage explicit paths, review `git diff --cached`, commit and push.
5. Obtain phase acceptance before beginning the next phase. A milestone commit alone does not complete a phase.

Use focused commit messages describing actual changes, for example `feat(ingestion): add document validation` or `docs: record phase 00 validation results`. Keep `main` stable; use `feature/phase-XX` branches as needed. Do not weaken tests or claim unmeasured results.

## Phase 02 implementation checkpoint â€” 15 December 2026

Phase 01 PR #2 merged at 75e080f; corrected PR run 49351812612 and main run
49352105598 succeeded. User created clean feature/phase-02-authentication-app-shell.
Added Supabase SSR email/password flows, verified FastAPI identity, user-JWT
PostgREST commands, workspace RLS/invitations/revocation and responsive shell.
26 backend tests and 4 frontend security tests passed; one local PostgreSQL test
was skipped because native connections are denied in the agent environment.
The full equivalent SQL contract passed on Supabase PostgreSQL 17.12 with rollback
confirmed. Canonical Alembic revision 0002_identity_workspace was then applied;
five RLS tables and the revision were verified. No fixture users/workspaces persist.
Exact local callback URLs added; confirmation enabled and anonymous/social login
disabled were verified. No emails, AI calls, paid resources or Git writes.
Strict types, lint, production build and dependency audits passed; final secret
scan and browser checks are recorded in PHASE_02_REVIEW.md. Actual mail delivery,
authenticated browser/JWT-to-RLS integration, refresh/revocation UX, user phase
acceptance and hosted CI remain pending. Phase 03 has not started.


### Phase 02 review checkpoint - 15 December 2026

User confirms recovery email arrives and reports the other reviewed features are
okay. Settings navigation still feels delayed; user explicitly carries the fix
into the beginning of the next phase. Added loading/streaming and batched live
settings reads, themed workspace switching, viewport-constrained chat, accurate
callback/email errors, refreshed invitation lists and optional guarded SMTP.
Custom SMTP was observed disabled during authorized read-only inspection;
automatic invitation delivery remains unconfigured/unverified. No email, AI,
paid resource, Git staging, commit or push was performed by the agent.
Ready for a manual checkpoint after local checks; hosted CI and merge acceptance
remain pending. See PHASE_02_REVIEW.md. Phase 03 has not started.

Final checkpoint checks passed: 33 backend tests (one native PostgreSQL check
skipped locally), 9 frontend tests, strict types, lint/security checks, production
webpack build and a 133-file secret scan. Five existing CSS specificity warnings
remain non-blocking. Hosted PostgreSQL/CI must pass before merge.


## Phase 03 implementation checkpoint - 15 December 2026

User merged Phase 02 at ff7ed4d and created a clean
feature/phase-03-document-ingestion branch. Added forward migrations
0004_settings_context and 0005_document_ingestion; private sources, versions,
chunks, restricted Storage policies and fenced durable PostgreSQL jobs. Added
four-format bounded parser, dedicated-identity worker, source API/BFF and the
Knowledge library with visibility, original inspection, retry and deletion.
Settings now uses one verified identity plus one canonical context RPC, pooled
transport and no speculative sidebar prefetch. Live navigation timing remains
unmeasured; do not claim the user's latency defect resolved until browser review.

Local checks: 61 backend tests passed, one native PostgreSQL-service check skipped;
exact isolated PostgreSQL/WASM role/RLS contracts passed for Phase 02 and Phase 03.
Strict Python/frontend types, lint and 10 frontend tests passed; Python dependency
audit found no known vulnerabilities. Production build and final scan are recorded
in PHASE_03_REVIEW.md after completion. No AI, email, paid resources or Git writes.

The hosted private bucket, synthetic worker identity/grant, forward migration
application, actual Storage lifecycle, final browser checks and CI are pending.
See docs/development/PHASE_03_REVIEW.md for bundled setup and manual checks.
Phase 03 is not accepted or merged; Phase 04 has not started.

Final local build passed. Gitleaks: 149 Git-visible files, no leaks. Windows/Linux
strict type checks passed. Pending credential/setup/browser gates remain unchanged.

User-run Phase 03 setup reported PASS for migrations/private bucket/worker grant.
Locked uv sync passed; API readiness and public web login returned HTTP 200.
A real worker authentication/queue check exited 0. API/web/worker started for
manual browser testing. No live document lifecycle or Settings performance pass
is claimed yet; no AI calls or Git staging/commit/push.


Runtime correction: agent-launched web and worker later terminated when outbound
Supabase HTTPS was blocked by execution-environment policy. Earlier HTTP 200 and
worker-exit-0 results were startup observations, not sustained availability.
User-owned PowerShell launchers are needed for the live review. No network/TLS
restriction was bypassed, and no end-to-end import success is claimed.


User review update (15 December 2026): all eight Phase 03 functional browser
checks reported working. Settings navigation still waits several seconds for
authorized context; performance remains open. Knowledge library visual refinement
requested: themed document cards, upload controls and a viewport-centred dialog.


Settings loading refinement (15 December 2026): synchronous Settings page
structure with a Suspense boundary and route-specific section placeholders
replaces the generic workspace loader during in-app navigation. Forms and
membership data still render only after the existing fresh authorization checks.
No cross-request data cache, speculative provider calls or new dependencies.
This improves rendering feedback; provider latency has not been measured or
claimed eliminated. User repeat-navigation and refresh verification is pending.


Phase 03 final acceptance (15 December 2026): user reports all eight functional
checks passed and accepts Knowledge redesign plus revised Settings loading.
Ready for manual staging/commit/push; hosted CI and merge pending. No measured
provider-latency claim. Phase 04 has not started.


## Phase 04 implementation checkpoint - 15 December 2026

User merged Phase 03 at 8b37ef9 and created a clean feature/phase-04-traditional-rag.
Added default-off privacy/quota gateway, approved 768-dimensional embedding space,
fenced durable index jobs, exact ACL-filtered cosine retrieval, LlamaIndex retriever,
quoted cited answers, evidence drawer and nullable usage figures. One forward
migration 0006; no keyword/hybrid/graph or multi-turn history yet.

Network-denied suite: 88 passed/one native PostgreSQL skipped. Three exact isolated
PostgreSQL/WASM role contracts passed with pgvector. Strict types, Ruff, frontend
checks/10 tests and production build passed. Regular Python tests/audit encountered
unverified telemetry and were rejected; offline tests passed under an audit guard.
Final audit/scan evidence is recorded in PHASE_04_REVIEW.md. No Gemini requests,
Azure, email or Git writes. Hosted migration, free-tier confirmation, project-env
sync (Windows API executable lock), live pilot and user acceptance remain pending.

Final Phase 04 local evidence: build passed; full Biome check passes with 17 CSS
specificity warnings after safe formatting fixes. Gitleaks: 175 files, no leaks.
Isolated metadata-only OSV audit: 89 locked public packages, no known advisories
returned (lock fingerprint saved); no unverified telemetry sent by that audit.
Hosted setup, runtime sync, live pilot and user acceptance remain pending.

Final targeted additions verified cached embedding reuse and secret blocking make
zero model calls, and empty logout responses do not break synthetic-session
cleanup. Full suite now 88 passed/one native PostgreSQL test skipped. Launchers
also strip inherited tracing hooks/credentials and disable optional SDK tracing
for their child application processes. Telemetry origin was not conclusively
attributed; no claim that a specific dependency caused it.


Phase 04 hosted setup reported PASS after successful user-run locked sync; user
started all three runtimes. User screenshot showed the expected payment-cause
quote and citation; user confirmed the evidence drawer and weather abstention
both correct. Added a resumable synthetic-only live validation runner for the
remaining isolation/deletion/usage checks and existing ten-case retrieval pilot.
Runner tests: full socket-denied suite 94 passed/one skipped. Hosted runner/pilot
results remain pending. No agent AI requests or Git writes.


User-run controlled validation completed successfully. Read both raw JSON reports
and verified dataset fingerprint and every recorded ranking metric. Relevant
source first in 8/8 answerable cases; all five files were returned, yielding
22.5% mean source precision (not the specification's chunk-level target).
The run recorded 15 embedding reservations, no generation reservations, and
unknown actual token counts. Hosted isolation/deletion/usage and session cleanup
checks passed. Five fixture sources were soft-deleted, originals queued for
cleanup, two small synthetic workspaces remain. See
evaluation/reports/PHASE_04_PILOT_REVIEW.md for metrics and limits. Functional
baseline is ready for user acceptance with documented quality constraints;
no overall production-quality pass or physical original purge is claimed.
Hosted CI and manual Git checkpoint remain pending; Phase 05 is unstarted.


Phase 04 baseline accepted by user on 16 December 2026 after reviewing live
isolation/deletion/usage results, ranking metrics and 22.5% source-precision
limitation. Ready for manual Git checkpoint after final checks; hosted CI and
merge remain pending. Broader quality targets unproven; Phase 05 unstarted.


## Phase 04 CI follow-up - 16 December 2026

User checkpoint db1b7b8 reached hosted CI. Lint, formatting, types and 94 tests
passed; the native PostgreSQL contract failed before executing phase04_rag.sql:
psycopg interpreted its literal LIKE percent sign as a parameter marker because
SQLAlchemy supplied an empty parameter mapping. Static repository SQL fixtures
now use per-call no_parameters=True, preserving their exact SQL and assertions.
A local regression forces the no-parameters driver path and verifies literal
percent and modulo handling. Production bound queries, migrations and policies
are unchanged. Native hosted CI rerun remains required before merge. No AI calls
or automatic Git writes were made for this fix.

## Phase 05 - Hybrid RAG prepared

- Migration 0007 adds FTS, exact identifiers and live ACL-filtered retrieval.
- RRF k=60 combines lexical/vector ranks; bounded neighboring context,
  overlap-aware prompts, hash deduplication and canonical evidence checks.
- Chat adds document/type/upload-date scope and model-free Search documents.
  Never-indexed neighbor text cannot be sent for AI generation.
- Socket-denied backend suite: 125 passed, one native PostgreSQL check skipped;
  isolated migrations 0002-0007 and Phase 02-05 SQL contracts passed.
- Existing dependency locks, provider caps and Phase 04 data/results unchanged.
- Setup and safe resumable paired-comparison scripts prepared; actual hosted
  outcomes and manual browser review pending. No staging/commit/push performed.
- Frontend strict types, ten boundary tests and production webpack build passed.
  Git-visible snapshot secret scan: 193 files, no leaks. Biome has no errors;
  CSS specificity warnings retained. Normal Next cleanup configuration restored.

- 18 December browser feedback: successful ADR-017 result shown in user workspace.
  Corrected composer draft clearing/recovery and isolated results scrolling;
  updated browser recheck pending. No model requests or database changes.

- 18 December acceptance: both saved live reports complete; 15 embedding
  reservations, zero fixture generation, session cleanup confirmed. Eight positive
  cases retain MRR/NDCG 1.0; source precision 0.225 -> 0.325 solely from exact-ID
  narrowing. General semantic/negative-answer quality and full UI review unproven.
  User accepts scoped functionality; manual Git checkpoint and hosted CI pending.

## Phase 06 - canonical graph prepared

- Read approved Phase 06 roadmap and graph/security baseline. PostgreSQL owns
  evidence-backed facts, exact/source-scoped IDs and human review/audit records.
- Added explicitly consented, fenced generation jobs and conservative background
  allowance within existing caps; no automatic extraction from every upload.
- Added atomic versioned outbox, metadata-only reified Neo4j projection, monotonic
  stale/duplicate handling, tombstones and rebuild without model calls.
- Added source extraction controls and textual graph review/evidence UI; immersive
  graph exploration and GraphRAG retrieval remain Phase 07.
- Socket-denied tests: 143 passed, one native PostgreSQL check skipped. Isolated
  migrations 0002-0008 and Phase 02-06 contracts passed. Strict source types and
  production web build passed. No live graph/extraction result inferred from mocks.
- Dependency lock adds only neo4j 6.4.1 and pytz 2026.6. Actual hosted setup/live
  results, broader resolution quality, manual acceptance and Git checkpoint pending.

- User-run Phase 06 setup: PostgreSQL migration committed; Aura constraints
  remain unconfirmed after ServiceUnavailable. Added read-only staged Aura
  diagnosis; local URI/home-database selection match prior confirmed settings.
  Underlying service/network failure remains undiagnosed; runtimes stay stopped.

- Follow-up Aura diagnostic: DNS/TCP passed, routed graph access still blocked.
  Added explicit same-host, verified-TLS direct read-only diagnostic to distinguish
  routing from underlying connectivity. Runtime transport and .env unchanged;
  no new hosted/model requests by the agent. Actual fix awaits diagnostic result.

- User direct TLS/home-database diagnostic passed graph/schema reads. Added an
  explicit typed transport selection and configured direct mode locally for the
  worker/setup/live runner. Saved URI/credentials and verified TLS unchanged; no
  automatic fallback. Added Aura-only schema setup to skip completed PostgreSQL
  work. Actual schema writes and full live projection/rebuild remain pending.

- User live runner reached projection checking and blocked. Added fixture-scoped
  metadata/query diagnostics and rollback-only execution; no extra model calls or
  queue updates. Actual cause remains unconfirmed. Runner now distinguishes empty
  positive extraction from projection failure instead of conflating them.

- Projection diagnostic output: one successful extraction attempt, seven facts,
  four successful/three failed outbox entries. Current lock/write plans and all
  rollback-only fixture writes passed over direct TLS. Earlier error cause still
  unknown. Added owner/source-scoped failed-entry recovery and safe worker fault
  categories; no re-extraction or model calls required. Recovery outcome pending.

- 19 December: recurring worker database-selection rejection prompted an atomic
  snapshot/client lifecycle revision. One reused pool, fresh per-write sessions,
  one version-guarded query, explicit result consumption and disabled automatic
  retries. Recovery now verifies the new query plan before resetting fixture
  failures. No re-extraction or schema changes; native confirmation pending.

- Latest atomic projection recovery checks: 156 backend tests passed, one native PostgreSQL check skipped; Ruff and strict mypy (20 source files) passed. Hosted replay remains pending.

- Native HTTPS graph/constraint reads passed using saved credentials. Added and selected explicit HTTPS Query API transport, preserving canonical data, extraction, TLS, revision fences and caps. Local worker/HTTP validation passed; native write/rebuild/cleanup recovery still pending. No new dependencies or AI calls.

- 19 December: completed native Phase 06 report confirms all eleven checks and session cleanup. One synthetic example recovered 3/3 expected relationships with 3 predictions (single-case precision/recall 1.0). Saved extraction reused; source soft-deleted, graph tombstones verified, original cleanup still queued. Browser acceptance and hosted CI remain pending; no automatic Git staging.

- User browser screenshots confirm extracted facts and human VERIFIED status; the review projection was queued in the captured instant. User confirms facts disappear on document deletion. Phase 06 scoped functional checkpoint is ready for manual staging, with hosted CI/audit gates before merge.

- Hosted Phase 06 foundation CI failed native extraction reservation because Phase 04 quota/cooldown fixture state leaked into Phase 06. Reproduced with a shared SQL transaction; isolated each contract with rollback-only savepoints without changing production quotas. Ordered SQL contracts now pass in embedded PostgreSQL; 185 local backend tests pass, one native check skipped. Hosted rerun required.

- Phase 07: prepared bounded authorized graph reads, graph/Hybrid context fusion, lazy 2D/3D explorer with evidence/filters/focus/expansion and motion/list controls, forward migration 0009, and a zero-generation three-case shared-vector comparison. Native gates remain pending.


## Phase 08 implementation checkpoint

- Prepared migration 0010 for private per-user/workspace conversations, identifier-only
  checkpoints and feedback. Direct raw-history grants are denied; historical source
  evidence is resolved/redacted inside the authenticated SQL function.
- Added bounded LangGraph retrieval/evaluation/refinement/validation, contextual
  follow-ups, optional 3â€“5 subquestion planning and at most one answer-generation call.
- Added validated SSE progress/results, duplicate admission, cancellation, safe
  resume, explicit regeneration, private attachments via Knowledge and reviewed
  manual contribution. No automatic organizational memory publishing.
- Native model-free validation and browser acceptance remain pending. Release 1 is
  a review gate, not an automatic deployment or claim of improved answer quality.

- Final local Phase 08 checks: 220 backend tests passed, one native PostgreSQL skip; 17 frontend tests passed; strict types, lint and production build passed. Embedded PostgreSQL migrations/contracts passed; secret scan found no leaks. Native migration/runtime/browser checks remain pending. No live model calls by the agent.

- User native Phase 08 migration and model-free runtime check passed, including private-history isolation, duplicate admission, SSE, persistence, feedback and scoped cleanup. Dedicated workspace had zero AI reservations. Browser review remains pending.

- User-requested assistant UI revision: centered welcome/input, private history drawer, compact isolated composer, attachment/filter dialog and collapsed advanced options. Explicit consent remains unchecked. Frontend tests/types and static initial rendering passed; revised visual acceptance pending. No further model requests or schema changes.

- Post-review turn controls repaired: rename dismissal, newest-turn scrolling, visible feedback acknowledgement, neutral regeneration draft and themed delete confirmation. User read-only diagnostic confirmed the second ask was quota_paused, not an observed context-resolution failure. New fallback notices distinguish document matches from AI answers; no additional model request or quota increase. Frontend regression suite: 20 passed; updated browser acceptance pending.

- User accepted the corrected Phase 08 functional/browser checkpoint on 20 December 2026. Ready for manual staging/commit/push and PR, with hosted CI/audit required before merge. The quota-paused live follow-up remains an explicit evaluation limitation; no further AI request is claimed.
