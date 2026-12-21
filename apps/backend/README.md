# Engram backend

API and worker share the engram package through independent entry points.
Phase 02 adds verified Supabase identity and user-scoped workspace commands.
The worker remains idle; ingestion and queue processing belong to later phases.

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

Settings read ENGRAM_ENVIRONMENT, ENGRAM_HOST, ENGRAM_PORT, ENGRAM_CORS_ORIGINS,
ENGRAM_SUPABASE_URL and ENGRAM_SUPABASE_PUBLISHABLE_KEY from the process environment.
No .env file is automatically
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

One authoritative Alembic history lives in migrations/. Revision 0001 is an empty
marker; 0002_identity_workspace adds application schema/RLS/RPC. Tests cover one
head, offline SQL, baseline SQLite history and isolated PostgreSQL tenant behavior
in CI. The equivalent rollback-only SQL contract passed on Supabase, then the
canonical migration was applied and verified. SQLite is not the production backend.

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
../../docs/development/PHASE_02_REVIEW.md for measured checks and remaining gates.

For the current review, from the repository root:

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase02.py api
```

The explicit launcher copies public Supabase settings and, when configured,
application SMTP settings only to the backend. It starts port 8001.
The setup-only phase02_database.py defaults to a rollback-only contract; --apply
commits canonical migrations explicitly. Native database transport was denied in
the agent sandbox, so the signed-in SQL editor was used with exact offline Alembic
output. No credentials or TLS bypass was used. Never automatically downgrade the
configured remote database. Stop processes before uv sync on Windows.


Optional invitations: configure ENGRAM_SMTP_HOST, PORT (465 or 587), USERNAME,
PASSWORD and FROM in the ignored local configuration. Never commit credentials.
The mailer requires verified TLS, limits local sends to five attempts/hour and
has no retry/paid fallback. Configure Supabase Auth SMTP separately for account
emails. SMTP acceptance is distinct from recipient inbox delivery.


Phase 03 adds the real ingestion worker and source API. See
../../docs/development/PHASE_03_REVIEW.md for private setup, launchers and checks.
The foundation idle-worker description above is historical; current --check
validates configuration without contacting the provider.


Phase 04 adds explicit AI activation, embeddings, vector retrieval and cited single-turn
answers. See [Phase 04 review and setup](../../docs/development/PHASE_04_REVIEW.md). The gateway defaults off; never pass the Gemini key to the web.

## Read-only GitHub integration

Phase 09 adds owner-bound App authorization, signed durable webhook receipts and
a separate fenced sync queue. Imports use ordinary private Knowledge sources;
AI indexing/extraction remains explicit. See ../../docs/development/PHASE_09_REVIEW.md
for native setup, bounded coverage and pending verification gates. Keep App
private keys and credentials in ignored configuration only.

Phase 10 adds `/api/v1/prevention/{action}` with authenticated narrow RPCs,
fenced worker jobs, historical cutoffs and explicit human reviews. See
`docs/development/PHASE_10_REVIEW.md`. No new dependency; AI checks share existing
background allowances and are disabled by default.
