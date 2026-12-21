# Phase 00 version matrix

Phase 02 extension (15 December 2026): application base versions remain pinned.
Added Supabase SSR 0.12.7/client 2.120.0, Tailwind/PostCSS 4.3.5, Lucide 1.91.0,
Zod 4.6.7, React Hook Form 7.93.0 and self-hosted fonts. Exact/transitive versions
are in apps/web/package-lock.json. Backend HTTPX2 2.18.1 moved into runtime with
SOCKS transport support; apps/backend/uv.lock is authoritative. See ADR 0002 for
the guarded auth-js declaration repair and PHASE_02_REVIEW.md for scoped checks.

Baseline: Engram Master Project Specification v1.0. Observed 14 December 2026.
These are experiment versions, not final Phase 01 dependency selections.

## Python experiment

Windows, CPython 3.13.5, isolated `scripts/validation/framework_backend/.venv`.
User-run hashed wheel resolution/install: 111 packages; full transitive pins and
hashes are in `scripts/validation/framework_backend/requirements.lock.txt`.

| Package | Installed version | Evidence scope |
| --- | --- | --- |
| FastAPI | 0.168.0 | In-process valid request and invalid-input rejection |
| Pydantic | 2.14.4 | Strict request validation |
| SQLAlchemy | 2.1.10 | SQLite binding and PostgreSQL psycopg dialect loading |
| psycopg / psycopg-binary | 3.3.10 / 3.3.10 | Import/dialect availability; prior cloud checks were separate |
| Alembic | 1.20.1 | Local migration context; no application migrations |
| google-genai | 3.9.0 | SDK data types; no SDK inference request |
| llama-index-core | 0.14.26 | Document and TextNode schemas; no retrieval/model execution |
| LangGraph | 1.3.3 | Deterministic single-node bounded workflow |
| Neo4j driver | 6.4.1 | Driver API; earlier live home-database checks separately recorded |
| HTTPX | 0.29.0 | FastAPI in-process test transport |
| Uvicorn | 0.57.0 | Import only; no live ASGI server |
| Ruff | 0.17.7 | Installed/imported; project lint not yet run |
| mypy | 2.4.1 | Installed/imported; project type checks not yet run |
| pytest | 9.2.0 | Installed/imported; this probe is a standalone smoke script |

User-run final smoke: all 7 groups passed in 3.319 seconds. Runtime audit guard
passed DNS/connect/bind denial plus Windows stdlib socketpair allowance.
Installed dependency consistency independently passed:

```powershell
.\.venv\Scripts\uv.exe --no-cache pip check --python .\scripts\validation\framework_backend\.venv\Scripts\python.exe
```

Result: 111 packages checked; all installed packages compatible according to
declared dependency metadata. This is not proof of every runtime integration.
The no-cache flag avoids an agent-environment cache permission failure encountered
on the first check; no dependency changes were needed.

## Frontend experiment: install, typecheck and production build passed

Initial local tool observations: Node.js 24.15.0; npm 11.5.1. User subsequently
reported fnm Node 22.23.4/npm 10.9.9. Subsequent browser evidence is recorded below.

Subsequent frontend install was user-run with fnm Node 22.23.4/npm 10.9.9;
agent commands use system Node 24.15.0. Installed transitive graph packages:
3d-force-graph 1.80.3, three-forcegraph 1.43.7, three-render-objects 1.46.0.
Unmodified declarations failed strict type checks. Temporary version/hash-guarded
type-only patches and positive/negative compile cases now pass strict typecheck
on agent Node 24; Next compilation/TypeScript stage passed, but full build was
blocked by agent filesystem permissions during prerender. User Node 22 full
build and lock refresh were pending at that stage; browser performance untested. See probe
README for patch scope/removal conditions. These are locally patched candidates,
not an upstream compatibility claim or final dependency selection.

Subsequent user rerun passed install/postinstall (patches verified), strict
typecheck and full production Webpack build, including static prerendering.
Audit reported 0 vulnerabilities across 93 packages. Refreshed lock metadata and
versions were independently inspected. Successful build logs do not themselves
print Node version; the previously reported runtime is recorded above. The full
build pass supersedes earlier build/lock blockers. Subsequent browser results and
manual confirmations are recorded below.

