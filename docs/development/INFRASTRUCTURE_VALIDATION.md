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

Latest user screenshot shows the Engram project Healthy, primary database in South Asia (Mumbai), `ap-south-1`, Nano compute, no repository connected and no migrations. Organization was created using the Free-plan flow. Actual plan capacity and access settings still require verification; healthy provisioning does not establish Auth, RLS, Storage, vector or queue correctness.

Prepared `scripts/validation/supabase_inventory.sql` for the project's SQL Editor. It is a read-only SELECT returning PostgreSQL version, database size and vector/PGMQ available/installed versions. User screenshot shows successful execution: PostgreSQL 17.12, database size 11 MB, PGMQ available version 1.5.1 and installed version null. The vector entry is horizontally clipped; its versions are not yet verified. This demonstrates dashboard SQL execution, not local application connectivity. No application tables, extensions or policies have been created by the agent.

## Validation gates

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
| Supabase plan and capacity | Free organization/project, actual database/storage/egress limits, safe connectivity | Healthy Free Mumbai Nano project, SQL Editor and verified-TLS local client connectivity confirmed; account quota verification pending |
| Supabase Auth/RLS/Storage | Synthetic users, denied cross-tenant reads and private object access; session/revocation behavior | Auth, SQL-role RLS capability and real-user private Storage smoke passed; remote fixture deletion user-confirmed, local test-credential removal verified; SSR/email delivery/immediate revocation/final application policies untested |
| pgvector | Extension/version and isolated vector operation | Passed per screenshots: vector 0.8.2 installed; synthetic 768-dimensional cosine distances 0 and 1 |
| Queue | PGMQ availability, transactional rollback, retry/visibility behavior; application ownership fencing design | PGMQ 1.5.1 installed; six single-session smoke checks passed; cross-session/recovery/fencing tests pending |
| Neo4j | Free instance, actual limits/inactivity policy, connectivity, tenant-aware constraints and parameterized query | Pending |
| Version matrix | Exact framework/SDK versions resolved and compatibility experiments recorded | Pending |
| Graph UI | Isolated synthetic 2D/3D experiment on laptop; FPS, memory, reduced motion, inactive rendering and fallback | Pending |
| GitHub protections | Repository access, metered Actions/Codespaces/Copilot budgets and billing protections | Pending |
| Azure reserve | Confirm credit status/expiry and protections without creating resources or consuming credits | Pending |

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
