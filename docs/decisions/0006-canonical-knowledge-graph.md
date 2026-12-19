# ADR 0006: canonical evidence graph and versioned projection

Status: locally implemented for Phase 06 review, 18 December 2026. Hosted graph
setup, controlled live validation and browser acceptance remain pending. The
approved master specification is unchanged. Phase 05 merged at 29221f0.

## Canonical records and resolution

Migration 0008 adds controlled entity kinds, relationship predicates and
source-version/chunk/hash/quote-backed facts. Extraction jobs record the fixed
Gemini model and graph-v1 schema. Facts retain origin, observation time and
optional valid-time fields; historical routing is still Phase 12. All generated
facts start EXTRACTED / UNREVIEWED. Quoted provenance does not prove that a
predicate is semantically correct. Unsupported output is rejected into a failed
job with a sanitized error code; untrusted raw output is not retained.

Canonical entity IDs resolve exact Unicode-normalized/whitespace-normalized,
case-preserving kind/name matches within a source, including later versions.
Source scoping prevents unrelated components or ADR identifiers in different
projects from silently merging. No semantic auto-merge, inferred aliases or
cross-source name merge is performed. This is deliberately conservative initial
resolution, not a general entity-linking solution. Broader namespace/alias/merge
quality requires separate evidence, review and evaluation before expansion.

All tables have RLS and direct privileges revoked from anonymous/authenticated
roles. Narrow security-definer RPCs verify active identity, workspace membership,
current source permission/version and attestation. Review requires source manage
permission, current quote/hash evidence and a reason. Review transitions append
audit records and update the canonical fact atomically. Source replacement
supersedes old facts; source deletion removes facts/entities/reviews/jobs while
retaining metadata-only projection tombstones. Independently supported facts in
other sources are untouched. No browser/API Neo4j credential is introduced.

## Extraction and budgets

Per-source extraction is explicit, separate from semantic indexing, with a new
consent checkbox. It is never automatically triggered by upload, indexing or
chat. At most 20 chunks may be queued per source in this pilot. Each job leases
one chunk; 12 entities/16 relationships maximum. Structured generation must STOP,
all names/quotes must occur verbatim, endpoints must exist, and self edges are
rejected. PostgreSQL independently checks kinds, endpoint ownership and quotes
before any canonical commit. A failed completion rolls back all partial facts.

The existing Gemini gateway, fixed models and global/workspace/actor caps remain.
New purpose extract requires an active, unexpired dedicated-worker lease and a
current authorized requester/source. Background extraction has at most two
reservations per provider Pacific day and yields to chat reservations in the last
five minutes. These are deliberately conservative application bounds, not claims
about provider quotas. Source indexing continues using its existing independent
embedding-model budget. Reservations are not refunded after uncertain calls.

Default-off DB policy and local runtime flags are separate. Attempts are bounded
at three, with at most three explicit manual retries. Quota/default-off pauses do
not consume a model attempt. Provider failures/invalid output fail visibly rather
than immediately retrying; expired leases recover within the attempt bound.
Source-before-job lock order and token/version fencing prevent stale completion.

## Outbox, projection and rebuild

Canonical fact writes/reviews/deletion and outbox updates share one PostgreSQL
transaction. A per-fact outbox keeps the latest desired snapshot, global monotonic
revision, pending state, lease and sanitized failure. New revisions invalidate old
leases. Projection acknowledgement requires the exact revision/token/owner.
Three attempts plus delayed availability bound outages; owner-scoped rebuild or
the trusted setup --rebuild helper can explicitly requeue failed snapshots.

Neo4j is a rebuildable derived graph. It contains EngramFact nodes for evidence
assertions and EngramEntity nodes for canonical IDs/kinds. SUBJECT/OBJECT links
reify the controlled predicate stored on each fact. An entity assertion has only
SUBJECT; a relationship assertion has both endpoints. This representation retains
independent evidence/review for every edge; Phase 07 templates must account for
these structural hops rather than treating each as a semantic hop. Source text,
quotes and entity names remain in PostgreSQL. No decorative edges are generated.

Both Neo4j labels have tenant/canonical-ID composite uniqueness. Fixed parameterized
Cypher takes a write lock on the fact, ignores revisions <= current, and commits
the full snapshot/links atomically. Rejections, supersession and deletion project
as tombstones; unreferenced endpoint nodes are removed. Metadata tombstones must
remain to prevent delayed old events resurrecting facts. A missing projection
can be rebuilt from canonical outbox snapshots, including tombstones. Rebuild
does not rerun extraction or incur model calls. No destructive whole-graph reset.

