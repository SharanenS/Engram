# Engram progress

## Authoritative baseline

Engram_Master_Project_Specification(1).docx — version 1.0, 14 December 2026.

Preserve approved scope, architecture, UI, budget, security and acceptance criteria. Report blockers and conflicts; obtain explicit authorization before changing approved decisions.

## Repository preparation

- Local Git repository initialized on `main` by the user.
- Origin configured as `https://github.com/SharanenS/Engram.git`.
- Initial README, ignore rules, progress record and changelog prepared.
- Initial checkpoint committed and pushed by the user: `6d6b177`.
- Phase 00 branch created by the user: `feature/phase-00-infrastructure-validation`.

Repository preparation does not complete Phase 00 or Phase 01. Local tool checks and the user-run Gemini model-discovery and synthetic smoke experiments have passed. No application functionality has been implemented. See [the validation report](docs/development/INFRASTRUCTURE_VALIDATION.md).

## Phase 00 milestone: local tools and Gemini

- uv 0.13.15 installed and independently verified locally.
- Engram Free-tier dashboard and model quotas recorded.
- User-run authenticated model listing passed.
- User-run gemini-3.1-flash-lite structured JSON test passed: 3.34 seconds, 27 prompt tokens, 35 output tokens, 62 total tokens.
- User-run gemini-embedding-001 test passed: 768 finite values, nonzero vector, 0.80 seconds, L2 norm 0.586346.
- Embedding token usage unavailable from the response; not assumed zero. Normalization remains an implementation requirement.
- These are single smoke observations, not quality or p95 benchmarks. Final production model selection remains pending evaluation.
- Milestone committed and pushed by the user: `ad76d85`; working tree was clean afterward.
- Supabase Free project healthy in South Asia (Mumbai), Nano compute, with no repository connected. User-run inventory confirmed PostgreSQL 17.12; vector 0.8.2 and PGMQ 1.5.1 installed.
- User-run vector check passed (768 dimensions, cosine distances 0 and 1); six PGMQ single-session checks passed including enqueue rollback, visibility, redelivery, acknowledgement and test queue cleanup.
- User-run local database check passed in 1.14 seconds: configured root CA, verify-full TLS, PostgreSQL 17.12, read-only transaction on, expected extension versions/schemas.
- Supabase infrastructure milestone committed and pushed by the user: `cf2f0fa`; working tree was clean afterward.
- User-run Auth suite passed in 10 requests: both identities, incorrect-password and malformed-JWT rejection, refresh, logout/refresh revocation and session cleanup; no immediate access-JWT invalidation claim.
- User-run SQL-role RLS capability test passed for both synthetic workspaces: own access, cross-workspace denials, membership revocation and anonymous denial; fixture schema rollback confirmed. Production policies and HTTP/JWT integration for application tables remain untested.
- User-run private Storage suite passed: both users' own uploads/downloads, bidirectional cross-user download denial, anonymous/public-URL denial and cross-user upload/delete denial. Six Auth and 14 Storage requests; test-file metadata absence and test-policy cleanup confirmed.
- User confirmed deletion of the empty engram-phase00-private bucket and both synthetic Auth users. Agent verified that all four local test credential entries are absent, without displaying other .env contents. Remote bucket/user deletion is user-confirmed, not independently inspected.
- Next: milestone commit; then Neo4j and remaining Phase 00 gates. Phase 00 is not complete.

## Phase tracker

| Phase | Scope | Status |
| --- | --- | --- |
| 00 | Infrastructure validation | In progress; Gemini smoke passed, remaining infrastructure gates pending |
| 01 | Engineering foundation | Not started |
| 02 | Authentication and app shell | Not started |
| 03 | Document ingestion | Not started |
| 04 | Traditional RAG | Not started |
| 05 | Hybrid RAG | Not started |
| 06 | Canonical knowledge graph | Not started |
| 07 | GraphRAG and Second Brain | Not started |
| 08 | Conversational intelligence | Not started |
| 09 | GitHub integration | Not started |
| 10 | Prevention Engine | Not started |
| 11 | Slack and Gmail | Not started |
| 12 | Historical intelligence | Not started |
| 13 | Comprehensive QA | Not started |
| 14 | Portfolio release | Not started |

## Checkpoint workflow

For each important working milestone and completed phase:

1. Implement the authorized scope and run relevant checks.
2. Record actual changes, test results, limitations and blockers here.
3. Review `git status` and `git diff`; check for secrets and unrelated files.
4. Manually stage explicit paths, review `git diff --cached`, commit and push.
5. Obtain phase acceptance before beginning the next phase. A milestone commit alone does not complete a phase.

Use focused commit messages describing actual changes, for example `feat(ingestion): add document validation` or `docs: record phase 00 validation results`. Keep `main` stable; use `feature/phase-XX` branches as needed. Do not weaken tests or claim unmeasured results.
