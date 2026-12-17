# Phase 05 paired retrieval review

Reviewed 18 December 2026. User accepted the scoped Phase 05 functional checkpoint;
further visual polish and extensive UI review are deferred. Hosted CI/merge are
pending. Master specification remains unchanged.

## Evidence

`phase05_comparison.json` and `phase05_live_validation.json` have matching run
47af299d-2439-4b8c-99cb-eede4bc605b2 and both report complete. The ten-case report
matches the actual local dataset SHA-256. Phase 04 dataset/raw reports and both
application dependency locks were checked against HEAD and remain unchanged
(accounting for Git checkout line endings).

One embedding per question was reused for both methods: normally five indexing
and ten query embeddings. The workspace ledger records 15 embedding reservations,
zero generation reservations, 34,152 reserved token upper-bound units and nullable
provider token reports. Unknown token usage is not zero. The user's separate
manual AI answer is outside this fixture workspace/run and is not included in
those counts.

## Measurements

Metrics were independently recomputed from the eight answerable cases:

| Source-level metric | Vector only | Hybrid |
| --- | ---: | ---: |
| Recall at 10 | 1.000 | 1.000 |
| Precision among unique returned sources | 0.225 | 0.325 |
| Mean reciprocal rank | 1.000 | 1.000 |
| Mean NDCG at 10 | 1.000 | 1.000 |
| Cases with worse reciprocal rank than vector | — | 0 |

The precision difference comes entirely from `holdout-adr`: exact ADR-017 matching
returns only the annotated decision source instead of all five sources. Other
positive cases still return all five sources. This is evidence of exact-ID
narrowing, not broad semantic-ranking improvement. Five sources make recall@10
weak evidence; the previously observed holdout is not a fresh unseen benchmark.

Both negative cases still retrieve context. This runner makes no generation
requests, so it measures neither negative-answer abstention nor prompt-injection
resistance, groundedness or citation correctness. Do not infer those scores from
retrieval completion or from the one positive manual answer. Sequential local-to-
host timing is not production p95 or a controlled end-to-end latency benchmark.

## Security, cleanup and browser observations

The live report records model-free keyword API operation, five indexed synthetic
sources, private/cross-workspace lexical/vector/expansion checks, file filters,
explicit sharing, making private, membership revocation and deletion. All live
sources have one chunk, so meaningful adjacent-chunk boundary tests come from the
isolated multi-chunk SQL contract rather than these empty expansion results.

Cleanup soft-deleted only the run's five sources and verified keyword/vector/
neighbor/citation inaccessibility. Test-session logout is confirmed. Physical
original cleanup was queued to the normal worker; its final completion was not
independently inspected. Two small synthetic workspaces remain. No Auth users
were created and no normal user sources were deleted.

User screenshots show keyword matching in their own workspace, local evidence
fallback for unindexed context, and a successful AI answer with two source
citations after indexing. They also show cleared input and the stationary
composer across result scroll positions. The user reports other checks working
and accepts the functional checkpoint. Individual citation-drawer clicks and
complete theme/mobile/keyboard/accessibility checks were not separately confirmed;
do not record a comprehensive UI or WCAG pass.

## Checkpoint decision

Proceed with manual staging and a PR for the scoped Hybrid RAG milestone. Keep
the above quality/UI limits visible. Hosted CI, including native PostgreSQL,
dependency audits and secret scanning, must pass before merge. No production
readiness or general RAG-quality claim is made.
