# Phase 00 review — infrastructure validation

Prepared and accepted: 14 December 2026. Status: **ACCEPTED WITH DOCUMENTED CONSTRAINTS**.
User accepted proceeding after the constraints were restated and requested the
review checkpoint be staged. Phase 01 has not started.

Authoritative baseline: Engram_Master_Project_Specification(1).docx, version 1.0,
14 December 2026. No approved scope, architecture, UI or budget decision changed.

## Outcome and evidence

| Area | Completed evidence | Limits of the result |
| --- | --- | --- |
| Local tools | Git, Python 3.13.5, uv 0.13.15 and Node/npm available; isolated probes | User fnm Node 22.23.4/npm 10.9.9 differs from agent system Node 24.15.0/npm 11.5.1; pin the selected runtime during foundation work |
| Gemini | Authenticated listing; structured JSON and 768-value finite nonzero embedding passed | One synthetic smoke, not retrieval quality; model choices remain operation/configuration decisions |
| Gemini cost | Engram Free tier and displayed project quotas recorded | No paid activation/fallback; project limits can change and must remain configurable |
| Supabase PostgreSQL | Verified certificate/hostname TLS, explicit read-only transaction, PostgreSQL 17.12 | Setup credentials are privileged and are not production runtime credentials |
| Vector and queue | vector 0.8.2; cosine smoke; pgmq 1.5.1 and six transactional/visibility/acknowledgement checks passed | Not worker leases/fencing, cross-session concurrency or recovery acceptance |
| Auth | A/B identity, incorrect password, malformed JWT, refresh and logout/refresh revocation passed | Existing JWT expiry, application revocation and email delivery remain later tests |
| RLS | Own/cross-workspace, membership revocation and anonymous SQL-role checks passed; rollback verified | Trusted harness simulated claims; no production application policies yet |
| Private Storage | Real-user HTTP own access/cross-user/anonymous denial checks and cleanup passed | Prototype UID paths, not the final workspace/source ACL model |
| Neo4j | Routed neo4j+s home-database reads/writes, composite uniqueness, bound input, bounded filtered paths and cleanup passed | Explicit configured-database routing remains unresolved; prototype filters do not enforce production authorization |
| Python framework | Hashed 111-package wheel lock, seven offline smoke groups and dependency consistency passed | No full backend server, migration, live SDK integration or app implementation |
| Frontend framework | Exact candidate lock; strict TypeScript and complete production Webpack build passed; audit reported 0 vulnerabilities across 93 packages | Three graph dependency declarations require narrow reproducible patches; audit is not a security guarantee |
| Graph throughput | Five required configurations plus one extra; six complete >=10-second runs, 62 raw samples verified | Synthetic 100/250 and 200/500 node/edge workloads, fixed viewport; not universal performance or continuous physics |
| Graph interactions | A-D pause/resume, background return, reduced motion/instant focus and text keyboard selection confirmed by user | Manual observations; not full WCAG, OS preference event or forced WebGL context-loss testing |
| Account capacity | Supabase Free quotas and five GitHub account-scoped zero-dollar blocking budgets recorded | Unlisted billing categories and future terms are not automatically covered |
| Azure reserve | Active student subscription; Education Hub shows US$100/US$100, expiry 14 December 2027 and December cost US$0.00 | Spending-limit state was not displayed; Azure remains unused |

## Graph measurements

All runs used 1150x480 CSS pixels and DPR 2. Browser reports Chrome 159 on Windows.

| View | Nodes / edges | Performance mode | Average FPS | Lowest sampled window FPS |
| --- | --- | --- | --- | --- |
| 2D | 100 / 250 | Off | 59.58 | 58.01 |
| 2D | 200 / 500 | Off | 60.00 | 59.97 |
| 3D | 100 / 250 | Off | 59.35 | 52.15 |
| 3D | 200 / 500 | Off | 56.07 | 42.88 |
| 3D | 200 / 500 | On | 60.00 | 59.22 |

