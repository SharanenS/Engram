# Phase 06: canonical knowledge graph

Status: implementation and controlled hosted validation passed on 19 December 2026.
Phase 05 merged at 29221f0. Scoped browser extraction/review/deletion checks are
confirmed; ready for the user Git checkpoint. Hosted CI/dependency audit must pass before merge.
The master specification remains unchanged. No automatic Git writes.

## Implemented

- Canonical PostgreSQL entities and evidence-backed facts, controlled schema,
  conservative exact/source-scoped resolution, UNREVIEWED origin and human review.
- Model/schema-tagged explicit extraction jobs, privacy/consent gates, leases,
  bounded retries, quota pauses and a narrow extension of existing AI budgets.
- Atomic versioned outbox, metadata-only Neo4j projection, idempotent/stale-event
  guards, rejection/deletion tombstones and canonical rebuild without AI calls.
- Per-document extraction controls and an authorized textual graph review page.
  Interactive Second Brain/GraphRAG remain Phase 07; chat behavior is unchanged.

See [ADR 0006](../decisions/0006-canonical-knowledge-graph.md) for boundaries,
privileges, resolution limits and the reified Neo4j representation.

## Local evidence

- Network-denied backend suite: 183 passed, one native PostgreSQL check skipped (latest HTTPS transport).
- Exact migrations 0002-0008 and all Phase 02-06 SQL contracts passed in isolated
  PostgreSQL/WASM with pgvector. Native PostgreSQL remains a hosted CI gate.
- Strict source mypy passed; backend Ruff passed. Frontend strict types and
  production webpack build and ten frontend boundary tests passed. Secret scan of the Git-visible
  snapshot found no leaks.
- Lock added only neo4j 6.4.1 and pytz 2026.6, previously used in isolated Phase 00
  validation; 92 resolved packages including the editable app. No frontend deps.
- No live Gemini, Neo4j application writes or Supabase migration by the agent.
  Offline tests do not establish real Aura transaction behavior or extraction
  semantic quality. User-side controlled live validation has now passed; browser acceptance remains pending.

The agent synchronized the normal backend environment and prepared the ignored
local extraction/projection flags for this review. Existing credentials were
preserved; no model or hosted setup request was made. The dependency sync and
.env instructions below remain useful for a fresh checkout, but do not need
repeating in the already-prepared current workspace.

## One-time setup: keep all three runtimes stopped

From the repository root in normal PowerShell:

```powershell
.\.venv\Scripts\uv.exe sync --project apps/backend --locked --python .\.venv\Scripts\python.exe --no-python-downloads
.\apps\backend\.venv\Scripts\python.exe scripts/development/phase06_setup.py --apply --enable-extraction --neo4j-schema
```

Expected separate PostgreSQL and Neo4j PASS lines; zero Gemini calls. PostgreSQL
and Aura setup are separate commits. If Aura fails after PostgreSQL PASS, PG
remains applied; fix the actual configuration and rerun idempotently. Keep the
existing verified Aura URI/credentials; do not recreate instances or disable TLS.
The helper uses the explicitly selected runtime transport. The tested local path is
HTTPS Query API with the exact Aura database configured; no automatic fallback.
Legacy NEO4J_DATABASE is intentionally not copied.

In ignored root .env, add/update only these settings:

```dotenv
ENGRAM_GRAPH_EXTRACTION_ENABLED=true
ENGRAM_GRAPH_PROJECTION_ENABLED=true
ENGRAM_NEO4J_DATABASE=<exact-database-name-from-Aura>
ENGRAM_NEO4J_TRANSPORT=https
```

Existing GEMINI_API_KEY, Free-tier flags, Supabase worker identity and Aura
NEO4J_URI/USERNAME/PASSWORD remain privately configured. Never paste them in chat.
Neo4j credentials go only to the worker; the web receives no provider secrets.
No budget/model cap is increased. Extraction normally waits after recent chat
and is limited to two background generation reservations per provider Pacific day.

## Start for validation

