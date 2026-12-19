# Phase 05: Hybrid RAG

Status: user accepted the scoped functional Phase 05 checkpoint on 18 December
2026 after completed hosted comparison and browser observations. Further visual
polish/extensive UI review are deferred. Phase 04 merged at 1f67572. Phase 05
subsequently merged by the user at 29221f0. Detailed hosted CI run IDs were not
independently inspected during Phase 06 preparation. Master specification unchanged.
Earlier setup/pending notes below are chronological; this acceptance and the
[comparison review](../../evaluation/reports/PHASE_05_COMPARISON_REVIEW.md)
supersede them without expanding what was actually verified.

## Delivered

- Permission-filtered PostgreSQL FTS and exact identifier/filename retrieval.
- Equal-weight RRF (k=60), bounded same-section neighbor expansion, overlap-aware
  prompt construction and hash deduplication without changing canonical evidence.
- Source, file type and current-version upload-date filters on both channels
  and expansion. Unknown identifiers abstain before model usage.
- Separate Search documents mode with no model requests, including unindexed
  parsed documents. Gemini outage/quota fallback visibly returns document matches.
- Existing private source, session/membership revocation, deletion and citation
  revalidation gates retained; unindexed neighbor text never goes to generation.
- Explicit one-time setup and synthetic paired-comparison helpers. No dependency,
  quota/model, infrastructure account, SMTP or Azure changes.

See [ADR 0005](../decisions/0005-hybrid-retrieval.md) for exact boundaries.

## Checks completed locally

- Socket-denied backend suite: 125 passed, one native PostgreSQL test skipped.
  New tests cover RRF math/ties/dedup, context size/overlap, filter validation,
  denied/revoked evidence, source consent and model-free/quota fallback behavior.
- Migrations 0002-0007 and Phase 02-05 SQL contracts pass in isolated
  PostgreSQL/WASM with pgvector. Phase 05 covers exact/near IDs, case/unicode
  dashes, FTS stemming/OR, all three filtered paths, private sources,
  cross-workspace denial, sharing, revoked membership, deletion and neighbors.
- Strict source mypy and backend Ruff passed. Frontend types and ten existing
  security/boundary tests passed. Production webpack build passed; Git-visible
  snapshot secret scan checked 193 files with no leaks. Biome has no errors;
  existing CSS specificity warnings remain. No lint/type checks were disabled.
- Native PostgreSQL integration and hosted CI are still separate gates. SQL
  harness uses fake managed schemas and must never be run against Supabase.
- No Gemini requests, hosted migrations or browser acceptance during local work.
  Frozen Phase 04 dataset/reports and application dependency locks are unchanged.

## One-time hosted setup

All commands below run in the user's normal PowerShell, from the repository root.
Keep API, web and worker stopped while migrating. No package installation or
secret re-entry should be needed after the accepted Phase 04 setup.

```powershell
Set-Location C:\Users\sshar\OneDrive\Desktop\Engram
.\apps\backend\.venv\Scripts\python.exe scripts/development/phase05_setup.py --apply
```

Expected: Phase 05 retrieval migration committed; policies/limits unchanged;
zero Gemini requests. Do not rerun earlier setup helpers to migrate this phase.
The hosted step needs the user's terminal because the agent environment cannot
connect to the configured Supabase services; no indirect network workaround is
used. This is still pending and must not be recorded as passed in advance.

## Restart for review

Use three separate PowerShell terminals at the repository root:

```powershell
# Terminal 1: API
.\.venv\Scripts\python.exe scripts/development/run_phase05.py api
```
```powershell
# Terminal 2: web (the local production build must have passed first)
.\.venv\Scripts\python.exe scripts/development/run_phase05.py web
```
```powershell
# Terminal 3: durable worker
.\.venv\Scripts\python.exe scripts/development/run_phase05.py worker
```

Expected local web: http://localhost:58240/app ; API health:
http://127.0.0.1:8001/health/live . The normal startup settings/private credentials are
read selectively as in Phase 04; setup database credentials never enter web/API.

If restarting later after changing frontend code, stop web, run
`.\.venv\Scripts\python.exe scripts/development/run_phase05.py build`, then restart
web so it serves the new production build.

## Controlled live comparison

In a fourth terminal, with API and worker running:

```powershell
.\apps\backend\.venv\Scripts\python.exe -I scripts/validation/phase05_live.py --live --confirm-free-tier
```

Uses existing synthetic A/B users from ignored .env. Creates two isolated Phase
05 workspaces and five exact tiny sources; no normal source is changed. Normally
five indexing embeddings plus ten shared query embeddings, zero generation.
Worker's existing bounded retry ceiling still applies to indexing. Existing
project/user quotas may pause this run; no cap increase, paid fallback or
automatic failed model retry. Allow roughly 8-12 minutes at the conservative
one-index-chunk/minute and query spacing. Do not repeatedly submit it in parallel.

