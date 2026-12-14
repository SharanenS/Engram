# Phase 00 - Infrastructure validation

Started: 14 December 2026. Status: **IN PROGRESS**.

Baseline: Engram_Master_Project_Specification(1).docx, v1.0. This report records observations; it does not change approved decisions. Phase 01 must wait for Phase 00 completion and user acceptance.

## Local observations

| Check | Observation | Result |
| --- | --- | --- |
| Git branch | feature/phase-00-infrastructure-validation | Confirmed |
| Starting working tree | Clean | Confirmed |
| Initial checkpoint | 6d6b177, pushed by user | Confirmed earlier |
| Node.js | v24.15.0 | Available; application compatibility pending |
| npm | 11.5.1 | Available |
| Python | 3.13.5, 64-bit | Available; dependency compatibility pending |
| pip | 25.1.1 | Available |
| Git | 2.50.1.windows.1 | Available |
| GitHub CLI | 2.103.2 | Available; account/billing settings not inspected |
| uv | 0.13.15 (4beab0863, 2026-12-12, x86_64-pc-windows-msvc), available via .venv/Scripts/uv.exe | User installed; independently verified locally |
| Isolated environment | Created .venv using python -m venv | Created; ignored by Git |
| uv installation attempt | pip could not resolve package host (getaddrinfo failed) in agent execution environment | Blocked; does not establish a problem with the user's internet |

The initial failed pip attempt did not validate package availability or compatibility. The user subsequently installed uv successfully from their terminal, and the agent verified its version locally. No provider API calls, credentials, billing changes or Azure usage were involved.

## Account status

User initially reported Google AI Studio, Supabase and Neo4j accounts created, with no further setup performed. Subsequent screenshots show an Engram Gemini project and API key, and the Engram rate-limit page marked Free tier. Supabase and Neo4j resource state remains unverified. No secrets should be pasted into chat or committed.

### Gemini screenshot observations - 14 December 2026

These are dashboard display names and readable quota limits, not verified API model IDs or successful API access. Selected relevant rows from the supplied screenshots:

| Display name | RPM limit shown | TPM limit shown | RPD |
| --- | --- | --- | --- |
| Gemini 3.5 Flash Lite | 15 | 250,000 | 500 (user-confirmed) |
| Gemini 3.1 Flash Lite | 15 | 250,000 | 500 (user-confirmed) |
| Gemini 2.5 Flash Lite | 10 | 250,000 | 20 (user-confirmed) |
| Gemini Embedding 1 | 100 | 30,000 | 1,000 (user-confirmed) |
| Gemini Embedding 2 | 100 | 30,000 | 1,000 (user-confirmed) |

Daily limits were initially unreadable in screenshots; the user subsequently supplied exact dashboard readings: 0/500, 0/500, 0/20, 0/1K and 0/1K respectively. The numerator is displayed usage, not additional capacity. Exact API IDs, current pricing eligibility, embedding dimensionality, structured-output support and live behavior remain to be checked before model selection. Zero-quota rows must not be treated as usable models. Audio, image and grounding rows do not establish the required text/embedding capabilities. No model selection or architecture change has been made.

## Supabase setup observations

Current account capacity evidence (14 December 2026): user supplied project-filtered and All projects organization Usage screenshots. Both label the organization Free Plan, cycle 14 December 2026 to 14 January 2027. All projects explicitly reports no exceeded quota. It states overages are not currently billed; exceeding allowances may cause restrictions, and usage can take up to one hour to refresh. Displayed values below are rounded dashboard observations, not exact byte/request measurements.

| Meter | Used / allowance shown |
| --- | --- |
| Database size | 0.027 / 0.5 GB (5%) |
| File storage | 0 / 1 GB |
| Egress | 0 / 5 GB |
| Cached egress | 0 / 5 GB |
| Monthly active users | 3 / 50,000 |
| Monthly active third-party users | 0 / 50,000 |
| Realtime messages | 0 / 2,000,000 |
| Realtime concurrent peak connections | 0 / 200 |
| Edge Function invocations | 0 / 500,000 |
| Log ingestion | 0 / 1 GB |
| Log query | 0 / 100 GB |

Storage image transformations and monthly active SSO users are shown as unavailable in this plan. MAU 3 is a usage meter; it is not a count of currently retained Auth users and does not contradict deletion of synthetic users. No billing settings were changed. Earlier provisioning notes follow.

Latest user screenshot shows the Engram project Healthy, primary database in South Asia (Mumbai), `ap-south-1`, Nano compute, no repository connected and no migrations. Organization was created using the Free-plan flow. Actual plan capacity and access settings still require verification; healthy provisioning does not establish Auth, RLS, Storage, vector or queue correctness.

Prepared `scripts/validation/supabase_inventory.sql` for the project's SQL Editor. It is a read-only SELECT returning PostgreSQL version, database size and vector/PGMQ available/installed versions. User screenshot shows successful execution: PostgreSQL 17.12, database size 11 MB, PGMQ available version 1.5.1 and installed version null. The vector entry is horizontally clipped; its versions are not yet verified. This demonstrates dashboard SQL execution, not local application connectivity. No application tables, extensions or policies have been created by the agent.

