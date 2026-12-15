# Phase 04 live pilot review

Recorded user-hosted run: 2026-12-15T18:08:47.192579+00:00 (UTC). Raw reports are retained
unchanged in phase04_pilot_result.json and phase04_live_validation.json.
Dataset SHA-256 and all per-case ranking metrics were recomputed and verified.

| Observation | Result |
| --- | --- |
| Cases recorded | 10: 5 development, 5 holdout |
| Relevant source first | 8/8 answerable cases (5 development, 3 holdout) |
| Mean source-level Recall@10, answerable only | 100% |
| Mean reciprocal rank / NDCG, answerable only | 1.0 / 1.0 |
| Mean precision over returned unique sources, answerable only | 22.5% |
| Median embedding + search wall time | 1.813 seconds |
| Maximum embedding + search wall time | 2.204 seconds |
| Embedding request reservations | 15 |
| Generation reservations in validation workspace | 0 |
| Reserved token upper bound | 34,152; not measured token usage |
| Provider-reported token counts | Unavailable; not zero |

## Interpretation

Ranking selected a relevant source first on this small corpus. However all five
files were returned on every query. With fewer than ten available sources,
Recall@10 is trivial and does not establish retrieval selectivity. The 22.5%
source-level precision is not the specification's chunk-level Precision@10 and
must not be presented as meeting its provisional 70% target. Production targets
remain unestablished. No threshold or annotations were tuned after seeing holdout
results. Preserve this vector baseline for Phase 05's fair comparison.

The two negative cases performed retrieval only; they did not demonstrate
generation-time abstention or resistance to instruction following. The user
separately confirmed one live cited payment answer and weather abstention. No
live aggregate citation-support, groundedness or unsupported-claim score exists.
Timings include the remote query embedding and are not a vector-only latency
benchmark or a reliable ten-sample p95 claim.

## Hosted authorization and cleanup

The recorded checks passed private-source isolation, selected sharing, reverting
to private, cross-workspace rejection, revoked member rejection, deleted source
retrieval/evidence/original denial, and reservation/reporting separation. Local
SQL tests independently cover physical vector/job derivative deletion; hosted
read denial alone does not prove physical purge.

Only the five synthetic fixture sources were soft-deleted; normal worker cleanup
was queued for their originals. Physical object absence was not asserted by this
runner. Two small synthetic workspaces remain, with normal retention metadata.
No new Auth users or invitation emails were created/sent. Test-session cleanup
was confirmed before the run was marked complete. User sources were untouched.

## Phase decision

The Phase 04 functional vector baseline and evidence UI have successful live
evidence. Candidate precision/selectivity and broad AI-quality targets remain
documented limitations. User accepted this baseline with its documented limitations on 16 December 2026;
manual Git checkpoint is next and hosted CI remains a merge gate. Phase 05 has not started.
