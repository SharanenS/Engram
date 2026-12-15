# Phase 03: document ingestion

Status: user accepted the functional workflow, Knowledge redesign and Settings
loading experience on 15 December 2026. Ready for the manual Git checkpoint;
hosted CI and merge remain pending. The approved master specification is unchanged.
Observations below are chronological; the final acceptance supersedes earlier
setup and browser-review pending notes.

## Implemented scope

- PDF, DOCX, Markdown and UTF-8 TXT uploads with an initial 10 MB limit, private
  immutable originals and generated workspace/source/version object paths.
- Searchable, paginated Knowledge library; honest upload/queued/processing/parsed,
  blocked, failed and capacity-paused states; versions, extracted chunks, locations,
  hashes, original download, explicit visibility, retry and confirmed deletion.
- Private-to-creator by default. Workspace members receive shared originals only
  after successful parsing. Owner status does not reveal another member's private
  source. Duplicate unchanged current content is reused within its authorized scope.
- Normalization and structure-aware chunks: 500 estimated-token target, initial
  75-estimate overlap, 800 ordinary estimate cap. Actual Gemini token counts and
  retrieval evaluation start in Phase 04. A parsed document is not AI-indexed.
- A canonical PostgreSQL leased queue, three automatic attempts, delayed transient
  retries, bounded manual retries, stale-lease recovery, claim token/version fencing,
  revocation checks, transactional chunk writes and deletion invalidation.
- Private Storage API cleanup with absence confirmation; failed cleanup remains
  durable and can be requeued by the dedicated worker after repair.
- No Gemini calls, embeddings, graph changes, SMTP setup, paid services or Git writes.

See ADR 0003 for boundaries, resource limits and the worker's restricted identity.

## Settings latency follow-up

Revision 0004 supplies one canonical Settings context query. Layout and page share
request-local context. Proxy refreshes transport credentials without redundant
identity verification; FastAPI still verifies the identity and SQL still checks
live membership/revocation. Provider transport connections are pooled without
shared authorization headers or forwarded provider cookies. Speculative sidebar
prefetch is disabled. The new path has one identity request and one SQL RPC,
confirmed by a route test, with safe Server-Timing headers on the backend.

This removes known waits; it does not establish a measured live navigation p95.
The user's first-click Settings review remains required after migration/restart.

## Local evidence

- 61 backend tests passed; one native PostgreSQL-service test skipped locally.
- Both exact SQL role/RLS contracts passed in isolated PGlite 0.6.3 PostgreSQL/WASM,
  including Settings owner/member boundaries, private object paths, public-bucket
  rejection, source isolation, dedup, stale/missing fences, recovery, sharing,
  deletion during work, cleanup authorization and revoked worker access.
- These tests use fake managed auth/storage schemas inside rollback-only fixtures.
  They do not write Supabase Storage metadata or prove hosted Storage behavior.
- Strict Python types and Ruff checks passed. Ten frontend security/body-boundary
  tests and strict TypeScript passed. Biome reports non-blocking
  CSS specificity warnings. Production build and final secret-scan results are
  appended after completion.
- Locked Python dependency audit reported no known vulnerabilities. No new frontend
  dependency was introduced. No percentage coverage or live performance claim.

## One-time private setup

Credentials must stay with you. Never paste passwords, tokens or connection
strings into chat. Existing database trust configuration remains unchanged.

1. In the Engram Supabase project, open **Storage** and create a bucket named
   `engram-documents`. Keep **Public bucket OFF**, set the maximum file size to
   **10 MB**, leave object versioning disabled, and leave MIME restrictions unset for the initial binary-transfer
   API. The backend inspects supported formats itself. Do not upload through the
   Supabase dashboard; the app creates authorized object paths.
2. Open **Authentication → Users → Add user → Create user**. Create the dedicated synthetic
   identity `engram.worker@example.com` with a unique password and **Auto Confirm
   User** enabled. Do not invite it to any workspace. This is a background-service
   identity; never reuse your own account or the A/B browser-test users.
3. Privately add to the ignored root `.env`:

   ```dotenv
   ENGRAM_WORKER_EMAIL=engram.worker@example.com
   ENGRAM_WORKER_PASSWORD=YOUR_NEW_WORKER_PASSWORD
   ```

4. Apply the reviewed forward migrations and grant only that synthetic worker:

   ```powershell
   .\apps\backend\.venv\Scripts\python.exe scripts/development/phase03_setup.py --apply --enable-worker
   ```

   The setup helper verifies migration history, private bucket/file limit and the
   worker's confirmed identity with zero workspace memberships. It never creates
   accounts, changes passwords or touches Storage object records. Failure rolls
   back its migration/grant transaction. A run without `--apply` changes nothing.

If the agent environment still blocks native database transport, run this single
setup command in your own PowerShell terminal. Do not weaken TLS or bypass network
restrictions. Repeated setup attempts are not a substitute for diagnosing a failure.

## Run and review

Stop existing API/web terminals before updating dependencies or replacing the
running build. The agent installs/builds/checks routine changes where permitted;
these are the reproducible commands, not a request to repeat all checks manually.

```powershell
.\.venv\Scripts\uv.exe sync --project apps/backend --locked --python .\.venv\Scripts\python.exe --no-python-downloads
.\.venv\Scripts\python.exe scripts/development/run_phase03.py build
```