## Validation gates

### Framework compatibility experiment preparation

Current backend result: user-run updated smoke passed all seven groups in 3.319 seconds, including explicit network guard checks and FastAPI/Pydantic requests. Read the generated result JSON independently. `uv --no-cache pip check --python scripts/validation/framework_backend/.venv/Scripts/python.exe` checked 111 packages in 336 ms and reported all installed packages compatible. First check without no-cache failed due to agent cache permissions, not dependency constraints; no dependency changes made. Recorded exact installed versions and scope in VERSION_MATRIX.md. This supersedes the pending backend rerun below. Standalone smoke checks do not establish production integration, PostgreSQL migrations, live SDK inference, server performance, frontend compatibility or graph UI acceptance.

Backend user-run resolution/install: CPython 3.13.5; uv resolved 111 packages in 5.21 seconds; hash-required wheel sync installed 111 packages in 4.18 seconds (105 prepared in 19.92 seconds). Initial runtime passed imports, SQLAlchemy/Alembic/dialect, SDK types, LlamaIndex schema and LangGraph checks, but FastAPI/Pydantic failed with RuntimeError and a partially initialized Windows ProactorEventLoop destructor error. Inspected installed CPython socket.socketpair: Windows uses `_fallback_socketpair`, which binds/connects loopback for asyncio's self-pipe; the blanket probe guard blocked this required runtime mechanism. Updated guard to allow only the exact stdlib socketpair code object with numeric loopback and an ephemeral bind; arbitrary network connections, DNS and listeners remain rejected. Added explicit guard-denial/socketpair checks and a five-second timeout on the internal listener. Agent-local denial checks for DNS, outbound connect and arbitrary loopback bind passed. Full local rerun waited in socketpair accept and was stopped; a bounded traceback established that location, not a package incompatibility. User-terminal rerun of updated smoke remains required; no successful FastAPI result or overall compatibility pass claimed. No version change or dependency reinstallation needed.

User resumed the inventory successfully: all 23 metadata candidates collected. Previously blocked candidates are SQLAlchemy 2.1.10, uv 0.13.15 and Ruff 0.17.7. Metadata remains discovery evidence only. Prepared `scripts/validation/framework_backend/requirements.in`, `smoke.py` and README for a separate ignored environment. Candidate pins follow the observed inventory; HTTPX and Uvicorn are additional probe dependencies resolved into the experiment lock. Commands resolve a hashed lock and install prebuilt wheels into the probe environment only. Runtime probe blocks socket connect/DNS/bind and disables tracing; tests in-process FastAPI/Pydantic, local SQLite SQLAlchemy/Alembic APIs, psycopg dialect, Gemini/Neo4j types, LlamaIndex document schema and a bounded deterministic LangGraph node. No cloud clients or model weights. Syntax validation passed; actual dependency resolution, install and runtime results are pending user execution. SQLite is not evidence of PostgreSQL compatibility or RLS. No Phase 01 scaffold created.

Initial user inventory collected 20 package candidates; SQLAlchemy, uv and Ruff were blocked by the collector's combined invalid/oversize category, not by dependency resolution. PyPI's project JSON includes all historical releases, so the original whole-response 4 MiB cap can reject valid large projects; exact cause of each original failure was not separately recorded. Updated PyPI reader to stop after decoding the complete top-level info object within a bounded 4 MiB prefix, skipping release history; HTTPS, response closure and no automatic retries preserved. Added `--resume` to request only missing/blocked entries while preserving successful candidates and their observation timestamps. Offline checks passed for skipping a >5 MB history without reading it, alternate member order, split UTF-8 and malformed/missing info rejection. User should run `framework_inventory.py --resume` (three requests for the current inventory). No compatibility result or final version selection yet.

Prepared `scripts/validation/framework_inventory.py` for user-terminal execution: 10 npm and 13 PyPI public metadata requests, maximum four concurrent requests, 10-second per-request socket timeout, no automatic retries, fixed HTTPS registries with certificate verification, redirects rejected and 4 MiB response cap. No installs, .env access, cloud provider calls or application scaffolding. It writes candidate versions, engine/Python requirements, dependencies, peers and selected already-installed Python versions to `docs/development/FRAMEWORK_INVENTORY.json`. Latest metadata is discovery only, not an approved version selection, dependency solve or successful compatibility experiment. Next steps after collection: inspect constraints, resolve exact compatible versions in isolated Phase 00 probes, exercise actual Next/React 2D/3D builds and Python imports/API, then measure browser FPS/memory, reduced motion, inactive pause and textual fallback on the laptop. Final application scaffolding remains Phase 01.

### Azure reserve observation

Current credit evidence: user Education > Overview screenshot shows Available credits US$100 out of US$100, 365 days until credit expires, expiry 14 December 2027, and December costs US$0.00. These are actual account dashboard readings, not assumed offer allowances. The earlier Sponsorships message remains unexplained but does not negate this displayed Education Hub balance. Credit balance and expiry are now recorded; spending-limit state was not shown and is not claimed independently verified. Preserve Azure as unused reserve; no resource deployment, upgrade or credit consumption is authorized by this observation.

