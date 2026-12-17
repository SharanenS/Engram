# Phase 04: Traditional RAG

Status: user accepted the functional vector baseline with documented retrieval
quality limitations on 16 December 2026. Hosted setup, live pilot and requested
browser review completed. Subsequently merged by the user at 1f67572. Specific hosted CI run details were
not independently inspected during Phase 05.
Earlier entries are chronological; final acceptance supersedes pending notes. Phase 03 merged at 8b37ef9. Work is on
`feature/phase-04-traditional-rag`; no automatic Git writes.

## Implemented

- Default-off Gemini REST adapter with privacy checks, atomic provider/model,
  workspace and actor quotas, reservations and nullable provider usage reporting.
- Explicitly queued embeddings, narrow worker grants, durable leases/fences,
  bounded attempts/manual retry, quota pause/resume and same-source hash reuse.
- pgvector 768-dimensional model-tagged storage and exact authorized cosine
  search, LlamaIndex retriever, six-chunk bounded/deduplicated context.
- Fresh evidence validation before generation and output; strict structured
  quoted answers, citation provenance, evidence drawer and abstention states.
- Theme-matched single-turn assistant, consent, preserved draft, stop-waiting,
  copy, document indexing state and Settings usage figures.
- Five tiny synthetic pilot documents, a versioned ten-case source-level dataset,
  separate development/holdout annotations and an explicit capped live runner.
- Forward migration 0006; CI's isolated PostgreSQL service now includes pgvector
  0.8.2 on PostgreSQL 17. No production managed Storage metadata writes.

The master specification was read and remains unchanged. ADR 0004 documents
exact boundaries and default caps. Hybrid retrieval is Phase 05; private persisted
history/multi-turn/agent workflows remain Phase 08. No Azure, paid activation,
model key proliferation, email or live Gemini requests were performed.

## Local checks

- Network-denied Python suite: 88 passed, one native PostgreSQL test skipped.
  The strict local runner installs a socket guard before third-party imports;
  only CPython's internal Windows socketpair is permitted. No .env is loaded.
- Exact migrations 0002–0006 and all three SQL contracts passed in isolated
  PostgreSQL/WASM with pgvector, including private/cross-workspace retrieval,
  consent, reserved chat capacity, global quota pause, stale fences and deletion.
- Strict mypy passed for 15 source files. Ruff passed; frontend TypeScript and
  ten existing security/boundary tests passed. Production webpack build passed.
- SQL fixtures use fake auth/storage schemas and are never run against Supabase
  managed schemas. Native concurrent PostgreSQL integration remains a CI gate.
- A regular Python test invocation and pip-audit invocation were rejected by
  automatic review after unverified Application Insights traffic. The telemetry
  origin/payload was not established. They were not repeatedly retried. The
  socket-denied test runner passed without that outbound request. A minimal,
  isolated package-name/version-only vulnerability check is recorded separately
  when complete; do not claim the rejected audit passed.

## Private setup (one time)

1. Stop the API and worker terminals before syncing. Stop the frontend before
   starting its updated production build. The earlier app environment sync was
   blocked by the running executable's Windows file lock; an isolated test
   environment was used to finish checks.
2. Sync the existing project environment:

   ```powershell
   .\.venv\Scripts\uv.exe sync --project apps/backend --locked --python .\.venv\Scripts\python.exe --no-python-downloads
   ```

3. In AI Studio, verify the key's existing Engram project is still **Free**, with
   no paid billing activation. Inspect limits for `gemini-embedding-001` and
   `gemini-3.1-flash-lite`; do not upgrade. Review the smaller application caps in
   ADR 0004. Privately add/update these in ignored root `.env` (key already exists):

   ```dotenv
   ENGRAM_AI_ENABLED=true
   ENGRAM_AI_FREE_TIER_CONFIRMED=true
   ```

4. Apply reviewed migration/policies, without making an AI request:

   ```powershell
   .\apps\backend\.venv\Scripts\python.exe scripts/development/phase04_setup.py --apply --enable-ai --confirm-free-tier
   ```

5. Start in three separate PowerShell terminals from the repository root:

   ```powershell
   .\.venv\Scripts\python.exe scripts/development/run_phase04.py api
   .\.venv\Scripts\python.exe scripts/development/run_phase04.py web
   .\.venv\Scripts\python.exe scripts/development/run_phase04.py worker
   ```

   Each terminal runs one command. API is 8001, frontend 58240. Use
   http://localhost:58240/app. User-owned terminals avoid the execution environment's
   Supabase network restriction. API/worker receive the AI key; web does not.

The setup helper without `--apply` changes nothing. To pause AI, set both runtime
flags false and restart API/worker; also use setup `--apply --disable-ai` to stop
new database reservations. In-flight requests may already count toward quota.

## First browser review (keep live calls small)