It verifies keyword API behavior without consent, private and cross-workspace
lexical/vector/neighbor denial, filters, sharing, revocation and deletion, then
saves `evaluation/reports/phase05_comparison.json` and
`evaluation/reports/phase05_live_validation.json`. Ignored
`tmp/phase05_live_state.json` stores synthetic IDs/vectors for safe resumption;
do not delete it between attempts. An uncertain model attempt blocks automatic
repetition for inspection. A complete run re-exits without further model calls.

Comparison reports both methods from the same query embeddings, source-level
metrics and any ranking regressions. The old ten-case pilot is small and already
observed; it does not establish general quality or answer groundedness. Review
actual results before accepting Phase 05. No prewritten improvement claim.

Cleanup soft-deletes only the five fixture sources and verifies retrieval/citation
inaccessibility. Physical original deletion remains normal worker cleanup. Two
small synthetic workspaces remain; no Auth users are created. Session cleanup
must succeed before execution is marked complete.

## Manual browser checks after the run

Use your existing test workspace and public/synthetic documents; validation's
own fixture documents are intentionally deleted. Prefer Search documents for
most checks to avoid model usage. Upload `docs/examples/phase04-pilot/phase04-retry-decision.txt`
if your workspace has no document containing ADR-017. Wait for Parsed; keyword
search does not require AI indexing.

1. Open Chat. Select Search documents, enter `ADR-017` and submit without checking
   Gemini consent. Relevant document cards should open the canonical evidence
   drawer with filename, version and chunk context.
2. Search `ADR-999999`. Expect insufficient evidence, with no invented match or
   generation. Repeat `adr-017` to check case-insensitive identifier lookup.
3. Open Scope & filters. Choose the relevant source: results stay within it.
   Choose a source that does not contain ADR-017: no result. Clear filters.
4. Choose an incompatible file type, then an upload range excluding the current
   version: no result. Clear filters and results return. Date upper bound is
   exclusive and UTC; invalid/reversed ranges show a clear message.
5. With one already-indexed synthetic source, select Ask assistant, approve the
   development-data consent and ask one grounded question. Expect cited verbatim
   passages and a working evidence drawer. A quota pause may show document
   matches instead; do not repeatedly retry or index all files for this check.
6. Confirm private source results stay hidden from a different member, explicit
   sharing reveals them, and making private/removing membership denies later
   searches or evidence opens. Automated live checks also cover this boundary.
7. Check dark/light theme, narrow layout, keyboard focus, filter open/close,
   draft preservation and that the filter panel scrolls internally. The filter
   popover should not add unnecessary whole-page scrolling.
8. Confirm Knowledge uploads/version inspection, workspace switching and Settings
   still work. Do not send additional generation requests merely to repeat checks.

Record actual outcomes and any issues before manual staging. The user performs
all Git staging, commits, pushes and merge. PR description will be 3-5 lines.

## Closing the laptop / taking breaks

- During implementation or a break, Ctrl+C API, web and worker; all can be off.
- During uploads/indexing/comparison, keep API and worker running. Web is needed
  only for browser review. Let a live comparison finish or stop it deliberately;
  resume from its saved state after restarting services.
- Stopping the worker pauses durable work. A leased job can resume after lease
  expiry and bounded retry; stopping an already-sent model call cannot refund it.
- After tests/review and queued cleanup settle, stop all three services and close
  terminals/laptop. Supabase/Neo4j resources do not need deleting or recreating.
- On returning, restart only the services needed for the next task; no migration
  rerun is required after the same revision was successfully applied.


## Browser-review correction - 18 December 2026

User confirmed a real ADR-017 document search result after uploading to their
own workspace, then reported a duplicated input draft and the composer scrolling
with results. The input now clears at submission; rejected/failed/cancelled
requests restore the submitted draft. Successful empty searches also clear it.
Only the results/welcome region scrolls within the chat viewport; composer and
privacy note stay outside that scroll area. New requests reset result scroll.
Keyword/AI actions share this behavior. No provider calls or schema changes for
this correction. Manual browser recheck of both fixes remains pending.

Restart only the web process after the updated production build, then refresh
Chat. API and worker can remain running. Recheck using Search documents to avoid
model requests; after the review/cleanup settles all three can be closed.


## Accepted checkpoint - 18 December 2026

Both saved Phase 05 reports are complete for the same run. Independent metric
recalculation confirms no reciprocal-rank regressions in eight positive cases;
returned-source precision 0.225 -> 0.325 is wholly from the exact-ID case. This
small previously observed corpus does not establish general semantic improvement,
negative-answer safety or full answer-quality evaluation. See comparison review.

Live ledger: 15 embedding requests/reservations, zero generation in that fixture
workspace, unknown provider token reports; manual positive answering was separate.
Private/cross-workspace/filter/sharing/revocation/deletion checks and synthetic
session cleanup passed. Sources soft-deleted; physical cleanup completion not
independently inspected. Two synthetic workspaces remain.

Screenshots show a real indexed answer with two citations and both composer
fixes. User reports remaining checks working and accepts this functional milestone,
while explicitly deferring extensive UI review. Individual drawer clicks and full
mobile/theme/accessibility review are not claimed. Native PostgreSQL and hosted
CI remain pre-merge gates. No automatic staging, commits or pushes.
