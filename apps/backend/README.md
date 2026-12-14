# Engram backend foundation

API and worker are independent entry points sharing
the engram package. No business routes, queue processing, cloud clients, app
schema or production authorization are implemented in this first milestone.

From the repository root in PowerShell, run each command separately and stop on
failure. The root uv executable is the validation tool; installation targets the
new backend project environment, not the root or Phase 00 probe environments.
Use the committed lock; run `uv lock` only when deliberately changing dependencies.

Test transport is httpx2, as required by the installed Starlette TestClient.
Starlette deprecation warnings fail the suite rather than being suppressed.

```powershell
.\.venv\Scripts\uv.exe sync --project apps/backend --locked --python .\.venv\Scripts\python.exe --no-python-downloads
.\.venv\Scripts\uv.exe run --project apps/backend --locked pytest -c apps/backend/pyproject.toml apps/backend/tests
.\.venv\Scripts\uv.exe run --project apps/backend --locked ruff check apps/backend/src apps/backend/tests
.\.venv\Scripts\uv.exe run --project apps/backend --locked mypy --config-file apps/backend/pyproject.toml apps/backend/src
```

After sync, independently start these in separate terminals from the root:

```powershell
.\.venv\Scripts\uv.exe run --project apps/backend --locked engram-api
.\.venv\Scripts\uv.exe run --project apps/backend --locked engram-worker
```

API defaults to 127.0.0.1:8000; local docs at /docs. Ctrl+C stops each process.
Use engram-worker --check to validate configuration and exit without a persistent
worker. The idle worker does not claim, process, acknowledge or retry jobs.

Settings read only ENGRAM_ENVIRONMENT, ENGRAM_HOST, ENGRAM_PORT and
ENGRAM_CORS_ORIGINS from the process environment. No .env file is automatically
loaded, and privileged Phase 00 setup credentials are not runtime configuration.
Production disables docs/OpenAPI and requires HTTPS CORS origins. Browser access
is limited to configured exact origins; CORS is not authentication/authorization.

- GET /health/live: process responds, no external requests.
- GET /health/ready: startup/configuration ready; returns 503 outside lifespan.
  This does not yet check database/provider readiness; add only dependencies the
  application actually initializes in subsequent foundation work.
- Errors use error.code, error.message and error.request_id. User inputs and raw
  exception details are not echoed. Correlation IDs are generated server-side.
  Access logging is disabled to avoid logging arbitrary query strings by default.

One authoritative Alembic history lives in migrations/. The first revision is an
empty foundation marker. Tests cover one head, generated PostgreSQL SQL, and a
local SQLite upgrade/repeat/downgrade. PostgreSQL is the production database;
the local test does not establish Supabase integration or production migration
permissions. No remote migration has been applied.

From apps/backend after sync, inspect migration history or SQL without credentials:

```powershell
.\.venv\Scripts\alembic.exe heads
.\.venv\Scripts\alembic.exe upgrade head --sql
```

Online migrations require explicit ENGRAM_MIGRATION_DATABASE_URL with
postgresql+psycopg, sslmode=verify-full and trusted certificate configuration.
Never reuse application runtime credentials with schema-owner privileges. Do not
run online upgrade/downgrade against Supabase as part of a local smoke check.

See ../../docs/development/LOCAL_DEVELOPMENT.md for the full local workflow and
../../docs/development/PHASE_01_REVIEW.md for measured checks and remaining gates.