Use three separate terminals:

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase03.py api
```

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase03.py web
```

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase03.py worker
```

The launcher passes worker credentials only to the worker, SMTP only to the API,
and public Supabase configuration to the web. API and web run on 8001 and 58240.
Use http://localhost:58240 consistently. Idle worker polling backs off to at most
60 seconds; the library polls only while visible and work is pending. For a
single deterministic demo after upload, run `worker --once` instead of the loop.

## Exact manual checks

1. From the assistant, click Settings on the first visit and again after returning.
   Confirm immediate reaction and report roughly how long its content takes.
   Repeat after a refresh. A spinner alone does not establish the latency fix.
2. Open Knowledge. Upload `docs/examples/synthetic-incident.md`, confirm the
   development-data checkbox, and keep visibility **Private to me**. Observe
   actual Queued → Processing → Parsed states with the worker running. Open it,
   inspect headings/text/chunks/version, and download its original.
3. Upload the unchanged file again: it should reuse the existing source/version.
   Choose **Upload new version**, change one synthetic sentence in a copy and
   upload it. Inspect both versions and their correct original filenames.
4. Test a public/synthetic PDF, DOCX and TXT. An executable/unsupported extension,
   over-10-MB input or malformed file must be rejected. Scanned-only PDFs should
   report no readable text; there is no OCR. A synthetic credential-like value
   must block processing without printing that value in errors or logs.
5. In a second verified workspace-member account, the private source must be
   absent. Share it explicitly; the member should then see the parsed source.
   Another workspace and a removed member must not access it. Make it private
   again and check loss of access on the next request.
6. With the worker stopped, accept an upload and restart the worker: the durable
   job should finish. A hard crash during a claim is recoverable after its
   90-second lease, with three attempts maximum. Do not repeatedly kill it as a
   substitute for the automated fence/recovery tests.
7. Delete a test source using the confirmation. It must immediately disappear
   from authorized detail/original reads. Let cleanup run, then confirm the
   corresponding generated object paths are absent from the private bucket.
   No secret object URLs or credentials need to be shared in chat.

If cleanup exhausts attempts, repair the service first, obtain its job UUID from
setup-only processing diagnostics, then run the restricted worker recovery:

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase03.py worker --retry-cleanup JOB_UUID
```

## Limits and phase gate

Windows parsing has bounded format sizes, decompression/structure, XML nodes,
runtime and output. It is not a full OS sandbox or malware scanner. Secret
detection is heuristic and development data must remain public/licensed/synthetic.
Advanced tables, OCR, model tokenization, AI indexing and retrieval are later work.
Failed cleanup may retain an inaccessible original until repaired; no false purge
success is shown. Capacity limits track app originals and database size, not the
entire provider account or every bucket. No public-hosting claim.

Hosted migrations/bucket/worker login, full Storage/JWT integration, first-click
navigation timing, final browser approval and hosted CI remain pending. Phase 04
has not started. No automatic staging, commit, push or merge.


## Final local validation

Production webpack build passed with two workers and dynamic protected routes.
The Windows pre-created-output-directory/temporary cleanup workaround was used;
normal cleanup settings were restored afterward. No lint/type checking was skipped.
Gitleaks scanned 149 Git-visible files and found no leaks. Strict mypy passed for
both Windows and Linux targets. Locked dependency audit found no known issues.
No hosted migration, worker grant, bucket creation, live import or user browser
approval is claimed. Setup still needs the user's private credential entry.


## Hosted setup observation - 15 December 2026

User-run phase03_setup.py --apply --enable-worker reported PASS: forward
migrations committed, private bucket verified and dedicated worker enabled.
Locked project sync subsequently passed after old processes were stopped.
The updated API readiness and public login page returned HTTP 200. A real
worker --once run authenticated and completed its queue check with exit 0;
this confirms its identity/grant/RPC path, not a completed document import.
The API, frontend and worker were started for the user's browser review.
Actual source upload/parsing/download/deletion, isolation and Settings latency
remain unverified until that review. No AI or email requests were made.


Runtime correction: agent-launched web and worker later terminated when outbound
Supabase HTTPS was blocked by execution-environment policy. Earlier HTTP 200 and
worker-exit-0 results were startup observations, not sustained availability.
User-owned PowerShell launchers are needed for the live review. No network/TLS
restriction was bypassed, and no end-to-end import success is claimed.


User review update (15 December 2026): all eight Phase 03 functional browser
checks reported working. Settings navigation still waits several seconds for
authorized context; performance remains open. Knowledge library visual refinement
requested: themed document cards, upload controls and a viewport-centred dialog.

Knowledge visual refinement completed: themed document cards and status badges,
search toolbar, empty-state upload action, refined buttons, file preview and
privacy radio cards. Native modal explicitly uses fixed inset and auto margins
for viewport centring with bounded scrolling on small screens. No added packages
or provider calls. Strict TypeScript, 10 existing web tests and production
webpack build passed; Biome reports CSS specificity warnings, no blocking errors
after import organization. Visual acceptance remains with the user.


Settings loading refinement (15 December 2026): synchronous Settings page
structure with a Suspense boundary and route-specific section placeholders
replaces the generic workspace loader during in-app navigation. Forms and
membership data still render only after the existing fresh authorization checks.
No cross-request data cache, speculative provider calls or new dependencies.
This improves rendering feedback; provider latency has not been measured or
claimed eliminated. User repeat-navigation and refresh verification is pending.


## Final user acceptance - 15 December 2026

User reported all eight requested functional browser checks working, accepted the
Knowledge redesign, and accepted the revised Settings loading experience after
the requested frontend restart/check. Hosted setup and live browser review are
therefore complete according to user reports. Settings acceptance concerns the
experience; no measured navigation p95 or elimination of provider latency is
claimed. Latest strict TypeScript, targeted component checks and production build
passed. Hosted CI/native PostgreSQL checks and manual merge remain pending.
Automatic invitation email configuration is a retained Phase 02 limitation.
Phase 04 has not started. No agent staging, commit or push.

Final checkpoint scan: Gitleaks checked 151 Git-visible files (ignored local
credentials excluded) and found no leaks.
