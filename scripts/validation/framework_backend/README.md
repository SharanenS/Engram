# Phase 00 Python compatibility probe

An isolated experiment, not the Phase 01 application scaffold. Candidate direct
versions come from `docs/development/FRAMEWORK_INVENTORY.json`. Package resolution
must succeed before installation; metadata availability alone is not compatibility.

Run each command from the repository root in PowerShell. Stop on the first failed
command and inspect its output before continuing.

```powershell
.\.venv\Scripts\uv.exe venv scripts/validation/framework_backend/.venv --python .\.venv\Scripts\python.exe --no-python-downloads

.\.venv\Scripts\uv.exe pip compile scripts/validation/framework_backend/requirements.in --python .\scripts\validation\framework_backend\.venv\Scripts\python.exe --only-binary :all: --generate-hashes --output-file scripts/validation/framework_backend/requirements.lock.txt

.\.venv\Scripts\uv.exe pip sync scripts/validation/framework_backend/requirements.lock.txt --python .\scripts\validation\framework_backend\.venv\Scripts\python.exe --only-binary :all: --require-hashes

.\scripts\validation\framework_backend\.venv\Scripts\python.exe scripts/validation/framework_backend/smoke.py
```

Do not recreate an existing probe environment without checking its state. This
environment is disposable and ignored by Git; the existing root `.venv` is not
the installation target. The lock is specific to this experiment's interpreter
and platform, and is not the final application lockfile. Downloads use public
package registries; no cloud provider experiment or paid service is involved.
Only prebuilt wheels are permitted, avoiding local source compilation.

The smoke command writes `docs/development/FRAMEWORK_BACKEND_RESULT.json` and checks:

- Imports and exact installed package-version inventory.
- FastAPI/Pydantic in-process requests, including rejected invalid input.
- SQLAlchemy bound values and Alembic context against in-memory SQLite, plus
  PostgreSQL psycopg dialect availability. This does not validate PostgreSQL SQL,
  migrations, concurrency, permissions or RLS.
- Gemini SDK data types and Neo4j driver API, without clients or live requests.
- LlamaIndex document/node schemas without embeddings or model downloads.
- A deterministic one-node LangGraph workflow with a recursion limit.

The smoke process does not load `.env`; Python audit hooks reject ordinary socket
connect, DNS lookup and bind operations, and LangSmith tracing is disabled. The
Windows standard library's exact socketpair code path may bind an ephemeral
loopback port and connect its internal pair for asyncio's self-pipe. Arbitrary
localhost connections/listeners remain blocked, and an explicit guard check
verifies both socketpair success and DNS/connect/bind denial. A blocked
import-time download is a failed observation to investigate, not permission to
enable network access or fetch model weights. Failures report check names and
exception types, not credential values or raw provider errors.

Passing establishes these narrow local checks only. Frontend builds, server
runtime behavior, framework integration, graph FPS/memory, accessibility,
inactive-render pause and reduced-motion behavior remain separate experiments.