Only certificate-verified neo4j+s Aura URIs are accepted. The default is the
server-selected home database, matching the successful Phase 00 observation;
explicit configured-database routing was unresolved then. No direct/insecure
automatic transport fallback. Projection writes use one bounded implicit transaction per snapshot, explicitly
consumed before acknowledgement. Managed and implicit automatic retries are
disabled. Driver/schema errors do not change canonical facts.
Aura credential database privileges were not independently narrowed; tenant
authorization is enforced by PostgreSQL/API and fixed worker templates, not
claimed as Neo4j database-enforced isolation. Keep credentials worker-only.

## Product boundary and validation

The graph page is an authorized textual fact/review list with original evidence
lookup. Interactive 3D/2D exploration and GraphRAG retrieval remain Phase 07;
current chat still uses Phase 05 Hybrid RAG. No graph-based answer quality or
production reliability result is claimed before those gates.

Offline tests cover validation, stale/duplicate projection behavior, privacy and
disabled runtimes. An isolated PostgreSQL contract covers provenance, permission,
budget/lease fences, rejection/version/delete tombstones and rebuild queueing.
The explicit hosted fixture is normally one generation and no embeddings. It
measures one annotated synthetic extraction, removes only one fixture projection
to prove rebuild, and verifies old-event/deletion behavior. Live results are
pending and must not be inferred from mocks or a successful migration.

Primary driver references inspected during implementation:
- https://neo4j.com/docs/python-manual/current/transactions/
- https://neo4j.com/docs/python-manual/current/connect-advanced/


## Explicit local transport repair after hosted diagnosis

The user-run routed diagnostic failed after DNS/TCP recovered; same-host direct
bolt+s with server-selected home database passed actual graph and schema reads.
Both modes verify certificates and authenticate to the same configured Aura host.
Added typed ENGRAM_NEO4J_TRANSPORT=routed|direct (default routed), and explicitly
selected direct in the ignored local configuration based on that evidence.
The saved NEO4J_URI is preserved. Worker, schema setup and live validation all
use the same selected mode. Read-only diagnostics explicitly select their test
mode rather than silently following the runtime override. No automatic fallback.
Direct mode lacks driver routing/failover; unavailable service leaves bounded
recoverable jobs, not a transport downgrade. Actual schema writes and the full
live projection/rebuild checks are still pending; read success alone is not proof
of write privileges or pipeline correctness.


## Atomic worker execution and connection lifecycle - 19 December 2026

A later worker attempt reported database-selection rejection while the single-
connection rollback diagnostic executed all seven saved snapshots successfully.
That does not establish a specific driver or service defect. To reduce connection
and transaction handoffs, the worker now owns one reusable driver/pool, verifies
constraints once, and opens a fresh session for each single atomic snapshot query.
Metadata reads and writes do not share a session. The live runner uses the same
client lifecycle. A fault closes the client before bounded later recovery.

The fixed query acquires the fact write lock, checks revision, applies the full
snapshot/tombstone and returns the applied revision in one transaction. Its result
is explicitly consumed before PostgreSQL acknowledgement. Empty results represent
an ignored duplicate/older event. No application- or driver-level automatic
transaction retry is enabled. TLS/transport, source authorization, canonical facts,
lease fencing and quota policies do not change.

Fixture recovery first EXPLAINs the new query against the configured graph. If
planning fails, no queue entries are reset. The exact provider-side cause and
native replay/rebuild success remain unconfirmed until the resumed live check.

References checked for this change:
- https://neo4j.com/docs/operations-manual/current/database-internals/concurrent-data-access/
- https://neo4j.com/docs/python-manual/current/query-advanced/

## Explicit HTTPS Query API transport - 19 December 2026

Native HTTPS diagnostics passed graph read (six global EngramFact nodes) and both required constraints using the existing database credentials. Routed Bolt remained unavailable and direct Bolt graph selection was intermittent. This isolates a working password-authenticated HTTPS path, not the exact root cause of the Bolt failures.

Added an explicit https mode to the existing worker-only transport selection. It targets the same allowlisted Aura host, requires the confirmed explicit database, retains certificate verification and Basic database authentication, and uses the existing httpx2 dependency with no redirects, environment proxies, automatic retries or fallback. A narrow plain-JSON Query API client avoids the new SDK HTTP preview interface. Fixed parameterized Cypher, canonical PostgreSQL, evidence and leases remain unchanged. Each snapshot is one implicit transaction; only a fully received 202 response without errors and with the expected revision (or a valid empty stale-event result) is acknowledged. Network ambiguity is left to fenced outbox replay.

Responses are bounded to 256 KiB/1000 rows; client network timeout is 15 seconds. Neo4j 5.27 Query API does not offer the newer server maxExecutionTime field; a client timeout is not proof the server cancelled a query. Revisions/tombstones still protect uncertain commits. No migration, new account, new dependency, model call or paid resource is needed. HTTPS reads succeeded; actual writes/replay/rebuild/cleanup must still pass live validation.

References: https://neo4j.com/docs/query-api/current/query/ and https://neo4j.com/docs/query-api/current/authentication-authorization/ .
