# Phase 01 engineering foundation review

Closeout: user merged PR #2 on 14 December 2026 at 75e080f. Corrected PR run
49351812612 and main run 49352105598 both succeeded. The pending entries below
describe the earlier review chronology and are superseded by this closeout.

Status: user confirmed all requested browser checks matched expectations on
14 December 2026 and authorized the Git checkpoint. Manual staging/commit/push
and successful hosted foundation checks remain pending. Phase 02 has not started.

## Delivered

- Independent Next.js web app, FastAPI API and lightweight idle Python worker in
  the approved monorepo. App-specific dependency locks and documented local runs.
- Explicit validated settings, exact CORS origins, server-generated request IDs,
  sanitized error envelopes, liveness and configuration/startup readiness.
- Single Alembic migration authority with one empty baseline. No application
  tables invented and no remote schema changes. PostgreSQL remains canonical.
- Strict backend/frontend checks, security lint rules, dependency audit gates,
  redacted secret scans and a bounded read-only GitHub Actions workflow.
- Minimal truthful dark landing page. The approved Phase 02 app shell, Inter
  typography, authentication and later product features remain in their phases.

## Observed local results

| Check | Result |
| --- | --- |
| Backend package | Native uv_build installation succeeded; committed uv lock, 38 resolved packages including local project |
| Backend tests | 12 passed in 1.70 seconds, no warnings |
| Ruff lint/security and formatting | Passed; 12 Python files formatted |
| Strict mypy | Passed, 7 application source files |
| Installed worker | --check passed; separate idle process started and was stopped |
| Alembic | One head; offline PostgreSQL SQL and isolated upgrade/repeat/downgrade tests passed |
| API process | Independent installed entry point served live/ready HTTP 200 at 127.0.0.1:8001 |
| Frontend install | Standalone locked dependency install succeeded; no workspace junction required |
| Frontend lint/types | Biome and Next typegen plus strict tsc passed |
| Production build | Webpack compile, TypeScript, static prerender and traces completed |
| Served frontend | HTTP 200, Engram title and foundation content, nosniff and DENY headers verified |
| npm audit | 0 reported vulnerabilities, including after Biome installation |
| pip-audit 2.10.1 | No known vulnerabilities reported for exported backend dependencies |
| Gitleaks 8.30.1 | 9 Git commits and 84 Git-visible working files scanned; no leaks found |

Scans are point-in-time observations, not a guarantee of no vulnerabilities.
The final working-file scan included implementation, CI and review documentation.

## Environment limits and remaining gates

Node 24.15.0 and Python 3.13.5 were used for agent checks. Windows sandbox
restrictions blocked default tool-cache writes, workspace symlinks and automatic
creation of some Next output folders. Task-specific Temp caches and standalone
per-app dependencies resolved installs. The successful build used precreated
output folders and temporarily disabled output cleanup; the original config was
restored immediately. Normal clean-checkout build behavior is still to be
confirmed by hosted CI. No type checks, security rules or compilation errors
were suppressed.

Port 8000 and several frontend ports were unavailable. Existing processes were
left running. The review processes use API 8001 and web 58240. Ports are local
review choices, not architecture changes.

The empty migration is not production schema validation. Readiness does not
check PostgreSQL, Neo4j or Gemini because this phase initializes none of them.
The worker does not poll/process jobs. No cloud calls, paid usage, Azure resources,
real data, remote migrations, deployments or Git writes occurred in this phase.
Phase 00 operating constraints still apply.

CI is configured for PRs/main/manual dispatch with read-only permissions, no
provider secrets, no schedules and limited job time. First hosted run 49350939243
passed the secrets job but failed during Python setup: ubuntu-latest selected
Ubuntu 26.04, which has no official Python 3.13.5 artifact. No application checks
ran. Verified the official actions/python-versions manifest lists Linux x64
22.04/24.04 for 3.13.5 and pinned the foundation runner to ubuntu-24.04 without
changing Python or dependency versions. Manual fix commit/push and hosted rerun
remain pending; a local pass is not a hosted CI pass.

## Manual browser review

1. Open http://127.0.0.1:58240 and check the Engram title, dark foundation page,
   readable text and layout at desktop and narrow mobile widths. There are no
   sign-in/chat controls to test in this scaffold.
2. Open http://127.0.0.1:8001/health/live and /health/ready. Expect alive and ready
   JSON respectively. Readiness currently lists configuration only.
3. Open http://127.0.0.1:8001/docs and exercise the two health GET routes. Open an
   unknown path and confirm the generic error envelope and request_id.
4. Inspect the Git diff and manually stage/commit/push the reviewed milestone.
   Review hosted checks in the PR before merging. Record acceptance before Phase 02.

See LOCAL_DEVELOPMENT.md and ADR 0001 for setup, boundaries and rationale.