User reports the Sponsorships portal states: "This account does not have an active Sponsorship." This does not establish a remaining balance, credit expiry or the cause of the mismatch with the Active subscription overview. Do not count an assumed $100 as available reserve. Azure credit availability remains unverified and Azure remains unused. Next read-only check is Education Hub > Overview, which Microsoft documents as showing subscription usage and renewal countdown: https://learn.microsoft.com/en-us/azure/education-hub/navigate-costs . No replacement subscription, upgrade, reactivation or resource creation is requested.

User subscription Overview screenshot (14 December 2026) shows subscription named Azure for Students, status Active, role Owner and Plan displayed as Azure Plan. Cost-by-resource panel states no active resource emitted usage yet; this is not proof that no resources exist or that all historical cost is zero. Remaining student credit, credit expiry and spending-limit state are not displayed and remain unverified. No subscription/account identifiers or email addresses are recorded here. No resources created, credits consumed or subscription changes performed by the agent. Microsoft directs Azure for Students users to https://www.microsoftazuresponsorships.com/ for balance and expiry: https://learn.microsoft.com/en-us/azure/cost-management-billing/manage/azurestudents-subscription-disabled . Azure remains reserve only.

### GitHub billing observation

Budget evidence: subsequent user screenshot shows 5 account-scoped budgets for SharanenS, each displaying `$0.00 / $0.00 spent`, `100%` and `Usage blocked`: Codespaces, All AI Credit SKUs, Packages, Actions and Git LFS. Included usage alerts are On. This confirms the displayed zero-dollar budgets and enforced blocked status for these listed scopes; no configuration change was necessary. It does not inspect subscription renewal terms, unlisted products, individual workflow permissions or repository branch protections. The pending budget-inspection statement in the earlier overview note below is superseded.

User screenshot (14 December 2026) shows the personal account billing overview, not budget configuration. Current month is 1-31 December 2026. Gross metered usage is $10.02 and included usage discounts are also $10.02; these displayed amounts offset each other, but this screenshot is not an invoice or verification of every charge category. GitHub Pro is displayed at $0.00/month with an education discount and Copilot Student at $0.00/month. Copilot additional usage is displayed as $0, based on 0 additional AI credits beyond included usage. Actions/Codespaces usage details and budget amounts, scope, enforcement and alerts are not visible. The sidebar contains Budgets and alerts; inspection of that page remains pending. No account settings changed.

### AuraDB initial observation

Graph capability result: user-run `neo4j_graph_smoke.py --home-database` passed, fixture `299c3a016582494a83578f525ee50fef`, with routed neo4j+s and certificate-verified TLS. Composite workspace/canonical-ID constraint creation succeeded; identical canonical IDs across workspaces were allowed; duplicates within one workspace were rejected. Bounded paths filtered every node and relationship by workspace and excluded the deliberately cross-workspace edge. Quoted input remained bound data. Node writes rolled back; fixture-node absence and temporary constraint removal/absence were verified. No persistent fixture remains according to the user-run checks. This supersedes the pending home-database graph-capability statement below. It does not establish database-enforced tenant authorization, PostgreSQL evidence/ACL checks, projection recovery, sustained availability, read-routing behavior or the cause of explicit configured-database failures. Home-database resolution is the currently demonstrated connection path, not proof that earlier failures are repaired.

Current result (14 December 2026): Aura Query returned node_count 0; SHOW DATABASES returned `7a0b82d2`, matching local NEO4J_DATABASE. The apparent longer header name was a mistaken screenshot interpretation, not evidence for a configuration change. User-run `neo4j_connection.py --home-database-diagnostic` passed in 1.48 seconds using driver 6.4.1, unchanged neo4j+s URI and certificate-verified TLS: actual MATCH read, parameter binding and transaction rollback. This option omits explicit session database selection and uses WRITE_ACCESS routing with read-only Cypher; it does not change credentials or .env. One successful observation does not establish reliability or the root cause of earlier explicit-selection failures. Added opt-in `neo4j_graph_smoke.py --home-database` using the same session options for fixture operations and cleanup; graph capabilities remain pending user execution. Home selection is documented at https://neo4j.com/docs/python-manual/current/transactions/#_database_selection . No automatic transport fallback or permanent production configuration decision.

The following investigation notes are historical; pending statements below reflect their recorded stage, not the current result above.

Latest user metadata run succeeded directly and confirmed configured selection/previous fixture absence. Routed failure: SessionExpired Failed to obtain connection towards WRITE server, caused by WriteServiceUnavailable No write service currently available; final cached routing table empty. Inspected installed 6.4.1 pool source: acquire catches individual ServiceUnavailable/SessionExpired exceptions, deactivates addresses and can finish with an empty table, obscuring those exceptions. Thus final empty cache does not prove the server originally advertised an empty table. Added diagnostic-only interception of that pool's _acquire to retain redacted individual connection errors, without altering addresses/auth/TLS, retry policy or return/raise behavior. No production monkeypatch is proposed. Underlying routed connection errors remain pending capture; no claimed fix.