Three terminals at the repository root, one command each:

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase06.py api
```
```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase06.py web
```
```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase06.py worker
```

The updated frontend production build must already have passed. If it needs
rebuilding later, stop only web, run the same launcher with build, then start web.
Web: http://localhost:58240/app ; API: http://127.0.0.1:8001/health/live .

## Controlled hosted validation

With API and worker running, in a fourth terminal:

```powershell
.\apps\backend\.venv\Scripts\python.exe -I scripts/validation/phase06_live.py --live --confirm-free-tier
```

Normally one generation for one synthetic chunk, no embedding calls. Worker
lease recovery has the existing bounded attempt ceiling; this is not a promise
that an uncertain call is free. The runner does not retry failed extraction.
Recent chat/provider/day limits may pause it; do not repeatedly queue or expand
caps. One fixture workspace/source only; existing synthetic A/B accounts reused.

Checks include current provenance, private member exclusion, controlled extraction
relation counts, metadata-only projection, duplicate replay, stale replay after
human rejection, scoped removal of one derived fact followed by canonical rebuild,
and deletion/tombstone behavior. No normal graph/source is deliberately removed.
Source cleanup is soft deletion plus worker original cleanup; metadata tombstones
and one empty synthetic workspace remain. Session logout must complete before
the report is marked complete. Ignored tmp/phase06_live_state.json enables safe
resumption, including after source deletion; do not delete it or run in parallel.
Review the actual evaluation/reports/phase06_live_validation.json before claiming
these gates passed. One synthetic case is not a general extraction benchmark.

## Manual browser review after live validation

1. Use your own test workspace. Upload docs/examples/phase06-graph.txt in Knowledge
   and wait for Parsed. The validation fixture is intentionally deleted by cleanup.
2. Open that document, find Knowledge extraction, approve its separate consent
   and click Extract knowledge once. Wait for success or visible quota pause.
   This manual example can consume the second background generation allowance;
   if already used, wait for reset rather than requeueing or raising limits.
3. Open Knowledge Graph. Inspect actual entity/relationship cards, source quotes,
   EXTRACTED origin, UNREVIEWED review state and actual projection status.
   This phase intentionally shows textual records; 3D/2D follows in Phase 07.
4. Open source context and check exact evidence. Submit one evidence-based review
   with a reason; confirm VERIFIED or REJECTED status updates and projection settles.
   Review is your explicit action; AI never marks its own output human verified.
5. Another member must not see private source facts. Share/private and member
   removal must affect subsequent reads. Source replacement hides old-version
   facts; source deletion removes them immediately and queues projection cleanup.
6. Existing keyword/hybrid chat, upload/versioning and workspace switching must
   still work. Avoid extra AI questions merely to repeat the prior phase's checks.

Record actual outcomes before acceptance/staging. Hosted CI must pass before
merge. User performs staging, commits, pushes and merge; PR text stays 3-5 lines.

## Breaks and shutdown

All services can stay off during preparation and between sessions. Keep API and
worker running for parsing/extraction/projection/live validation; web is needed
for browser review. Close all three with Ctrl+C when resting. Durable jobs resume
after worker restart/lease recovery; an already-sent model call can still count.
An incomplete projection does not make Hybrid RAG unavailable. Do not delete
cloud resources or reapply successful migrations just because the laptop rested.
For failed projection recovery, the trusted setup helper --apply --rebuild queues
all retained desired snapshots/tombstones without AI; use deliberately with
services stopped, then restart the worker. This does not clear the Neo4j database.


Dependency advisory note: the exact-version OSV metadata lookup for the two new
packages was blocked by socket permissions (WinError 10013). No advisory result
was obtained and no retry/workaround was used. See PHASE_06_DEPENDENCY_AUDIT.json;
the full dependency audit remains a required hosted CI gate before merge.


## Hosted setup observation and safe diagnosis

User-run setup committed PostgreSQL migration 0008, then Aura schema setup failed
with ServiceUnavailable. Aura constraints are unconfirmed; do not treat all
setup as failed or repeatedly rerun database migration. Local inspection confirms
the URI still matches the previously confirmed instance and uses server-selected
home database. The underlying service/network cause is not yet established.

Run this read-only diagnostic in the user's terminal, with services stopped:

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/development/phase06_setup.py --diagnose-neo4j
```

It skips PostgreSQL and schema writes, checks DNS/TCP, then actual graph and schema
metadata reads over the same verified routed writer connection. Only fixed error
categories/stages are emitted, never provider messages or credentials. No Gemini
requests, paid fallback, transport downgrade or application retries. Use its
actual result to choose the fix; do not infer authentication failure from the
ServiceUnavailable class alone.


