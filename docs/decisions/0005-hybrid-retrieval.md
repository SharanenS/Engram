# ADR 0005: bounded Hybrid RAG

Status: implemented locally for Phase 05 review, 17 December 2026. Hosted setup,
paired live comparison and browser acceptance are pending. Master specification
v1.0 is unchanged. Phase 04 merged at 1f67572.

## Retrieval

Migration 0007 adds stored English weighted full-text vectors (heading A, text B),
normalized identifier arrays and GIN indexes. Natural-language lexical queries
combine up to 32 stemmed terms with OR. User text never becomes raw tsquery or
SQL. Recognized identifiers (including ADR-017, filenames and code-style names)
are case-insensitive exact tokens; en/em/minus dashes normalize to ASCII hyphens.
An unknown explicit identifier abstains before any model request. ADR-0170 is not
ADR-017. This conservative token grammar is English/ASCII-oriented; hyphenated
natural-language terms can also be treated as identifiers. Multilingual lexical
quality and a complete programming-language symbol parser are not claimed.

Both channels return at most 20 authorized current-version chunks, with source,
file type and current-version upload-date filters applied before their limit.
Dates are timezone-aware, lower inclusive and upper exclusive; these are upload
filters, not historical evidence queries. Membership, source ACLs, session
revocation, deletion and development-data attestation remain canonical SQL gates.
The private helper is not executable by anonymous/authenticated callers; the
public RPC requires authenticated active workspace membership.

Python fuses ranks using equal-weight RRF, sum(1/(60 + rank)). RRF values are not
confidence or cosine values. Duplicate channel identities do not increase rank
contribution. Ties use version/ordinal deterministically. The provisional 0.35
Phase 04 cosine gate applies only to vector-only seeds, never RRF or lexical
scores. Up to five hash-distinct seeds are selected. Expansion adds adjacent
ordinals in the same authorized current version, page and heading. Final context
has at most eight chunks and 14,000 serialized UTF-8 bytes. Ordering restores
document sequence within each version. Overlap is removed only from prompt text
and only against a selected predecessor; canonical text/hash remain unchanged.

## AI and evidence

The existing Gemini gateway, fixed embedding space, reservation ledger, quotas,
privacy guard, bounded calls and no-paid-fallback behavior are unchanged. A normal
ask attempts at most one query embedding and one structured generation. All
selected passages must have a matching Phase 04 embedding before their text may
be sent for generation; a never-indexed neighbor causes local evidence fallback.
This retains explicit source indexing consent. Fresh canonical evidence checks
run before generation, after generation, and before returning keyword evidence.
Answers remain verified verbatim passages with citations; paraphrase quality is
not added or claimed here. No answer cache or persisted conversation is added.

Search documents is a separate model-free action and needs no Gemini consent.
Disabled/exhausted/unavailable AI can return authorized keyword passages with an
explicit unavailable-answer message. No second provider/model is tried. If a
query embedding was already attempted, fallback does not claim zero model usage.

The picker loads up to 100 accessible source choices from the existing status
RPC, allows up to 20 selected IDs, and is a convenience rather than permission
authority. SQL applies live ACLs even if a picker choice becomes stale.

## Comparison and limits

The Phase 04 dataset and raw reports remain unchanged. The new explicit synthetic
runner uses five tiny isolated fixture sources and ten questions. Each new query
embedding is reused for frozen vector-only search and Hybrid RRF; it does not
generate answers. Partial cases/vectors persist only in ignored local state.
An uncertain model attempt is never silently repeated. Completed runs make no
further account/model calls. Cleanup is scoped to that run's source IDs and
session logout must complete before overall execution is recorded as complete.

Report source-level recall, returned-source precision, reciprocal rank and NDCG,
including ties/regressions. Five sources make recall@10 weak evidence; the old
holdout has already been observed and is not fresh. Retrieval of a negative
question is not answer abstention. Sequential SQL timing is not production p95.
Do not claim Hybrid improves quality until actual measurements are reviewed.

No packages, AI policies, quota caps, hosted resources, Neo4j projections,
connectors or agent workflows change. The setup helper checks conservative
database headroom before building indexes; this estimate is not a guarantee of
actual index size. Capacity and query plans still need realistic-volume review.

Primary references:
- https://www.postgresql.org/docs/17/textsearch-controls.html
- https://www.postgresql.org/docs/17/textsearch-indexes.html
- https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf
