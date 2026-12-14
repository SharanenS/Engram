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

## Validation gates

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
| Supabase plan and capacity | Free organization/project, actual database/storage/egress limits, safe connectivity | Pending |
| Supabase Auth/RLS/Storage | Synthetic users, denied cross-tenant reads and private object access; session/revocation behavior | Pending |
| pgvector | Extension/version and isolated vector operation | Pending |
| Queue | PGMQ availability, transactional rollback, retry/visibility behavior; application ownership fencing design | Pending |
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