Current identity reconciliation: local .env URI points to 7a0b82d2; username/database match that identifier. User confirms current Engram console card is 7a0b82d2, so older screenshot b7d2890b is stale. Do not redirect credentials to the older instance. Latest metadata repair run failed within a grouped graph/schema inspection stage before reaching routing; split this into exact operation stages and print credential-redacted details on every failure, not only routed failures. Root cause remains unverified; no configuration change justified by the stale screenshot.

User-run repair established unambiguous server discovery, actual direct graph reads and constraint inspection. Configured database already matched; no .env change. Previous failed fixture absence confirmed true. Routed graph read still failed. This rules out the proposed wrong-database selection fix for that run; schema-creation failure remains distinct and unexplained. Inspected installed driver source for SessionExpired acquisition paths. Added redacted exception-chain details and read-only driver-6.4 routing-table role counts to the repair's routed-failure path; no trial settings change. Redaction checks cover raw/encoded password, URI/host, username and database; compilation passed. Need actual error/routing-table evidence before selecting a corrective change.

Live direct graph test failed during constraint setup with database-not-found; cleanup verification was also blocked (fixture run b852e80ebb0f4f87b342169808357f6e). The earlier RETURN-only success did not prove actual graph/schema access, so it must not be treated as database-selection validation. In response, prepared focused `neo4j_repair_database.py --apply`: discover accessible online standard DB metadata using authenticated direct TLS without a guessed DB; require unambiguous selection; verify actual graph read and constraint inspection; inspect previous fixture absence; atomically change only NEO4J_DATABASE if needed, preserving all other .env bytes; verify routed graph access with selected name. No graph/schema mutations. Metadata selection/ambiguity rejection and exact single-field/BOM/newline preservation tests passed offline. Live repair result pending; root cause not claimed fixed.

User-run writer-routing diagnostic also failed with SessionExpired, so the routing issue is not isolated to reader routing. Direct bolt+s is a documented driver transport and passed, but this does not establish the root cause or routed availability. Prepared `scripts/validation/neo4j_graph_smoke.py --direct` for isolated capability experiments without changing stored URI: unique UUID label/constraint, composite workspace/canonical-ID uniqueness, synthetic cross-workspace edges, bounded fully tenant-filtered paths and bound quoted input. Fixture node writes roll back, schema constraint is removed and both absences verified. No broad deletion or automatic transport fallback. Compilation and two mocked scenarios passed (happy path/cleanup; cross-tenant leakage detected with cleanup); live graph-capability execution pending. These are query prototypes, not final authorization policies. Official transport reference: https://neo4j.com/docs/python-manual/current/connect-advanced/ . Normal neo4j+s routing remains unresolved and must be reported rather than marked passed.

Revised normal neo4j+s READ_ACCESS run failed with SessionExpired and routing-information-unavailable category after direct bolt+s passed. Root cause is not established. Prepared explicit --writer-routing-diagnostic to run the same parameterized RETURN-only query and rollback through neo4j+s WRITE_ACCESS. The only difference is the routing hint; no graph write, credential/URI change, TLS downgrade or automatic fallback. This distinguishes read-route availability from other routing failures; live result pending.

User-run `neo4j_connection.py --direct-diagnostic` passed: DNS resolution, TCP reachability, same-host bolt+s certificate-verified TLS/authentication, configured database and exact parameterized RETURN result. Transaction rolled back with no graph writes; total 0.93 seconds for this one observation. This confirms saved credentials and database work via the direct transport, not normal neo4j+s routing. The revised normal query-based check (without the preview verify_connectivity call) remains to be run. Constraints/privileges and graph fixture tests remain pending.

Latest user attempt reported generic network/routing/TLS failure with no classified nested cause; no authentication or database success established. Passing database to verify_connectivity produced a driver PreviewWarning. Removed that preview call; the explicit read transaction now establishes/verifies the configured database connection itself. Added opt-in --direct-diagnostic: DNS and TCP preflights, then same-host bolt+s query with certificate verification and no routing. This does not edit .env or establish routed-mode success. Normal neo4j+s remains the approved connection candidate; no automatic transport fallback or certificate bypass is introduced. Errors additionally print only exception class and fixed labels.

User installed neo4j 6.4.1 and pytz 2026.6. Initial connection returned authentication rejected. User reports recovered credential file uses a nondefault username/database, then a later attempt returned generic network/routing/TLS failure. No connection success is established. Updated verification to explicitly target configured NEO4J_DATABASE and added fixed-label exception-chain diagnostics without raw messages. Username/database placeholders no longer assume neo4j; use exact recovered fields and distinguish database from instance name/ID. Diagnostic rerun pending; no TLS downgrade, graph writes or automatic credential changes.

User reported empty downloaded credential file; instance menu screenshot showed Recover Database Credentials. User then confirmed recovered credentials saved locally. Prepared `scripts/validation/neo4j_connection.py` and added `neo4j>=5.28,<7` to validation requirements. It requires an Aura neo4j+s URI (certificate-verified TLS), bounds connection/query timeouts and pool size, disables transaction retries, verifies authentication, and executes one static RETURN query with bound synthetic parameters in the selected database, then rolls back. No graph writes, raw driver logs or credentials printed. Compilation and five offline configuration cases passed; driver not yet installed in .venv and live connection result pending. READ_ACCESS is only a routing hint; graph privileges/constraints/isolation remain unverified.

