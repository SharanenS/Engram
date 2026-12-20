# Phase 09: read-only GitHub integration

Status: user accepted the scoped native/browser checkpoint on 20 December 2026.
Final hosted CI is required for the follow-up changes before merging. Phase 10
has not started. Branch: feature/phase-09-github-integration; baseline: d6b7de8.
The master specification, model caps and LKR 0 operating constraints are unchanged.
Git staging, commit and push remain manual. No agent-side Gemini/GitHub API calls.

## Delivered

- Owner-bound GitHub App OAuth/PKCE, explicit selected public/synthetic repositories
  and repository-scoped read-only installation tokens; tokens are not persisted.
- Signed, bounded, durable webhook receipts with delivery deduplication and a
  leased/fenced PostgreSQL sync queue.
- Private file, commit, issue, PR and comment snapshots with immutable revisions,
  component metadata, source locators and unchanged-revision checks.
- Integration connection/status/sync/disconnect controls; current-access expiry,
  source invalidation and asynchronous original cleanup.
- Readable search previews, exact-version source navigation and downloads,
  centered scrollable reader and formatted PR changes. Keyword search uses the
  current query; Ask assistant keeps bounded authorized conversation context.
- Opt-in webhook-only local receiver and safe operation/status/transport diagnostics.

Architecture and coverage limits: [decision 0009](../decisions/0009-read-only-github.md).

## Observed verification

User native lock/sync resolved 114 packages, including PyJWT 2.15.1,
cryptography 51.0.1, cffi 2.1.1 and pycparser 3.12. No frontend dependencies added.
Embedded PostgreSQL migrations 0002-0011 and isolated Phase 02-09 authorization
contracts passed. Latest local backend lint/format and strict types, changed
frontend lint/format and Python syntax inspection pass; exact counts are in
PHASE_09_LOCAL_RESULT.json. Final secret scan found no leaks in a 288-file
Git-visible snapshot. Runtime follow-up tests remain assigned to hosted CI.

The user supplied green foundation/secrets checks at fca8b42 after correcting
runner directory traversal, secret-value assertions and literal migration SQL.
That pass predates the later UI, search, receiver and diagnostic edits. Automatic
approval review had blocked local test/typecheck runs after detecting Application
Insights egress; the user chose clean hosted verification. CI runs check processes
under a dedicated UID with external IPv4/IPv6 denied, only the synthetic local
PostgreSQL service allowed, and tracing disabled. Dependency install/advisory
steps run separately. No latest-head hosted pass is claimed.

The following scoped provider/browser outcomes were supplied by user commands,
screenshots and confirmations using only SharanenS/engram-phase09-fixture:

| Check | Observation |
|---|---|
| Migration/configuration | Native apply and enable passed; App installation 195142961 |
| App authorization | Read-only Contents/Issues/PRs/Metadata; only fixture selected; connected callback |
| Initial ingestion | Success with four source records; private Knowledge/source inspection and keyword search passed |
| Incremental files | Unchanged sync retained README version; edited README gained a version and relayguardrevisiontwo was searchable |
| Issues/comments | Both imported; corrected independent keyword query and current source inspection passed |
| PR revisions | Three-line added-file patch advanced to four lines with relayguardprrevisiontwo; Version 2 inspected |
| Reader controls | User accepted centered layout, scrolling, download, exact-version navigation and formatted PR display |
| Real webhook | GitHub ping and issue_comment delivery returned HTTP 200 accepted; durable delivery UUID matched in native inspection |
| Redelivery | User confirmed HTTP 200 with no duplicate comment source or increased version |
| Disconnect | User confirmed new search returned no evidence; native read-only inspection found all nine fixture sources deleted and zero chunks |
| AI usage | Native inspection confirmed zero fixture AI reservations; no model requests needed by this pilot |

The live helper's final saved report is
[evaluation/reports/phase09_live_validation.json](../../evaluation/reports/phase09_live_validation.json).
It records the disconnected state. Earlier connected delivery inspection passed
for UUID bc4e515e-fc64-11f1-96d7-75b856ee4601, as supplied in the user's output;
the final helper invocation replaces its earlier report rather than preserving
an independent connected-state artifact. Redelivery is a user-observed outcome,
not an independently captured queue-generation comparison.

## Remaining gates and limitations

- Final hosted CI must cover all pending follow-up source/tests before merge.
- One sync paused with provider_unavailable and access freshness expired. One
  explicit sync after adding safe diagnostics recovered. The original cause was
  not captured, so it is not claimed fixed or classified. Automatic retries and
  access-expiry protections remain unchanged.
- Original files are removed asynchronously by the worker. Final object-absence
  verification was not performed; disconnect evidence invalidation was verified.