Subsequent user diagnostic: DNS and TCP now pass; routed graph access still fails
with routing-service-unavailable classification. TLS/authentication are not yet
independently confirmed. To distinguish routing from same-host verified TLS,
use the explicitly selected read-only direct diagnostic:

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/development/phase06_setup.py --diagnose-neo4j --direct-diagnostic
```

This tests bolt+s on the exact same Aura host, without editing .env, changing
runtime transport, disabling certificate checks or making writes/model requests.
It is not an automatic application fallback or a completed projection gate.
Choose the actual repair from the observed result instead of repeating setup.


## Local repair selected from actual transport comparison

User-run direct verified-TLS diagnostic passed actual graph and schema reads.
The routed path failed in the preceding check. The local ignored configuration
now explicitly selects ENGRAM_NEO4J_TRANSPORT=direct; the default example remains
routed. Saved URI/credentials and certificate verification are unchanged. No
automatic fallback, database migration change or model call is involved. Setup,
worker and live runner all read this same worker-only setting. Direct mode does
not offer driver routing/failover. This observation supersedes earlier notes that
runtime transport had not yet changed; schema/write capability remains pending.

With API, web and worker still stopped, apply only the remaining Aura constraints:

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/development/phase06_setup.py --neo4j-schema-only
```

This explicit action skips PostgreSQL entirely and makes no Gemini calls. Each
CREATE CONSTRAINT IF NOT EXISTS is idempotent. Wait for PASS before starting the
three runtimes and controlled live validation described above.


## Projection validation blocker

User-run fixture was queued and reached projection checking, then stopped with
Projection incomplete. Saved fixture IDs and queued marker are retained. The
original worker error was intentionally generic; actual failing query/operation
has not yet been established. Added a diagnostic scoped to exactly that saved
workspace/source. PostgreSQL uses an explicit read-only transaction; Neo4j query
plans are inspected and optional fixture snapshots execute only inside rollback.
No extraction, queue update, model request or committed graph change occurs.
Stop only the worker first; API/web can stay running:

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/validation/phase06_projection_diagnostic.py --diagnose --exercise-rollback
```

Output includes canonical counts, extraction/outbox states, transport, constraint
visibility and safe failure code/fixed-query position. Source text, credentials,
event IDs and provider messages are not printed. It also distinguishes a valid
empty extraction from an actual projection failure. Preserve state and do not
queue another model request while diagnosing the already-saved result.


## Observed projection state and targeted recovery

User diagnostic confirmed extraction success in one attempt, seven canonical
facts, four successful projection entries and three failed entries. Required
constraints are visible over direct TLS. Both fixed queries compile, and all
fixture snapshots execute successfully inside the rollback test. No persistent
changes or extra model requests were made by that diagnostic. The earlier
failures' exact cause remains unconfirmed; current queries/data are not showing
that failure. Failed outbox entries require explicit recovery rather than another
extraction or whole-workspace rebuild.

With only the worker stopped, recover the saved fixture's failed entries:

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/validation/phase06_projection_diagnostic.py --requeue-failed
```

The helper verifies workspace name/owner and source name/creator, then resets only
failed entries for that exact workspace/source (at most 100). Successful/running
entries and extraction jobs remain unchanged. Revisions advance to fence old
snapshots; each requeued entry again has at most three worker attempts. No model
call, Neo4j write or canonical fact update is made by recovery. Restart only the
worker, then resume the same live validation command with state intact; successful
extraction is not requeued. Worker now prints sanitized failure categories if a
future projection attempt fails, retaining bounded outbox recovery.


## Runtime update after recurring database-selection failure - 19 December 2026

A worker retry logged database-selection rejection. The generic GQL syntax wording
had also triggered an overly broad query-error category; classification now uses
specific statement error codes rather than treating that wording as syntax proof.
The earlier rollback diagnostic proved that the saved payloads and original
queries can execute; it did not identify the intermittent provider-side cause.