Every sampled window exceeded the provisional 30 FPS target. The physics layout
has the libraries' default 15-second cooldown; measurements may include settled
layouts. Heap samples are browser JS heap (14.00-46.14 MiB), not total browser
RAM or GPU bytes. No long-duration leak conclusion or p95 frame-time claim.

## Constraints to carry into implementation

1. **Neo4j:** use the demonstrated certificate-verified neo4j+s home-database
   connection path as the current candidate. Keep explicit-selection failures
   documented; no silent direct-transport fallback or TLS downgrade. Validate the
   final connection adapter and PostgreSQL authorization integration in their
   implementation phases. PostgreSQL stays canonical; Neo4j stays rebuildable.
2. **Graph declarations:** retain the three exact-version/hash-guarded type-only
   repairs while using this dependency set. Installation fails for unknown inputs;
   review/remove patches on upgrades. Keep strict checking enabled. No runtime
   JavaScript changes or claim that upstream declarations are fixed.
3. **Azure:** reserve only. No resource creation, upgrade, credit consumption or
   deployment. Verify actual spending protection and obtain explicit approval
   before any future Azure use; the present credit balance is not authorization.
4. **Dependency/runtime reproducibility:** carry observed versions into a reviewed
   Phase 01 lock/tool configuration. Do not use moving latest versions or silently
   mix fnm/system runtimes. Phase 00 probe paths are not the application scaffold.
5. **Free services:** keep current limits configurable and measure capacity.
   Aura Free policy documents 200k nodes, 400k relationships and 1 GB storage,
   automatic pause after 72 inactive hours and deletion after more than 30 paused
   days. No artificial keepalive traffic. These policies were documented, not
   destructively tested against the account.

These constraints do not change the approved architecture or authorize paid use.
No application business features have been implemented.

## Cleanup, safety and reproducibility

- Supabase transactional fixtures rolled back; Storage objects/policies cleaned.
  Dedicated bucket and synthetic users were subsequently deleted per user
  confirmation; local test credentials were removed.
- Neo4j temporary graph writes rolled back, unique constraint removed and fixture
  absence verified by the successful user-run suite.
- Probe environments, node_modules and generated outputs are Git-ignored.
- Latest frontend checkpoint review scanned 26 intended files for configured
  secret values; no matches. This is not a comprehensive independent secret audit.
- User-run cloud outputs and screenshots are evidence of those observed runs,
  not an independent guarantee of provider behavior or security.

Commands and experiment limits are in scripts/validation and the probe READMEs.
Version matrix: VERSION_MATRIX.md. Backend raw result: FRAMEWORK_BACKEND_RESULT.json.
Graph evidence: GRAPH_PROBE_RESULT.json and GRAPH_RENDERING_VALIDATION.md.
Detailed investigation/account evidence: INFRASTRUCTURE_VALIDATION.md.

## Git checkpoints

| Commit | Milestone |
| --- | --- |
| ad76d85 | Local tools and Gemini |
| cf2f0fa | Supabase database/vector/queue |
| ce755fc | Supabase Auth/RLS/Storage |
| 7b4ce22 | Neo4j home-database/graph capabilities |
| d1de3bc | Account quotas, budgets and Azure reserve |
| 2686bc6 | Python compatibility |
| 6622183 | Frontend build, graph performance and manual checks |

All were committed and pushed manually by the user on
feature/phase-00-infrastructure-validation. The tree was clean at 6622183 before
this review documentation was prepared. No automatic Git operations performed.

## Acceptance and next phase

User accepted the scoped Phase 00 experiments **with the constraints above** on
14 December 2026. This is not production-readiness acceptance. Unverified
production RLS/ACL, session/email flows, queue ownership and
recovery, projection rebuild, live SDK gateway, accessibility/security regression
and release benchmarks stay in their approved implementation/QA phases.

Next: manually checkpoint this accepted review,
review/merge the Phase 00 branch, then create the Phase 01 engineering-foundation
branch. Phase 01 will establish the monorepo application paths, independent web,
API/worker runtimes, configuration, one migration history, health/errors, CI and
required checks. No Phase 01 implementation is included in this checkpoint.
