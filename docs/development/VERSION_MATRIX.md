# Phase 00 version matrix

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

## Frontend candidates: metadata only

Local tool observations: Node.js 24.15.0; npm 11.5.1. Builds and browser rendering
remain untested. Registry peer declarations alone do not establish compatibility.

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
and user-provided terminal output. Next required evidence: isolated frontend
resolution, type check/build, actual 2D/3D rendering at defined workloads, frame
rate/memory observations, reduced motion, inactive pause and textual fallback.
Phase 00 remains incomplete.