Updated user screenshot shows replacement instance `Engram`, ID b7d2890b, RUNNING, AuraDB Free, with 0 nodes and 0 relationships. This supersedes the previous empty instance 32e66369 after the user requested recreation because credentials were unavailable. New credentials must be saved locally; connection/capability tests remain pending. No paid activation or graph queries performed by the agent.

User screenshot shows an existing RUNNING AuraDB Free instance named Free instance, ID 32e66369, with zero nodes/relationships. Reuse this instance; do not provision a second or activate a paid trial. Added Neo4j configuration placeholders to `.env.example`. Actual URI, credentials, connectivity, version, constraints, privileges, limits and inactivity behavior still require validation. No graph connection or writes have been performed by the agent.

### Auth/RLS/Storage experiment preparation

Final fixture cleanup: user confirmed deleting only the dedicated empty test bucket and the two synthetic Auth accounts. Agent checked local `.env` key names and confirmed all four SUPABASE_TEST_A/B_EMAIL/PASSWORD entries absent; no values printed. Remote bucket/account deletion is based on user confirmation, not independent API inspection. The example template intentionally retains non-secret fixture settings for reproducibility. Re-running these experiments requires recreating the documented fixtures; do not reuse real users or data.

Latest live user-run private Storage suite passed for fixture run `d7b98fb2642c43f39827a4b83bd0338f`: private bucket confirmed, each user's own upload/download succeeded, cross-user downloads denied both ways, anonymous/public URL reads denied, B could not upload into A's path or delete A's file. API cleanup followed by test-object metadata absence and policy cleanup checks passed. Six Auth and 14 Storage requests, no automatic retries; suite and test-session cleanup completed without errors. This establishes prototype Storage HTTP/JWT-to-RLS behavior, not full application workspace/source authorization. The empty dedicated test bucket and two synthetic Auth accounts remain for manual deletion; four local test-account settings should be removed afterward. Do not delete other resources or change global Auth settings.

User confirms dedicated `engram-phase00-private` bucket created. Prepared `scripts/validation/supabase_storage_smoke.py`: verifies private flag, real A/B Auth identities and matching project configuration; installs three UUID-named prototype policies scoped to this bucket/run and UID folders; uploads and downloads tiny synthetic files via Storage API; tests bidirectional cross-user download denial, anonymous/public URL denial, cross-user upload and deletion denial. API deletion is used for cleanup; storage.objects is read only for absence checks, never directly modified. Policy cleanup is attempted independently even if file cleanup fails, and test sessions are logged out. Existing policies/buckets/files are not removed; the empty test bucket remains for manual deletion. HTTPS and database verify-full retained; requests bounded, no retries. Compilation and two offline mocked scenarios passed (successful flow/cleanup; cross-user disclosure detected with cleanup). Live execution pending. Tests use prototype UID-scoped policies, not the final workspace/source ACL design; revocation/caching and signed URL behavior remain separate acceptance work. On interruption or unconfirmed cleanup, inspect only policies/artifacts matching the printed synthetic run ID before retrying.

Latest user-run SQL-role RLS test passed: restricted identities A/B see and update their own workspace rows; cross-workspace reads/update/delete/insert/reassignment denied; revoked membership loses access; anon sees zero rows despite a table grant; schema/tables/policies rollback verified. This is a simulated-claim SQL capability result, not HTTP/JWT-to-RLS or production authorization validation. Next prerequisite for Storage experiment: create a dedicated file bucket `engram-phase00-private` with Public bucket disabled, preserving existing buckets and policies. No Storage access tests have run yet; bucket and experiment artifacts will need explicit cleanup after tests.

Latest live user-run Auth suite passed: A/B sign-in and identity, distinct users, wrong password rejection, HTTP 403 bad_jwt rejection, refresh for the same identity, logout revoking refresh capability, and test-session cleanup. Total 10 requests, no automatic retries. Supersedes the initial exact-status mismatch below. Existing access JWTs may remain valid until expiry; immediate application/session revocation and verification/reset email delivery are still untested.

Prepared `scripts/validation/supabase_rls_smoke.py`, compilation passed; live result pending. Using setup credentials only for a unique transactional schema, it creates memberships/documents and policies, then switches to authenticated and anon roles for assertions. Checks active RLS/non-bypass/non-superuser role, each synthetic workspace's allowed read/update, denied cross-workspace read/update/delete/insert/reassignment, revoked membership and anonymous denial. All schema/fixture writes roll back, followed by absence verification. The trusted harness supplies synthetic claim settings; this is a database RLS capability probe, not production policies or HTTP/JWT integration. No persistent roles, application tables or global grants are requested. Prototype policies must not be treated as the full approved source/tenant authorization design.

Initial live Auth run: A and B sign-in/identity and distinct-user checks passed; invalid password rejected. Malformed-token test failed its exact HTTP-401 expectation; received status/body were not printed, so actual acceptance/rejection remains unknown. Eight Auth requests attempted, including session cleanup without reported errors. Refresh/logout-revocation checks were not reached. Added `--diagnose-invalid-token` mode making one GET /user with a fixed malformed token, no sign-in/session creation. It prints only status and allowlisted error category, not response messages or credentials. Existing suite acceptance conditions are unchanged pending evidence.