- This is a small public/synthetic pilot, not full history, sustained reliability,
  production authorization certification, complete patch coverage or prevention
  quality validation. No private commercial data or paid services were introduced.

## Service lifecycle after the checkpoint

Deactivate Webhook > Active in the GitHub App and save before closing the
receiver/tunnel. All five processes may then stop. The user was instructed to do
this; completion is not assumed. Evidence is already invalidated locally.
Cleanup jobs remain recoverable by the worker. A later webhook session needs a
new temporary URL, the receiver, API and worker. No tunnel runs automatically.

The setup/check instructions below are retained for reproduction. Do not repeat
successful setup or live checks merely to reproduce logs.

## Native setup, in order

Keep API, web and worker stopped during setup. Do not paste credentials into chat.

1. From the Engram root, prepare the database and private receiver credentials:

   ```powershell
   .\apps\backend\.venv\Scripts\python.exe scripts/development/phase09_setup.py --apply
   ```

   This applies migration 0011, generates missing secrets privately in ignored
   `.env`, and stores only the receiver credential digest in PostgreSQL. It makes
   no GitHub or AI calls and leaves the integration disabled by default.

2. In GitHub Settings > Developer settings > GitHub Apps, register a new App.
   Use an App name unique to you and your repository URL as Homepage URL.
   Set **Redirect URI (callback)** to
   `http://localhost:58240/api/github/callback`. Keep the browser on this same
   localhost origin when reviewing. No setup URL or post-install redirect is
   required. Do not request device flow.

3. Set repository permissions: **Contents: Read-only**, **Issues: Read-only**,
   **Pull requests: Read-only**, **Metadata: Read-only** (required automatically).
   Leave all other permissions unset. Subscribe to Push, Issues, Issue comment,
   Pull request and Pull request review comment, plus Repository lifecycle events
   if offered. Installation lifecycle events are handled too.

4. A live GitHub webhook requires a public HTTPS endpoint. Its path is
   `/api/github/webhook`, forwarded to the local web port 58240. Localhost cannot
   receive GitHub deliveries. Leave webhook activation off until a deliberately
   chosen free forwarding endpoint is available; do not buy hosting. When it is
   available, use the generated `ENGRAM_GITHUB_WEBHOOK_SECRET` from ignored `.env`
   in the App's webhook Secret field and keep SSL verification enabled. This
   exposes a receiver publicly, so configure the exact endpoint intentionally.

5. Generate the App private key and save it under ignored `.certs/github-app.pem`.
   Generate an App client secret. Put these values privately in root `.env`:

   ```dotenv
   ENGRAM_GITHUB_APP_ID=<numeric App ID>
   ENGRAM_GITHUB_CLIENT_ID=<App client ID>
   ENGRAM_GITHUB_CLIENT_SECRET=<App client secret>
   ENGRAM_GITHUB_PRIVATE_KEY_FILE=.certs/github-app.pem
   ```

   Keep generated webhook/receiver credentials unchanged. No GitHub personal
   access token is needed. The App private key is distinct from the client secret.

6. Create a small **public synthetic test repository** in your own GitHub account.
   Copy the two files under `docs/examples/github-fixture` into it using your
   manual Git workflow. Install your App on **Only select repositories**, choosing
   only this fixture. Record the numeric installation ID from its GitHub
   installation settings URL. Do not connect private company/student data.

7. Enable the reviewed configuration:

   ```powershell
   .\apps\backend\.venv\Scripts\python.exe scripts/development/phase09_setup.py --apply --enable
   ```

8. With the web process stopped, build the current frontend from the Engram root:

   ```powershell
   .\.venv\Scripts\python.exe scripts/development/run_phase09.py build
   ```

   The web launcher uses `next start`, so a new phase requires this local build;
   hosted CI does not update local `.next` output. After the build succeeds,
   start three terminals from the Engram root:

   ```powershell
   .\.venv\Scripts\python.exe scripts/development/run_phase09.py api
   .\.venv\Scripts\python.exe scripts/development/run_phase09.py web
   .\.venv\Scripts\python.exe scripts/development/run_phase09.py worker
   ```

   The Phase 09 launcher disables AI in these processes by default. Keep all
   three running during sync/browser checks. All may stop between sessions;
   after five minutes imported GitHub evidence becomes unavailable until worker
   access verification resumes. Ordinary document evidence is unaffected.

## Browser/provider checkpoint