1. Knowledge → inspect one small synthetic document. Accept the AI-transmission
   checkbox and select **Index for AI search**. Confirm the actual indexed count
   reaches the chunk count. The worker indexes at most one new chunk per minute
   with these initial caps; quota pauses resume automatically.
2. Ask a direct question supported by that source with the public/synthetic-data
   consent checked. Confirm quoted passages and citation buttons, not invented
   free-form facts. At most one query embedding and one generation request.
3. Open a citation and verify its filename, version, location, exact quote and
   surrounding text. Inspect/download its original in Knowledge.
4. Ask one unrelated question. Confirm abstention or report incorrect evidence
   selection. Quote validation alone is not proof of relevance.
5. Try a second account/other workspace and a private/shared/revoked source. No
   unauthorized text or citations may be exposed. Delete a test source and
   confirm its next request/citation is denied and vectors are invalidated.
6. Inspect Settings usage. Reserved-token upper bounds and reported token counts
   must remain separate; missing usage stays unavailable. Confirm stop-waiting
   preserves the draft and explains any already-sent request may still count.

Wait at least 65 seconds between generation requests with these caps. One actor
can reserve at most five generation requests per provider day. Routine tests use
mocks. Do not repeatedly click Send/Index to diagnose a setup problem.

## Live retrieval pilot (after first review)

Use only `docs/examples/phase04-pilot/` fixtures. Upload/index all five exact files
in a synthetic test workspace visible to the configured synthetic test A account.
The hashes are checked by the pilot; do not change corpus/holdout annotations
after looking at results. Indexing these five single-chunk documents takes up to
several minutes at one chunk/minute. Do not create extra projects or raise caps.