User diagnostic confirmed HTTP 403 with `bad_jwt`: the malformed token was rejected. Corrected the overly narrow transport-status assertion to require HTTP 401 or 403 together with explicit `bad_jwt`. This preserves the invalid-JWT-denial requirement; it does not accept unrelated errors or successful responses. Full live suite rerun remains pending.

User confirms both synthetic users created and passwords saved. Prepared `scripts/validation/supabase_auth_smoke.py`: public-key/password sign-in for A/B, server-side user identity checks, distinct identities, one wrong-password attempt, malformed-token rejection, one refresh, local logout, refresh revocation and test-session logout cleanup. HTTPS verification and redirects-disabled transport; 16-request maximum, no retries, no email sending, no stored/printed tokens or passwords. Failed checks suppress response bodies. Compilation and two offline mocked scenarios passed (successful flow; incorrect acceptance of malformed token detected); live user execution pending. Existing access JWTs may remain valid until expiry, so this test does not establish immediate application revocation or validate SSR sessions, email delivery, RLS or Storage. Keep the fixture accounts for remaining isolation tests, then remove them.

User confirms project URL and publishable key saved locally. Next prerequisite: manually create two dedicated synthetic users (`engram.phase00.a@example.com`, `engram.phase00.b@example.com`) in the dedicated project's Auth dashboard using Create new user with per-user auto-confirm enabled, not invitation or email sending. Keep global email-confirmation settings unchanged. Use distinct generated test passwords in ignored `.env`, not database or personal passwords. These records are test fixtures and must be removed after experiments; no verification-email delivery, password-reset delivery, production workspace isolation or application JWT/session correctness is claimed by their creation. Auth/RLS/Storage experiments remain pending.

### Local connection result - passed in user terminal

Latest user-run `supabase_connection.py` output confirms verify-full TLS with the configured dashboard root certificate, authentication and read-only transaction on. Elapsed connection-and-inspection time: 1.14 seconds (one observation, not a benchmark). Server PostgreSQL 17.12; pgmq 1.5.1 in pgmq schema; vector 0.8.2 in extensions schema. Client psycopg 3.3.10, certifi 2026.11.20 and libpq 180004. No successful Auth, RLS or Storage validation is implied by privileged setup connectivity.

The following troubleshooting/preparation notes describe earlier attempts; their pending reruns have been superseded by this successful result.

After configuring the downloaded certificate, the user's connection reached the metadata query but failed the guard `Read-only transaction was not active.` This confirms TLS with verify-full and authentication progressed, but not successful validation. The startup read-only setting was not reflected on the backend; its precise pooler handling is not established. Updated the script to remove reliance on startup options: autocommit connection, explicit `BEGIN READ ONLY`, then transaction-local 5-second statement timeout, guard inspection, metadata reads and rollback. The guard remains mandatory. Offline mocked on/off tests passed: transaction ordering, verify-full retained, no startup options, rollback in both cases, no metadata inspection after guard failure, and no placeholder password output. Compilation passed. Live rerun pending; no production settings or credentials changed.

The user's diagnostic rerun classified the failure at connection establishment as TLS certificate trust or hostname verification. Authentication remains unverified. Official Supabase connection documentation directs clients to download the server root certificate from Database settings and configure verify-full/sslrootcert. Added optional `SUPABASE_DB_SSLROOTCERT` support; relative paths resolve from repository root. The default remains certifi when no override is supplied. Added `.certs/` to ignore rules for local certificate files. Next user action: download the Engram certificate from its authenticated dashboard, save as `.certs/supabase-ca.crt`, set the optional path in `.env`, and run one connection test. No insecure SSL fallback is enabled. The category alone does not distinguish a missing CA from hostname mismatch or prove the root cause.

User installed certifi 2026.11.20, psycopg 3.3.10, psycopg-binary 3.3.10 and tzdata 2026.6. Client reported libpq 180004. User-run connection script returned `BLOCKED: Database connection/query failed; SQLSTATE unavailable.` This does not establish the root cause or successful TLS/authentication. Added fixed-label local error classification and connection-vs-query stage reporting; raw exception text remains suppressed. Seven offline classification/secret-suppression checks and compilation passed. One diagnostic user rerun is pending. Certificate validation has not been weakened and no password reset or billing change is requested.

### Local database connection preparation

User screenshots show Session pooler selected, URI mode, port 5432 and database postgres. Full pooler host and project-specific user must be copied from dashboard Connection parameters; do not reconstruct cropped values. Added separate database fields to `.env.example`; actual values/password belong only in ignored `.env`. Keeping the password separate avoids URI encoding mistakes. User confirms fields saved.

Prepared `scripts/validation/supabase_connection.py` and validation-only `requirements.txt`. The script restricts configuration to a Supabase pooler hostname, session port 5432, database postgres and setup user format; connects with certificate/hostname verification using a CA bundle, 10-second connection timeout, read-only default and 5-second statement timeout. Only server version, read-only setting, extension metadata and dependency versions are printed. Errors suppress connection details and passwords. No automatic retries. Compilation passed; local execution correctly stopped for missing psycopg/certifi. Install and live user-terminal execution pending; no local database connection is confirmed yet. Setup credentials are privileged and are not approved as production runtime credentials; restricted application roles and RLS remain required.