Worker projection now reuses a driver/pool, separates metadata and write sessions,
and performs each version-guarded snapshot in one atomic implicit transaction.
Results are consumed before outbox acknowledgement; automatic retries are
explicitly disabled. The live validator uses the same projection client. No
canonical SQL migration or re-extraction is required. The recovery command below
first compiles the atomic query using EXPLAIN; a failed preflight leaves queues
unchanged. With only the worker stopped:

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/validation/phase06_projection_diagnostic.py --requeue-failed
```

Then restart the worker and resume the existing phase06_live.py command. Successful
extraction remains saved. Actual live success after this change is pending; do
not infer it from unit tests or the earlier rollback test.

### Recovery preflight blocked - 19 December 2026

User recovery stopped with a sanitized ClientError before its plan-success or queue-commit output. The previous outer handler omitted the safe code. It now prints the existing allowlisted error code/category and query position. Added --check-plan to scope-check the saved fixture and EXPLAIN the atomic query without updating queues or invoking Gemini. Hosted failure classification remains pending; keep the worker stopped.

### Database-selection evidence pending

User --check-plan succeeded, but the next --requeue-failed attempt reported Neo.ClientError.Database.DatabaseNotFound before plan-success/queue-commit output. Both flags share the same configuration and preflight path; no flag-specific database selection was found. Added --database-selection: at most four read-only queries in a shared pool compare home MATCH, accessible database metadata, explicit MATCH and explicit constraint access. Names printed are server-reported database identifiers only; credentials/provider messages remain suppressed. No configuration or projection change is inferred from intermittent success. Worker remains stopped pending this evidence.

### Native database-selection comparison result

User comparison: direct transport, no explicit database configured. Home MATCH failed DatabaseNotFound; SHOW DATABASES succeeded and reported online standard home database 7a0b82d2; explicit MATCH and SHOW CONSTRAINTS against that same name both failed DatabaseNotFound. This rules out a simple configured-name mismatch for this observation, but does not establish provider versus client/endpoint cause. Stop worker and preserve canonical facts/outbox; next compare a read-only MATCH through the official Aura Query console. No migration, credential, transport or database-name changes made on this evidence. Official Aura guidance says pause/resume is not a troubleshooting restart; Free cannot be manually paused.

### Aura Query read succeeded

User reported global EngramFact count 6 in Aura Query; screenshot shows Neo4j/5.27-aura and a production-orch server address. This proves that console session can read graph data, not that the saved fixture has all seven facts or that the Python connection path works. Local configuration inspected without printing secrets: saved URI matches 7a0b82d2.databases.neo4j.io, no URI query string, username matches instance ID, explicit runtime database empty, direct mode. Installed Python driver preserves the original hostname for TLS SNI; no missing-SNI defect established. Requested console connection method/database/username for comparison; no settings or worker changes made.

### Console connection confirmed

User screenshot confirms connected protocol neo4j+s, URI 7a0b82d2.databases.neo4j.io, database 7a0b82d2, with Aura-account authentication in Query. The console is not using the temporary direct mode. Runtime ignored configuration aligned to routed transport and explicit confirmed database; original URI and credentials preserved. This returns to the official routed connection shape but does not prove password-authenticated routing works; earlier routed failures remain material. Next read-only diagnostic must pass before queue recovery/worker restart. No graph or PostgreSQL changes or AI calls made.

### Routed confirmation still blocked; isolated HTTPS probe

User routed neo4j+s read with explicit confirmed database failed routing service unavailable after DNS/TCP passed. No queue recovery was performed. Added --https-diagnostic to phase06_projection_diagnostic.py: maximum two fixed read-only Neo4j Query API v2 requests to the same exact Aura host/database using saved database Basic credentials, verified TLS, no redirects/environment proxies, bounded 64 KiB responses and sanitized status/results. No transport fallback, new dependency, runtime settings change, model calls or graph writes. Hosted HTTPS outcome pending. Official references: https://neo4j.com/docs/query-api/current/query/ and https://neo4j.com/docs/query-api/current/authentication-authorization/ .

## HTTPS recovery selected after successful native probe

User HTTPS probe passed two HTTP 202 responses: global graph fact count six; required constraints count two. The same saved database credentials, exact host and explicit database worked over HTTPS. Added explicit HTTPS Query API transport and selected it in ignored local configuration; no automatic fallback. Canonical facts, extraction state, schemas, original URI/credentials and model caps are preserved. Native mutation success remains pending.

With worker stopped, run phase06_projection_diagnostic.py --requeue-failed. Its preflight now uses the selected HTTPS client to EXPLAIN the fixed atomic query, then resets only failed saved-fixture entries. If it passes, restart worker via run_phase06.py worker and resume phase06_live.py --live --confirm-free-tier. Existing extraction is reused. Keep API and worker running until completion; web is needed for manual review. Do not run the legacy Bolt-only --exercise-rollback with HTTPS. All services can close between sessions; do not delete the saved run.

Latest local HTTPS transport verification: 183 backend tests passed, one native PostgreSQL integration check skipped; Ruff passed and strict mypy passed across 21 source files. Updated validation scripts parsed successfully. Hosted HTTPS snapshot writes and full live recovery remain pending.

## Controlled hosted result - 19 December 2026

Saved report evaluation/reports/phase06_live_validation.json is complete and confirms session cleanup. Eleven recorded checks passed over explicitly selected HTTPS: evidence/version/origin retention, private member exclusion, metadata-only projection, idempotent duplicate replay, stale replay after human rejection, canonical rebuild, immediate deletion access denial, applied tombstones and no resurrection from an old event. One previously failed projection entry was requeued after an HTTPS query-plan preflight; no re-extraction was requested.

The annotated synthetic example recovered all three expected relationships, with three predicted relationships: exact precision 1.0 and recall 1.0 for this single known example. This is not a general quality benchmark. Earlier native diagnostics observed extraction success with one attempt and seven canonical facts. The report usage array is empty; it is not evidence of zero provider usage or independently verified token accounting.

Fixture source was soft-deleted, test sessions closed, and projection tombstones verified. Original-object cleanup remains queued, not independently confirmed complete. One empty synthetic workspace and metadata tombstones remain intentionally. Earlier pending/failure observations are chronological; this completed result supersedes the live-projection blocker, not the unresolved Bolt root cause. Manual browser review and hosted CI/dependency audit are still required before merge. Do not rerun the completed live fixture for another extraction.

## Browser observations and checkpoint readiness - 19 December 2026

User screenshots show phase06-graph.txt facts in the normal workspace, exact synthetic source quotes, EXTRACTED/UNREVIEWED labels and successful initial projection. A subsequent screenshot shows PostgreSQL changed to VERIFIED after human review with a reason; projection is queued at that instant, which is an expected asynchronous state, not a screenshot of settled success. User confirms facts disappear after document deletion. The controlled live run separately proved human-rejection projection, ordering, rebuild and deletion tombstones over HTTPS. No additional model experiment is required for the checkpoint.

Local final backend checks: 183 tests passed, one native PostgreSQL integration check skipped; Ruff lint and formatting (45 files), strict mypy (21 source files) passed. Frontend build/types/boundary checks passed earlier with no subsequent frontend implementation changes. Scope remains Phase 06 canonical graph; interactive exploration is Phase 07. Ready for manual staging/PR; hosted CI, native PostgreSQL contract and dependency audit remain merge gates. Original storage cleanup was queued in the fixture report and is not independently confirmed complete. Keep worker running briefly for outstanding projection/deletion jobs; services may be stopped between sessions. Git index has not been changed by the agent.

## Hosted CI fixture-isolation fix - 19 December 2026

First hosted foundation run reached native PostgreSQL and failed the Phase 06 SQL contract at Extraction reservation failed (183 other tests passed). The Phase 04 contract intentionally creates a recent chat reservation and model quota cooldown; native CI was running Phase 03-06 contracts in one outer transaction, so those global fixture changes contaminated graph extraction. This is intended budget enforcement, not evidence that production caps should be weakened.

Reproduced the exact reservation failure using the same ordered contracts in a shared embedded PostgreSQL transaction. Each static SQL contract now runs inside a savepoint that rolls back on success or failure, preserving the migrated baseline and outer cleanup. All contract assertions still run; no SQL migration, runtime policy, security rule or live data changed. Added success/failure tests proving fixture changes are removed while baseline data remains. With isolation all Phase 02-06 SQL contracts pass in the shared embedded transaction. Earlier local SQL probes used separate transactions and therefore missed the native harness interaction.

Updated local verification: 185 tests passed, one native PostgreSQL check skipped; Ruff passed. Native PostgreSQL, dependency audit and later hosted frontend checks still need the next CI run. Previous live and browser validation remain applicable; no additional Gemini or cloud operations are required.
