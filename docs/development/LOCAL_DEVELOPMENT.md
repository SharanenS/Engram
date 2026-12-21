# Local development

## Phase 02 local review

Phase 01 merged with successful PR/main CI. See PHASE_02_REVIEW.md for current
checks and limitations. From the root, independently start API and web:

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase02.py api
.\.venv\Scripts\python.exe scripts/development/run_phase02.py web
```

These are separate long-running processes. Open http://localhost:58240; API uses
127.0.0.1:8001. The explicit launcher exports only the public Supabase URL/key,
removing setup secrets from child variables. Stop processes before uv sync on
Windows to avoid locking installed executable entry points.

Email confirmation and exact callbacks were configured/verified. Built-in Auth
email supports organization-team addresses and two messages/hour; no automated
email test was sent. Preserve the allowance for verification/recovery. No external
SMTP provider or paid resource was provisioned.

The migration is already applied at 0002_identity_workspace. Don't rerun
base-to-head offline SQL against an existing version table. Normal Alembic
upgrade uses current history; the setup contract defaults to rollback. CI uses
isolated PostgreSQL fixtures without live-provider keys. The earlier foundation
details below remain relevant, with Phase 02 extensions taking precedence.

The approved specification remains unchanged. Implement within each approved
phase, run commands and fixes autonomously, and hand over for manual browser
review at the phase boundary. Git staging, commits and pushes remain manual.

## Processes and configuration

- apps/web: independent Next.js frontend, default 127.0.0.1:3000.
- apps/backend: shared Python package with separate engram-api and engram-worker
  entry points, API default 127.0.0.1:8000.
- scripts/validation: retained Phase 00 experiments; these are not application
  entry points or an alternative schema-migration authority.

See each app README for setup and run commands. No Docker, cloud deployment,
Gemini calls or infrastructure changes are needed for Phase 01 checks. The worker
is intentionally idle; it is not a durable queue processor yet.

Application configuration is read explicitly from ENGRAM_* process variables.
The repository .env used for privileged Phase 00 validation is not loaded.
The environment example documents safe defaults; copying it does not itself
activate those settings. Never put database owner/service secrets into browser
variables. Credentials stay outside Git, logs and screenshots.

When a local agent sandbox cannot write its default tool cache, point that tool
at a writable task folder under the user's Temp directory. No global cache,
profile, permissions or Node-installation change is necessary. A Windows sandbox
build restriction required precreated output directories and temporarily disabled
Next output cleanup for the observed local production build; the committed
configuration retains normal cleanup. Hosted CI still needs its first run.

## Checks

Backend: locked uv sync; Ruff lint including security rules; Ruff formatting;
strict mypy on application source; pytest including health/error/CORS/config and
single-head Alembic lifecycle tests; installed worker --check. Test assertions
alone are exempt from Ruff S101; application source is not exempt.

Frontend: locked npm ci; Biome source checks; Next typegen plus strict tsc;
production Next webpack build; npm audit. Review audit findings rather than
using force upgrades or type-check suppression to obtain a green result.

Python dependencies: export the uv lock without the local project, then run
pip-audit 2.10.1 with --require-hashes --no-deps --disable-pip on that export.
This reads public advisory metadata; it does not send application data or secrets.
Gitleaks 8.30.1 checks Git history and a copy of Git-visible current files, with
all findings redacted. Ignored credentials/environments are never copied for this
scan. Local scans do not replace future security/tenant-isolation testing.

## Continuous integration

.github/workflows/ci.yml configures backend/frontend checks, dependency audits and
Gitleaks, with read-only repository permissions and no provider credentials.
It runs on PRs to main, pushes to main, or explicit manual dispatch. Feature
pushes alone do not duplicate the PR build; superseded checks are cancelled.
Jobs have time limits and no schedules, deployment, AI calls, PR comments or
artifact uploads. The foundation job pins Ubuntu 24.04 to support the validated
Python 3.13.5 artifact; the first run on Ubuntu 26.04 failed at interpreter setup.
The hosted secret scan passed; foundation checks await the fix checkpoint/rerun.
Do not mark CI as passed based on local checks alone.

## Review and checkpoint

Check the phase review document, open the local web page and API health/docs,
and record user acceptance. Inspect git status/diff, manually stage explicit
application/docs/CI paths, inspect the staged diff, commit and push. Review hosted
checks before merging. Preserve the approved phase acceptance gate before moving
to the next phase. Do not stage dependencies, local secrets or build output.


## Phase 03

Use docs/development/PHASE_03_REVIEW.md for the private bucket and dedicated worker
setup. run_phase03.py accepts api, web, build and worker; --once processes at most
one worker job. Worker credentials stay out of API/web environments. Never run the
isolated phase03_documents.sql test stub against managed Storage metadata.


Phase 04 adds explicit AI activation, embeddings, vector retrieval and cited single-turn
answers. See [Phase 04 review and setup](PHASE_04_REVIEW.md). The gateway defaults off; never pass the Gemini key to the web.


## Phase 05 and service lifecycle

See [Phase 05 review](PHASE_05_REVIEW.md) for one-time migration, three runtime
terminals, model-free manual checks and the capped paired comparison. API and
worker are needed during indexing/live validation; web is needed for browser
review. All can stop with Ctrl+C between sessions and while the laptop rests.
Pending durable jobs resume after worker restart/lease recovery. An already-sent
model request can still count toward quota. Do not delete cloud resources or
reapply migrations just because local terminals were closed.


## Phase 06

See [Phase 06 review](PHASE_06_REVIEW.md) for forward migration 0008, explicit
Aura constraints and worker-only Neo4j configuration. Extraction and projection
default off and require separate runtime flags. The controlled live fixture is
normally one generation and no embeddings. API/worker are needed while jobs run;
all three services can close between sessions. Interactive graph UI is Phase 07.

Neo4j projection supports explicit routed, direct or https transports with verified TLS and no automatic fallback. HTTPS Query API requires the exact database name; keep the original neo4j+s URI and set only ENGRAM_NEO4J_TRANSPORT=https. See the latest Phase 06 recovery section before restarting a blocked fixture.

## Phase 07

See [Phase 07 review](PHASE_07_REVIEW.md) for migration 0009, opt-in server-side graph-read credentials, the shared-vector paired pilot and Second Brain browser/performance checks. API/worker are needed for native validation; all services can close between sessions. No additional extraction/generation is needed by the comparison.


## Phase 08 private conversations

See [PHASE_08_REVIEW.md](PHASE_08_REVIEW.md) for migration 0010, model-free native checks, private history/attachments, safe resume and browser review. Dependencies are already installed; do not repeat successful setup. Keep services stopped until migration, then use run_phase08.py api/web (worker only for document jobs). All services may stop between sessions; sent model requests cannot be assumed cancelled.

## Phase 09 GitHub runtime

Follow [PHASE_09_REVIEW.md](PHASE_09_REVIEW.md) before native setup. The wrapper
`scripts/development/run_phase09.py api|web|worker` disables AI by default. All
three services are needed during ingestion review. Stop all between sessions;
GitHub evidence becomes unavailable when its five-minute provider check expires.
Do not expose a public webhook endpoint until its exact forwarding and App secret
are deliberately configured. Tokens and private keys belong only in ignored
configuration. After the accepted checkpoint, deactivate the temporary webhook
and stop the receiver/tunnel. All services can close between sessions; cleanup
jobs are recoverable. Final hosted CI covers runtime follow-up verification.

## Phase 10 prevention

Use [Phase 10 review](PHASE_10_REVIEW.md) after clean hosted CI passes.
`phase10_setup.py --apply --enable` applies only the forward private schema and
server feature switch; it makes no model/GitHub request or AI cap change.
Workspace enablement is separate. `run_phase10.py` defaults to model-free operation.
Existing GitHub installations remain bound to their original workspace.