### Extension inventory and enablement preparation

The user's second SQL result confirmed PGMQ 1.5.1 and vector 0.8.2 available but initially uninstalled. Added `scripts/validation/supabase_enable_extensions.sql` for manual execution in the dedicated Engram database: transactional extension enablement, then installed-version/schema inspection. The user's subsequent screenshot confirms PGMQ 1.5.1 installed in schema `pgmq`, and vector 0.8.2 installed in schema `extensions`. No application tables or queues were requested. These Phase 00 scripts are experiment/setup records, not a second application migration history; Phase 01 Alembic setup must reconcile existing extensions.

Prepared `scripts/validation/supabase_vector_smoke.sql`: read-only synthetic 768-dimensional vectors with assertions for dimensions, identical cosine distance 0 and orthogonal cosine distance 1. The user executed the chat-provided version (same vectors and distances, without the extra passed column); screenshot confirms dimensions 768, identical distance 0 and orthogonal distance 1. Core operation passed; the saved file's extra boolean column was not shown as executed.

Prepared `scripts/validation/supabase_queue_smoke.sql` for manual SQL Editor execution. A session-temporary invoker function creates a UUID-named synthetic queue and checks enqueue subtransaction rollback, payload delivery, hidden-message behavior, redelivery after explicit visibility reset, acknowledgement and cleanup. Only the queue created by that invocation is removed. An unhandled assertion failure rolls back the invocation's writes. User screenshot confirms all six checks returned true: enqueue_rollback, send_and_read, hidden_during_visibility_timeout, redelivery_after_visibility_reset, acknowledgement_removes_message and test_queue_cleanup. This does not test cross-session concurrency, natural timeout expiry, restart durability, application job/outbox atomicity, ownership fencing or stale-worker settlement; those remain open gates.

### Model discovery attempt

The user saved the Engram key in ignored `.env`. Added `scripts/validation/gemini_models.py`, a standard-library-only, read-only model-list check with a fixed HTTPS endpoint, header authentication, redirects disabled, bounded pagination, timeouts and no automatic retry. It prints only selected model metadata or sanitized failure messages, never the key or provider error body.

Agent command: `.\.venv\Scripts\python.exe scripts/validation/gemini_models.py`.

Initial agent exit code: 1. Output: `BLOCKED: Network/DNS/TLS connection failed or timed out.` The user subsequently ran the same command successfully: `PASS: Authenticated model listing completed.` Evidence is user-supplied terminal output. This confirms model-list authentication/connectivity from the user's terminal, not inference or pricing eligibility.

Relevant exact IDs returned: `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-2.5-flash-lite` (generateContent), `gemini-embedding-001`, `gemini-embedding-2` (embedContent). Preview variants and the moving latest alias are not selected for this experiment.

### Synthetic Gemini experiment - user-run live checks passed

Added `scripts/validation/gemini_smoke.py`. It permits at most one structured generation request to `gemini-3.1-flash-lite` (1,024 output-token cap), followed only on validation success by one `gemini-embedding-001` request for 768 dimensions. No retries, fallback models, caching, external tools or production data. It reuses the local key reader and disables redirects. Synthetic incident facts must match exactly; the embedding must have 768 finite numeric entries and be nonzero. It prints generation token usage if supplied; embedding token usage is not exposed and must not be recorded as zero.

Official pricing reviewed on 14 December 2026 lists standard free-tier input/output for `gemini-3.1-flash-lite` and standard free-tier input for `gemini-embedding-001`. Account billing must remain Free tier. The CLI confirmation is a manual assertion, not a programmatic billing check. These are validation candidates, not a final production model decision.

Run from the repository root, only while the Engram project remains Free tier:

```powershell
.\.venv\Scripts\python.exe scripts/validation/gemini_smoke.py --confirm-free-tier
```

Python compilation and CLI help checks passed locally. Four offline mocked checks passed: valid responses, invalid JSON, HTTP 429 without retry, and a wrong-size vector. The invalid-JSON and rate-limit cases each stopped after one request attempt; the valid and invalid-vector cases each made two mocked attempts. No live network requests were made by these offline checks.

The user then ran the documented live command and supplied successful terminal output:

| Observation | Measured result |
| --- | --- |
| Structured generation | gemini-3.1-flash-lite; correct JSON and expected facts; 3.34 seconds |
| Generation usage | 27 prompt tokens, 35 candidate tokens, 62 total tokens |
| Embedding | gemini-embedding-001; 768 finite numeric values; nonzero vector; 0.80 seconds |
| Embedding L2 norm | 0.586346 (not unit-normalized) |
| Embedding token usage | Not exposed by endpoint; unknown |
| Overall script status | Both smoke checks passed, per user terminal output |

