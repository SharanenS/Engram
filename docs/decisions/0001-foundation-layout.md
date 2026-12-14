# ADR 0001 — Engineering foundation layout

Status: implementation decision within the approved Phase 01 scope.

Use apps/web for the Next.js frontend, apps/backend for the shared Python package,
and separate engram-api / engram-worker processes. Keep one application migration
history at apps/backend/migrations, not another database/migrations directory.
Phase 00 SQL remains capability experiments, not a second migration authority.

PostgreSQL stays canonical; Neo4j remains a derived projection. Foundation code
does not initialize cloud clients, run migrations on startup, process jobs or
read privileged validation .env credentials. Readiness currently covers startup
and configuration, not future database/provider dependencies.

Use uv's native uv_build backend for this pure Python src package. The initial
setuptools scaffold built in the user terminal but failed under the agent's
brace-containing sandbox paths; native uv packaging avoids that tool-specific
scheme expansion without modifying system profiles or suppressing checks.

The single initial Alembic revision deliberately has no business DDL. Tests verify
one head, offline PostgreSQL SQL and local version-history upgrade/downgrade.
SQLite is used only as a local migration test connection; it is not a production
backend or a substitute for future PostgreSQL integration tests. No migration has
been applied to Supabase. Online migration commands require a separately approved
explicit PostgreSQL URL using verify-full TLS.

Frontend foundation is a truthful minimal landing page. Authentication, app shell,
themes, graph integration and business routes remain in their approved phases.
Inter typography and the broader UI component toolkit arrive with that app shell;
no remote font download is needed during the foundation build.

Keep dependency locks per application: apps/backend/uv.lock and
apps/web/package-lock.json. The root npm package provides convenience commands;
it does not create workspace symlinks. This avoids Windows sandbox junction
restrictions while preserving the approved monorepo and independent processes.

Biome checks frontend source formatting and recommended lint rules independently
of TypeScript. The available eslint-config-next 16.5.1 declares TypeScript <6.1,
so it is not introduced into the validated TypeScript 7 project with forced peer
overrides. Next type generation and strict tsc provide the type gate.
