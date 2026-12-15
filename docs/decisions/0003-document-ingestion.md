# ADR 0003: Private document ingestion and durable processing

Implements approved Phase 03, ING-01 through ING-12. No model calls, vectors,
graph writes, OCR, advanced table extraction or conversational features are added.
The master specification remains unchanged.

The original uses the private engram-documents Supabase Storage bucket. Generated
workspace/source/version paths have no user-controlled path component. Uploads
default to private-to-creator; sharing is explicit. Workspace ownership alone does
not reveal another member's private documents. Source/version/chunk/job rows use
tenant-aware constraints and RLS. Both the original-download operation and Storage
policies authorize the source; download is reauthorized after reading its bytes.
There are no public or bearer signed-original URLs.

A canonical PostgreSQL leased queue is the approved fallback selected here. PGMQ
capability was validated in Phase 00, but it does not replace application lease,
version, cancellation or source-lifecycle invariants. This portable fallback lets
the exact ownership/recovery SQL run in the isolated PostgreSQL CI service without
installing queue extensions. No broker, Redis, Celery or alternate migration history.

Acceptance reserves an immutable version and job in one SQL transaction. Only a
confirmed Storage upload makes that job runnable. Incomplete uploads become
cleanup work after 30 minutes. Claims use SKIP LOCKED, a 90-second lease, random
claim token, monotonic fence and three automatic attempts. Stale settlement cannot
write chunks or resurrect deleted sources. Transient retries wait 30 seconds times
the attempt number. Manual parse/cleanup retries are bounded to three. Capacity
pauses are explicit and need restored headroom before manual retry.

The worker signs in as a dedicated synthetic Auth identity. A setup-only grant
enables narrow worker RPCs; it has no workspace memberships, direct table-write
grant, database password or service-role key. Storage grants it object access only
while a corresponding parse/cleanup lease is active. Revoking the grant prevents
further RPC and object access. Its email/password never enter the API/web process.

Parsing runs in a child Python process: 10 MB input, 25-second wall timeout,
200 PDF pages, explicit PDF decompression/structure limits, DOCX member/expansion
bounds, XML entity/DTD rejection, one million text characters and 1,000 chunks.
Macros, embedded DOCX objects, executables and unsupported archives are rejected.
Child socket use is disabled. POSIX also applies CPU/address-space limits; Windows
uses the format/output/time bounds without an OS-level address-space sandbox.
This is risk reduction, not an absolute malicious-file safety guarantee.

Chunks retain normalized text, ordinal, page/heading, section-relative offsets,
hash, parser version and sizing estimates. Target 500 estimated tokens, initial
75-estimate overlap, ordinary maximum 800; these are not Gemini tokenizer counts.
Actual token sizing and retrieval quality remain a Phase 04 benchmark. The local
secret detector is heuristic; detected credentials block chunk persistence/AI use.
It does not certify that arbitrary content contains no secrets or private data.

Deleting a source immediately tombstones access, fences parse work and removes
chunks transactionally. The worker removes each original through the Storage API,
confirms absence, then marks its version deleted. Failed cleanup remains durable;
an operator can repair configuration and requeue a specific failed cleanup job.
No direct Storage metadata mutations are used outside isolated test stubs.

The app reserves at most 500 MB of document originals and rejects new uploads at
400 MB measured PostgreSQL size; canonical chunk commits pause at 450 MB. These
do not measure other buckets or guarantee total provider capacity. One worker,
two concurrent uploads, 20 pending jobs/workspace, pagination and visible-tab-only
polling bound the initial workload. Empty worker polling backs off to 60 seconds.

Settings follow-up: remove redundant proxy verification, pool provider transport
without shared user authorization/cookies, disable speculative sidebar prefetch,
and fetch authorized snapshot/people/invitations with one SQL RPC. Every request
still verifies identity in FastAPI and current membership/revocation in SQL.
Only request-local React memoization is used. No measured live p95 is claimed.


Pending upload retries reuse the version intent and only finalize an already
present original after verifying its bytes and fingerprint. Each version records
its uploader, original filename and development-data attestation time. Shared
source owners can upload revisions with their own identity; making the source
private revokes other requesters' pending work. Deleted-version names/hashes are
removed after confirmed physical cleanup; abandoned uploads remain failed and
reuploadable. Parser children receive no worker/AI/SMTP credentials and discard
stderr. PDF active actions/attachments and DOCX automatic external resources are
rejected; hyperlink text is retained without fetching it.

Successful operational job records expire after 30 days during worker polling;
failed/paused work remains available for recovery. This does not delete retained
source versions or their originals.
