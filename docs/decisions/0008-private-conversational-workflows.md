# Private conversational workflows

Status: implementation prepared for Phase 08 from merge 8df5885. The approved
master specification is unchanged. Release 1 acceptance is pending native checks,
browser review and hosted CI/audit.

PostgreSQL stores per-user/per-workspace conversations, turns, feedback and minimal
workflow checkpoints. A workspace owner or another member receives no special chat
access. Tables have RLS enabled and no application table grants; the authenticated
command function checks live identity, membership and conversation ownership on
every command. Deletion cascades through turns/checkpoints and feedback.

Historical assistant evidence is resolved against current canonical source ACLs,
latest version and hashes inside the database RPC itself. If any cited evidence is
unavailable, the answer is redacted. Source text is rehydrated rather than trusted
from a saved snapshot. Browser history refreshes on focus and every visible minute;
already viewed information cannot be recalled from a reader's memory or clipboard.
Saved user questions remain the user's private input; they never become shared
organizational memory. Direct raw assistant table access is denied.

LangGraph provides a fixed, read-only intelligence workflow: authorize/context,
retrieve, evaluate, up to two lexical-only refinements, synthesize, validate/save.
There is no shell, URL fetch tool, model-written SQL/Cypher or source mutation tool.
Simple questions retain one retrieval query and at most one answer-generation
request. Explicit complex mode accepts three to five semicolon/newline-separated
subquestions, bounded to five query embeddings and one generation request. It is
off by default. Exact-identifier misses cannot be removed by refinement. All calls
use the existing consent, source-readiness and atomic quota gateway; no provider
retry or paid fallback is introduced. Limits are ceilings, not promises of quota.

Follow-up retrieval includes at most two earlier user questions whose supporting
evidence remains accessible, within a 1,200-character query. It does not promote
assistant quotes into verified facts. This bounded context can help pronouns/topic
continuity but is not an LLM rewrite or a general reasoning-quality guarantee.

The workflow targets 45 seconds and checks time/cancellation/access between nodes
and subqueries; an in-flight gateway request has its existing 20-second timeout.
The recursion ceiling is 16. Checkpoints hold stage and at most eight authorized
version/ordinal/hash identifiers, not prompt text, vectors or serialized Python
objects. An atomic request UUID prevents duplicate execution. Only pre-provider
or retrieved checkpoints resume, with current authorization; retrieved context is
rebuilt without another embedding. Generating/retrieving/validating states are
uncertain and cannot replay. No background auto-resume exists. The two-minute
stale-run window prevents concurrent admission during normal bounded execution.
LangSmith tracing is explicitly disabled around the workflow; the launcher also
strips external tracing settings. Checkpoints use the existing PostgreSQL RPC,
not an unsafe serialized LangGraph state store.

SSE streams actual completed workflow stages, followed by a fully validated and
privately committed result. Raw model tokens are never exposed before citation
and authorization checks. Stopping cancels subsequent stages; a provider call
already transmitted can still finish and count toward quota. Regeneration restores
a draft and requires another explicit send; it creates a fresh turn using current
evidence rather than reusing a generated-answer cache.

Private chat attachments reuse the validated Knowledge upload path: upload with
private visibility, select those sources in chat, then explicitly attach them.
Only the caller's own private source IDs are accepted. Attachments constrain the
conversation's retrieval; loss of any attachment blocks sending until updated,
rather than silently widening scope. Uploaded sources do not enter model context
until normal public/synthetic attestation, indexing consent and readiness checks.

Feedback is private and does not change graph review or source verification.
Explicit contribution is a manual reviewed handoff: revalidate and copy quotes,
review them, upload a separate document in Knowledge, and choose workspace
visibility explicitly. No chat message or generated answer is automatically shared.
Source text/code renders as escaped plain text with preserved line breaks.

Initial retention limits are 50 conversations per user/workspace and 100 turns per
conversation, with title search and 12-turn pages. New chats/turns pause at the existing 400 MB database headroom threshold. Delete/export through reviewed
copy as needed; no silent summarization or hidden unbounded memory is added.