These are one-run observations, not retrieval-quality or p95 benchmarks. Use cosine similarity correctly and normalize reduced-dimensional vectors where required during retrieval implementation; do not assume unit norm. No quality claim, final model choice or phase completion follows from this smoke test. No paid activation was performed by the agent; account Free tier is based on the dashboard evidence and user's command confirmation.

| Area | Required evidence | Status |
| --- | --- | --- |
| Gemini billing | Selected project eligible for free usage; no paid activation | Engram dashboard shows Free tier; no paid activation performed by agent |
| Gemini models and quotas | Exact generation/embedding model IDs; free eligibility; RPM/TPM/RPD and reset rules from selected project | IDs confirmed by user-run listing; quotas recorded; standard free pricing checked for smoke candidates; those candidates passed live inference; daily reset documented as midnight Pacific by official rate-limit guide |
| Gemini experiment | Small synthetic structured JSON generation and embedding; schema, vector length and finite numbers checked; usage recorded | Passed per user-run output; measured results above |
| Supabase plan and capacity | Free organization/project, actual database/storage/egress limits, safe connectivity | Confirmed Free organization Usage screenshots: database 0.027/0.5 GB, storage 0/1 GB, egress and cached egress each 0/5 GB; no exceeded quota, overages not currently billed. Verified-TLS connectivity passed. |
| Supabase Auth/RLS/Storage | Synthetic users, denied cross-tenant reads and private object access; session/revocation behavior | Auth, SQL-role RLS capability and real-user private Storage smoke passed; remote fixture deletion user-confirmed, local test-credential removal verified; SSR/email delivery/immediate revocation/final application policies untested |
| pgvector | Extension/version and isolated vector operation | Passed per screenshots: vector 0.8.2 installed; synthetic 768-dimensional cosine distances 0 and 1 |
| Queue | PGMQ availability, transactional rollback, retry/visibility behavior; application ownership fencing design | PGMQ 1.5.1 installed; six single-session smoke checks passed; cross-session/recovery/fencing tests pending |
| Neo4j | Free instance, actual limits/inactivity policy, connectivity, tenant-aware constraints and parameterized query | Free instance recorded; routed home-database graph reads, writes, uniqueness, prototype tenant filters, parameters and cleanup passed. Explicit database routing unresolved; limits/inactivity policy still need recording. |
| Version matrix | Exact framework/SDK versions resolved and compatibility experiments recorded | VERSION_MATRIX.md records resolved Python versions, 111-package hashed lock, 7 passing offline checks and dependency consistency. Frontend candidates remain metadata only; build/runtime and graph rendering pending. |
| Graph UI | Isolated synthetic 2D/3D experiment on laptop; FPS, memory, reduced motion, inactive rendering and fallback | Pending |
| GitHub protections | Repository access, metered Actions/Codespaces/Copilot budgets and billing protections | Account budgets confirmed at $0 with Usage blocked for Codespaces, All AI Credit SKUs, Packages, Actions and Git LFS; included usage alerts On. Repository protection/workflow settings and unlisted billing categories not inspected. |
| Azure reserve | Confirm credit status/expiry and protections without creating resources or consuming credits | Active subscription; Education Hub confirms US$100/US$100 available, expiry 14 December 2027, December cost US$0.00. Spending-limit state not displayed. Azure remains unused reserve; no resource creation or upgrade. |

Use only appropriately licensed public or synthetic data. Any cloud write experiment must be isolated from existing data and have a documented cleanup plan. Account creation and documentation checks do not count as successful live experiments.

## Next setup steps

1. Completed: uv installed into the existing ignored environment from the user's PowerShell and its version verified. Reproducible commands:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install uv --disable-pip-version-check
   .\.venv\Scripts\uv.exe --version
   ```

2. Open Google AI Studio and inspect existing projects before creating a dedicated Engram project if none exists. Check free-tier eligibility, billing and rate limits for that project. Do not enable billing, attach payment methods, buy credits or select paid models. If only paid usage is available, record a blocker.
3. Record only non-secret model IDs, quotas and tier labels. API keys belong in an ignored local configuration file when the experiments are ready.
4. Set up and validate Supabase and AuraDB Free next, preserving existing resources.

## Official references consulted

Documentation is guidance, not proof of account configuration. Quota observations above are from the user's account screenshots and supplied readings, not generic documentation allowances.

- [uv installation](https://docs.astral.sh/uv/getting-started/installation/)
- [Gemini billing](https://ai.google.dev/gemini-api/docs/billing)
- [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
- [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing)
- [Structured output](https://ai.google.dev/gemini-api/docs/structured-output)
- [Embedding API](https://ai.google.dev/api/embeddings)
- [Supabase Queues quickstart](https://supabase.com/docs/guides/queues/quickstart)
- [Supabase pricing](https://supabase.com/pricing)
- [AuraDB quotas and limits](https://neo4j.com/docs/aura/quotas-and-limits/)

## Completion gate

Not met. Local tools and Gemini smoke are recorded; Supabase, Neo4j, framework compatibility, graph rendering and account protections still need validation. Record reproducible commands, exact versions, observed results, resource usage, failures and cleanup for each experiment. Resolve blockers or explicitly present them for a user decision without changing the baseline. No application implementation, milestone staging/commit/push or phase acceptance is claimed.
