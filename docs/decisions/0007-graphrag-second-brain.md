# ADR 0007: Authorized GraphRAG and Second Brain

Status: implemented for Phase 07 review, 19 December 2026. Baseline: Phase 06 merge 47198b0. Approved master specification is unchanged.

## Authority and read boundary

PostgreSQL stays authoritative. Migration 0009 introduces an authenticated, bounded graph read/evidence-resolution RPC. Every fact is joined to a currently accessible, attested, ready source version and matching chunk hash/quote. REJECTED, SUPERSEDED and INVALIDATED facts are excluded. Direct helper execution is revoked from public/application roles. Source/time/type filters reuse the Hybrid validator.

Neo4j is queried only with fixed parameterized templates. A request first obtains allowed canonical IDs; every returned path is checked against current PostgreSQL revisions and subject/object topology. Missing authorization is fatal, not a graph-outage fallback. Evidence is revalidated again before generation by the existing pipeline and graph facts once more before exposing the final response. No generated Cypher or arbitrary agent tool exists.

An explicit graph-read flag permits Neo4j credentials in the API as well as the projection worker; credentials never reach web processes. This is necessary for synchronous GraphRAG. Aura Free application filtering is not database-enforced tenant authorization, and the existing credential can have broader privileges than these fixed read templates. Dedicated server-enforced read privileges remain a commercial-hardening concern. No credential/grant change is made automatically.

## Bounds, ranking and fallback

Traversal is at most six reified SUBJECT/OBJECT links (three semantic hops), 50 returned paths, 30 graph fact candidates and eight seed entities. Canonical admission is capped at 400 fact metadata rows; seeds at 30 facts. Every node/edge in a path must be in the admitted workspace/source set; stale revisions, repeated nodes/facts and topology mismatches are discarded. Same-named entities in different sources remain distinct under Phase 06 resolution.

Graph evidence joins the existing Hybrid context through reciprocal-rank fusion, k=60. Existing eight-chunk/14 KB context limits, quote-only claims, source consent, source filters, privacy gateway and citation revalidation remain. One query embedding is used in the normal answer flow; graph enrichment adds no generation call. Graph outages/disabled reads produce an explicit notice and retain authorized Hybrid retrieval. PostgreSQL failures fail closed. No answer cache.

Bolt read statements request a three-second server query timeout; graph HTTPS reads have a three-second network timeout (projection writes retain 15 seconds) and does not establish server cancellation on 5.27. Three seconds remains a measured performance target, not an HTTP execution guarantee. Graph service failure does not trigger a transport downgrade or another model request.

## Explorer

The initial page contains at most 100 canonical facts, roughly 200 nodes depending on overlap. Progressive loads and neighbors retain at most 200 facts. Retained fact IDs are reauthorized when appending, and the complete page is revalidated after the Neo4j projection check. Counts/degree refer only to loaded authorized evidence. The explorer can show clearly labeled canonical evidence during a projection outage.

Organic 2D is the initial default; 3D loads on demand. Both use the exact Phase 00 tested graph versions and reviewed type-only repairs. Type-based clusters, search highlights, focused neighbors, animated selected links, smooth camera focus, source/review filters, evidence inspection, entity-to-chat drafts, a review page and keyboard-accessible list are provided. There are no decorative data links or HTML tooltips from source names.

Rendering pauses when hidden/offscreen or manually paused. Reduced motion disables simulation/particles/camera transitions. Performance mode lowers simulation/render detail and disables particles. WebGL context loss falls back to 2D; render failure leaves the list available. The rendering sampler reports callback FPS and p95 callback interval, not GPU timing or a universal performance guarantee. Device review remains required.

## Evaluation and costs

The pilot creates two fixed synthetic private documents in a dedicated synthetic-user workspace. Trusted fixture setup writes 103 MANUAL quote-backed annotations and canceled bookkeeping jobs (required by the existing fact foreign key); it does not simulate successful model extraction. Existing worker projection writes those facts. One three-hop bridge source is indexed, at most eight parsed chunks; the separate approximately 200-node performance source is never embedded. Three query embeddings are cached in ignored state and reused for both retrieval arms. There are no generation calls. Existing bounded worker retry/cap policy still applies to uncertain indexing outcomes.

The paired three-case pilot reports original-evidence target rank/reciprocal rank and retrieval time, plus actual multi-hop paths. It is not a general quality benchmark or a generation evaluation. Regressions are reported, not hidden. Local budget admission may wait up to 180 seconds without sending a provider request; provider attempts are never automatically repeated. The native comparison and browser performance gate must complete before acceptance. Fixtures remain for manual review until explicit scoped cleanup; sessions close after each run.