| Package | Candidate version |
| --- | --- |
| Next.js | 16.5.1 |
| React / React DOM | 19.3.1 / 19.3.1 |
| TypeScript | 7.0.2 |
| @types/react / @types/react-dom | 19.3.3 / 19.3.0 |
| Three.js / @types/three | 0.187.0 / 0.187.0 |
| react-force-graph-2d | 1.29.3 |
| react-force-graph-3d | 1.29.3 |

Source observations: `FRAMEWORK_INVENTORY.json`, `FRAMEWORK_BACKEND_RESULT.json`
and user-provided terminal output. Subsequent frontend build, raw graph export
and manual confirmations complete the scoped probe evidence. Phase 00 was
accepted with documented constraints on 14 December 2026. Subsequent Phase 01
foundation versions and local checks are recorded in PHASE_01_REVIEW.md and the
application locks; hosted checks and user acceptance remain pending.

Graph throughput update: final raw browser export covers 6 complete runs/62
samples and all five required configurations at 1150x480 CSS px, DPR 2. All
sampled windows exceed 30 FPS; lowest 42.88 FPS. See GRAPH_RENDERING_VALIDATION.md
and GRAPH_PROBE_RESULT.json for measurements and limitations. User confirmed
manual A-D motion, inactive/background lifecycle and text keyboard checks passed.
No full production, WCAG or long-duration memory acceptance is implied.


Phase 03 parser additions: pypdf 7.4.0 (BSD-3-Clause), python-docx 1.2.0 (MIT),
defusedxml 0.7.1 (PSF) and locked lxml 6.2.1 (BSD). Versions resolved from PyPI;
strict app types and parser tests passed. Third-party defusedxml lacks shipped
stubs; only its import boundary is excluded from missing-import diagnostics.
No application type checks, runtime validation or security tests were disabled.


Phase 04 adds llama-index-core 0.14.26 to the backend app lock (90 resolved packages
including the editable app; 89 installed distributions). Gateway uses existing
httpx2 REST rather than an extra SDK. CI PostgreSQL 17 image includes pgvector
0.8.2. No frontend package changes. See Phase 04 review for actual checks.


Phase 05 reuses the accepted Phase 04 dependency locks unchanged. Hybrid retrieval
uses PostgreSQL 17 FTS/GIN and existing Python/React libraries; there are no new
packages or model-space changes. See PHASE_05_REVIEW.md for current check results
and pending hosted gates.


Phase 06 adds Neo4j driver 6.4.1 and its pytz 2026.6 dependency to the app lock
(92 resolved packages including editable app). No other app versions or frontend
packages changed. These versions were used by the earlier isolated Neo4j probes;
actual new canonical projection/live behavior remains a Phase 06 validation gate.

Phase 06 explicit HTTPS transport uses the existing pinned httpx2 2.18.1 and stable Neo4j Query API v2. No added dependency or SDK HTTP preview is used. Native HTTPS reads passed; actual projection/rebuild validation remains pending.

Phase 07 promotes the Phase 00 exact graph versions/overrides and declaration patches into apps/web. Existing app/probe shared package versions matched; native npm ci installed 137 platform-relevant packages. Backend lock is unchanged. Native/UI performance and full hosted advisory audit remain required; successful install is not an audit.


## Phase 08 runtime addition

User native lock/sync resolved 110 packages and installed LangGraph 1.3.3, langgraph-checkpoint 4.4.1 and langchain-core 1.9.5. Exact hashes/transitives remain in apps/backend/uv.lock. This reuses the Phase 00 LangGraph version with newly resolved compatible transitive versions. No frontend dependency additions. LangSmith tracing is disabled; no LangSmith account/service is activated. Hosted dependency advisory audits remain a merge gate.

## Phase 09 authentication dependency

User native locked installation resolved 114 packages: PyJWT 2.15.1 with
cryptography 51.0.1, cffi 2.1.1 and pycparser 3.12. Standard RS256 App JWT signing
uses this established library. No frontend dependency additions, model-space
changes or enabled telemetry service. Installation is not a vulnerability audit;
runtime and hosted advisory gates remain open.

## Phase 10 extension — 20 December 2026

No package or lockfile changes. Existing FastAPI/Pydantic, PostgreSQL, PyJWT and
frontend versions are reused. AI remains on the approved fixed models and caps.
Runtime compatibility is pending clean hosted CI for this phase.