Run once in your terminal, substituting the synthetic workspace UUID:

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/validation/phase04_pilot.py --live --confirm-free-tier --workspace WORKSPACE_UUID --max-requests 10
```

This makes at most ten query embeddings, zero generation requests, paced below
the internal embedding cap. No automatic retry; quota/network failures retain
completed results. Use `--resume` for unfinished cases only. Results are saved to
`evaluation/reports/phase04_pilot_result.json` without credentials/tokens.

Measures source-level Recall@10, precision over unique returned sources, reciprocal
rank, NDCG and embedding-plus-search latency, per case and split. It does not
measure answer groundedness, citation relevance or actual abstention. Negative
cases remain annotated but nearest-neighbor retrieval alone cannot establish
abstention success. The five-source pilot is small; production quality targets
and chunk-level expanded comparisons are not established by it. Report any
regressions, false support and unmeasured targets honestly.

## Remaining gates

Hosted migration and runtime sync, account Free-tier check, one controlled live
index/answer/citation workflow, pilot results, adversarial/manual review, final
secret scan and hosted CI are pending until their actual outcomes are recorded.
No claim of commercial readiness, complete DLP, measured navigation p95 or perfect
answer correctness. Do not stage this as accepted Phase 04 or start Phase 05 yet.


## Final checkpoint evidence

The safer isolated OSV querybatch check completed: 89 locked public Python
packages checked, no known vulnerabilities returned, one metadata-only request.
The process disabled site startup hooks and restricted TLS to api.osv.dev; no
credentials, .env content or captured environment metadata were sent. See
PHASE_04_DEPENDENCY_AUDIT.json for the exact lock fingerprint. This supersedes the
audit-pending note but does not claim the rejected pip-audit invocation passed.
Hosted CI still runs its normal pinned dependency audit before any merge.

Gitleaks scanned 175 Git-visible files (~1.24 MB), no leaks. The subsequent audit
receipt contains only public dependency-check metadata. Full Biome check fixed
nine formatting/import issues and now exits successfully with 17 non-blocking
CSS specificity warnings. No lint/type/build validation was disabled.

Hosted setup, private Free-tier confirmation, runtime sync after stopping the
locked executable, live retrieval pilot and user browser acceptance are still
pending. No Gemini calls or measured semantic-quality scores are claimed.

Final targeted additions verified cached embedding reuse and secret blocking make
zero model calls, and empty logout responses do not break synthetic-session
cleanup. Full suite now 88 passed/one native PostgreSQL test skipped. Launchers
also strip inherited tracing hooks/credentials and disable optional SDK tracing
for their child application processes. Telemetry origin was not conclusively
attributed; no claim that a specific dependency caused it.

Runtime handoff: an attempt to stop only verified project services could not
inspect the host processes (CIM access unavailable; no verified API process was
visible). No process was terminated. The project environment sync remains blocked
by the running engram-api.exe file lock. User Ctrl+C in the API/worker terminals
and one locked sync are required; isolated checks above are unaffected.


## User-hosted setup and first live observations

User locked sync succeeded and phase04_setup.py --apply --enable-ai
--confirm-free-tier reported PASS: migration committed, conservative AI policies
enabled, no setup-time Gemini calls. User started API/frontend/worker in local
terminals. The uploaded phase04-payments.txt produced an answer quoting the
expected duplicate-payment cause with its citation. User confirmed both the
citation drawer details and the unrelated weather-question abstention worked.
This is one successful grounded example and one negative, not a benchmark score.

### One-command remaining validation

Keep API and worker running. The existing ignored .env synthetic accounts must
still be configured as engram.phase00.a@example.com and
engram.phase00.b@example.com with their original private test passwords. Never
paste their passwords here. The runner refuses personal accounts and creates no
Auth users, emails, grants, schema or budget changes.

```powershell
.\apps\backend\.venv\Scripts\python.exe -I scripts/validation/phase04_live.py --live --confirm-free-tier
```

It creates two named synthetic workspaces, uploads only the five corpus files,
waits for the existing worker to parse/index them, and checks private/shared,
cross-workspace, revoked-membership and deleted-source access. A fixed test vector
is used only for access-control probes; it is not claimed as a semantic query.
It then invokes the actual ten-question retrieval pilot, validates usage fields
and absence of generation reservations in that workspace, and soft-deletes only
its five fixture sources. The normal worker cleans originals afterward. Two small
synthetic workspaces and ordinary retention-controlled metadata remain; no
personal workspace/source is modified.

Expected usage is five new document embeddings plus ten query embeddings, with
zero generation calls. Index jobs retain the application's existing three-attempt
ceiling: failures may increase indexing requests within that bound and the shared
quota caps. Query requests are paced 21 seconds apart; no automatic query retry.
Allow roughly 8–15 minutes with the conservative initial indexing cap. Keep this
one run open; do not start concurrent copies or repeatedly restart it.

Only identifiers are checkpointed in ignored tmp/phase04_live_state.json; tokens
stay in memory. Partial work and completed pilot cases are retained. After a quota
or service blocker is understood, rerun the same command to continue. A completed
run performs no repeated AI calls. Cleanup can resume after a partial deletion.
Successful completion is recorded only after test-session logout is confirmed.
The result files are evaluation/reports/phase04_live_validation.json and
evaluation/reports/phase04_pilot_result.json. No hosted outcome is claimed before
those actual reports exist and are reviewed.

The runner was tested offline under the socket guard: backend suite now 94 passed,
one native PostgreSQL test skipped. No additional live requests were made by the
agent. User terminal execution is required because prior agent Supabase access
was blocked by execution-environment policy; no alternate route was used to
circumvent that restriction. Production application code/build is unchanged by
this validation handoff, so no service restart is required for this runner.

Validation handoff secret scan: 178 Git-visible files checked, no leaks. The
runner retains partial deletion state and cannot mark complete before synthetic
session cleanup. Report completion means checks/data collection completed; AI
quality metrics still require review. No live runner result is claimed yet.


User-run controlled validation completed successfully. Read both raw JSON reports
and verified dataset fingerprint and every recorded ranking metric. Relevant
source first in 8/8 answerable cases; all five files were returned, yielding
22.5% mean source precision (not the specification's chunk-level target).
The run recorded 15 embedding reservations, no generation reservations, and
unknown actual token counts. Hosted isolation/deletion/usage and session cleanup
checks passed. Five fixture sources were soft-deleted, originals queued for
cleanup, two small synthetic workspaces remain. See
evaluation/reports/PHASE_04_PILOT_REVIEW.md for metrics and limits. Functional
baseline is ready for user acceptance with documented quality constraints;
no overall production-quality pass or physical original purge is claimed.
Hosted CI and manual Git checkpoint remain pending; Phase 05 is unstarted.


## Final acceptance - 16 December 2026

After the actual pilot metrics and source-precision limitation were explained,
the user approved staging the Phase 04 baseline subject to final checks. Local
checks and user-hosted validation passed at their documented scope. No claim that
the provisional chunk-level precision/groundedness targets are met. Preserve the
raw vector baseline for Phase 05 comparisons; do not tune the holdout labels.
Manual staging/commit/push and hosted CI remain pending. No agent Git writes.


## Phase 04 CI follow-up - 16 December 2026

User checkpoint db1b7b8 reached hosted CI. Lint, formatting, types and 94 tests
passed; the native PostgreSQL contract failed before executing phase04_rag.sql:
psycopg interpreted its literal LIKE percent sign as a parameter marker because
SQLAlchemy supplied an empty parameter mapping. Static repository SQL fixtures
now use per-call no_parameters=True, preserving their exact SQL and assertions.
A local regression forces the no-parameters driver path and verifies literal
percent and modulo handling. Production bound queries, migrations and policies
are unchanged. Native hosted CI rerun remains required before merge. No AI calls
or automatic Git writes were made for this fix.
