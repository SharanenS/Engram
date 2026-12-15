# ADR 0004: bounded Traditional RAG baseline

Status: implemented for review; hosted migration, live evaluation and acceptance pending.
Approved master specification v1.0 remains unchanged.

Use the existing modular monolith and user-JWT PostgREST boundary. Migration 0006
adds pgvector embeddings, a separate fenced embedding queue and atomic AI budgets.
PostgreSQL remains the only authority. There is no graph, keyword/hybrid search,
agent workflow, persisted conversation history or generated-answer cache yet.

## Gateway and privacy

All application Gemini calls go through `engram.ai.GeminiGateway`. The REST adapter
uses a fixed HTTPS origin, explicit model/operation allowlist, verified TLS, a
20-second timeout, bounded response and no redirects, automatic retries, tools,
key rotation or paid fallback. A lightweight REST adapter avoids another SDK
dependency. LlamaIndex Core 0.14.26 provides the authorized retriever interface;
it is supplied explicit query embeddings and never initializes a default LLM.

Both runtime flags and database policy default to disabled. Enabling requires a
privately configured key, an explicit Free-tier declaration and setup-only policy
activation. This declaration cannot detect a project being upgraded later; the
account billing state must remain Free. Provider limits may be lower than our
application caps and other clients on the same project also consume quota.

Document indexing requires an explicit development-data/AI-transmission consent.
Each question also requires consent. Text is checked again for heuristic secret
patterns before any AI transmission. This is not comprehensive DLP: only public,
appropriately licensed or synthetic development data is permitted. Never use
customer/company confidential data. Do not infer privacy from the word “private”
in the source ACL: that controls application access, not Google's processing terms.

## Quotas

Model | Application RPM | Reserved-token TPM | Application RPD
--- | ---: | ---: | ---:
gemini-embedding-001 | 5 | 20,000 | 100
gemini-3.1-flash-lite | 2 | 30,000 | 20

These are conservative local policy caps, not observed account quotas. A locked
policy row serializes reservations across API/worker processes. A rolling minute
and Pacific-time provider day apply, with 10% global headroom, 50% per-workspace
and 25% per-actor daily request caps. Indexing receives at most 25% of embedding
requests per minute/day, reserving capacity for interactive queries. With the
default limits this means one indexed chunk per minute and five generation
requests per actor per day. Adjust only after account verification, not to evade
provider limits. No other AI project/key is created.

Reservations use serialized payload UTF-8 bytes plus a bounded output allowance.
This is a conservative upper bound, not a model token measurement. Unknown
outcomes retain their reservations; reported input/output counts remain nullable.
Successful settlements do not refund estimates. Actual counts are reported
separately and are not monetary billing evidence. Detailed reservations retain
90 days. Provider 429 pauses the model five minutes. Reservation rejection sends
no model request. Indexing resumes after a bounded pause, without busy polling or
consuming a provider-attempt allowance for an unsent request. Three automatic
provider attempts and three explicit manual retries bound each chunk job.

## Embeddings and authorization

The only initial space is `gemini-embedding-001:768:retrieval:l2:v1`. Document/query
task types differ appropriately. Reject wrong dimensions, zero/nonfinite vectors
and normalize L2 before storage/query. pgvector stores 768 dimensions; model,
normalization and task compatibility are encoded in the immutable space tag.

Index only the currently parsed version with a live requester membership and
source ACL. Worker claims require a dedicated grant and a current token/version
lease; reserve and complete recheck authorization. Cache reuse is restricted to
the same workspace/source and exact chunk hash; no cross-source cache is exposed.
Source deletion removes embeddings and their jobs transactionally. New versions
exclude old vectors from retrieval immediately; old version vectors may remain
for authorized reuse until source deletion/retention policy is applied.

Exact cosine search returns up to 20 authorized current-version candidates, no
HNSW. Select up to six distinct chunk hashes within a 14 KB text context. The
0.35 similarity cutoff is provisional and uncalibrated, never a confidence score.
Revalidate exact version/ordinal/hash before generation and again before output.
Permission changes discard output. Reopening citations rechecks evidence.

## Answers and evidence

The first baseline is deliberately extractive: Gemini selects relevant verbatim
passages into strict structured JSON. Each quote must be an exact substring of its
authorized chunk; invalid IDs/quotes discard the response. No model-written
paraphrase is presented as a verified claim. Empty, unsupported or conflicting
evidence should produce abstention. A valid quote proves textual provenance, not
that it correctly answers a question or resolves a contradiction: live relevance
and abstention evaluation remains mandatory. Sources remain unreviewed, not
human verified. Plain React text rendering prevents model/source HTML execution.

The citation drawer displays source/version/location and full chunk context.
Answers exist only on the current page, are not shared or cached, and have no
multi-turn memory. Returning focus or opening evidence revalidates access. Stop
aborts browser waiting; a provider request already sent may still count.

## Validation references

- [Gemini embeddings](https://ai.google.dev/gemini-api/docs/embeddings)
- [REST embedding API](https://ai.google.dev/api/embeddings)
- [Structured output](https://ai.google.dev/gemini-api/docs/structured-output)
- [Pricing](https://ai.google.dev/gemini-api/docs/pricing)
- [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
- [Provider terms](https://ai.google.dev/gemini-api/terms)
- [LlamaIndex retrievers](https://developers.llamaindex.ai/python/framework-api-reference/retrievers/vector/)

Official pages were inspected during implementation. They list the selected
models and Free pricing; the user's actual project tier/limits still require
private verification before activation. No live AI quality result is inferred
from mocked tests. See PHASE_04_REVIEW.md for actual evidence and remaining gates.