Use synthetic account A (`engram.phase00.a@example.com`) and create a workspace
named **Engram Phase09 validation**. Its owner opens Integrations > Connect
GitHub, enters installation ID and exact `owner/repository`, leaves file scope
blank for this tiny fixture, assigns component `RelayGuard`, and confirms the
public/synthetic data choice. Authorize with the GitHub account that administers
the fixture. The callback must return a clear connected result without exposing
codes, tokens or secrets. Other workspace members cannot connect/disconnect.

Wait for sync completion. Knowledge should contain private parsed GitHub
sources; document keyword search for `RelayGuard` needs no AI consent or calls.
Inspect source context and revision locators. Repeating Sync should preserve
unchanged snapshots. Edit one fixture file manually upstream and sync: the
source should gain a new revision rather than rewrite its prior snapshot.

Create a synthetic issue/comment and PR manually in GitHub. Confirm bounded
ingestion after sync; update the PR head and confirm a new base/head snapshot.
The product must not create comments, approve, reject or merge anything.
Full patch coverage is not promised for provider-truncated patches.

For real webhook acceptance, enable the configured receiver, make one synthetic
upstream change and inspect the App's Recent deliveries. Copy its delivery UUID,
not its payload or secret. With the same exact repository name, run:

```powershell
.\apps\backend\.venv\Scripts\python.exe -I scripts/validation/phase09_live.py --inspect --repository YOUR_ACCOUNT/YOUR_FIXTURE --delivery DELIVERY_UUID
```

The helper only reads canonical metadata and reservation counts. It matches the
provider delivery UUID to its durable installation receipt; this does not by
itself establish complete ingestion or webhook coverage. The dedicated fixture
must have zero AI reservations. Redelivery must not duplicate processing.

Finally disconnect with the themed confirmation. Imported sources must become
inaccessible to search/evidence immediately; the worker removes originals
asynchronously. Verify:

```powershell
.\apps\backend\.venv\Scripts\python.exe -I scripts/validation/phase09_live.py --inspect --repository YOUR_ACCOUNT/YOUR_FIXTURE --expect-disconnected
```

Also verify ordinary private documents and existing conversations still work.
Record observed results before acceptance. Stop all three services after cleanup
if taking a break. Git staging, commit, push and merge remain manual.


## Webhook-only local forwarding preparation

A separate opt-in receiver is available via:

```powershell
.\apps\backend\.venv\Scripts\python.exe -I scripts/development/phase09_webhook_proxy.py
```

It listens only on 127.0.0.1:58241, accepts POST /api/github/webhook, forwards
bounded original bytes and the three GitHub verification/delivery headers only
to the existing API at 127.0.0.1:8001, and does not read .env. Other paths,
application pages and API documentation are not exposed through this receiver.
The API still verifies signatures and persists receipts. The helper starts no
tunnel and does not print request bodies or credentials. Mocked route/body tests
are prepared for final CI. Native GitHub forwarding was observed successfully.

For native testing, use Cloudflare's official Windows executable from
https://developers.cloudflare.com/tunnel/downloads/ and verify its version.
A temporary Quick Tunnel can be started deliberately in another terminal:

```powershell
cloudflared tunnel --url http://127.0.0.1:58241
```

No account or domain is required. The random public HTTPS URL forwards only to
the receiver above; append /api/github/webhook in the GitHub App Webhook URL.
Cloudflare carries these public/synthetic webhook payloads. Set the App secret
from the existing ignored ENGRAM_GITHUB_WEBHOOK_SECRET, enable SSL verification,
activate the hook and subscribe to the approved events. Never send the secret
or private key in chat or a URL. Keep API/worker/receiver/tunnel running during
the delivery check. Stop the tunnel and receiver with Ctrl+C and deactivate the
hook when finished; its temporary hostname changes after restart.

Use a GitHub-provided delivery UUID with phase09_live.py --inspect --repository
SharanenS/engram-phase09-fixture --delivery UUID to match durable receipt after a
real event. Check redelivery deduplication and then local disconnect. No live
delivery or tunnel activation has occurred from agent tools.

Live webhook receipt inspection subsequently passed for delivery
bc4e515e-fc64-11f1-96d7-75b856ee4601: current provider access, completed immutable
sync, private canonical parsed evidence, matching durable delivery and zero
fixture AI reservations. During subsequent checking, the repository remained
active and showed access expiry/provider_unavailable; the worker printed only
its generic pause code. Redelivery/disconnect have not been accepted.

GitHub client errors now carry fixed operation labels, safe transport categories
and optional HTTP status; worker diagnostics distinguish planning/snapshot/Storage
stages without printing URLs, IDs, tokens, bodies or exception messages. No
retry, fallback, permission or access-expiry policy changed. Lint and strict
source typing passed; mocked regression cases and the next explicit native
attempt still require verification. The original provider failure remains
unclassified until those diagnostic details are observed.
