# Phase 09: read-only GitHub integration

Status: implementation prepared on feature/phase-09-github-integration from
accepted Phase 08 merge d6b7de8. Not accepted or ready to merge. No agent-side
GitHub or Gemini requests, provider configuration changes or Git writes.

## Implemented

- Owner-bound GitHub App OAuth/PKCE, explicit selected public repositories and
  repository-scoped read-only installation tokens.
- Signed bounded webhooks, durable delivery deduplication and fenced sync jobs.
- Private canonical file/commit/issue/PR/comment revision snapshots, source
  locators, component mapping and incremental revision checks.
- Integration setup/status controls, explicit sync and themed disconnect dialog.
- Current provider-access expiry, scope narrowing, revocation invalidation and
  asynchronous original cleanup through the established document worker.

Architecture and coverage limits: [decision 0009](../decisions/0009-read-only-github.md).

## Checks and unresolved gates

User native locked dependency installation passed: 114 resolved packages,
including PyJWT 2.15.1, cryptography 51.0.1, cffi 2.1.1 and pycparser 3.12.
No frontend dependencies were added. Installation is not an advisory audit.

Local embedded PostgreSQL migrated 0002-0011 and passed isolated Phase 02-09
authorization contracts. Phase 09 covers ownership, one-use state, bridge
authorization, private imports, stale leases, deduplication, access expiry,
revocation and cleanup admission. Native PostgreSQL/Storage remains a separate
gate. Backend lint/types and final SQL check outcomes are recorded separately in
PHASE_09_LOCAL_RESULT.json.
Backend lint/format and strict Python types passed; changed frontend files pass
lint/format. The Git-visible snapshot secret scan found no leaks in 279 files.

Automatic approval review rejected the backend runtime tests, frontend tests and
frontend typecheck because it detected outbound Application Insights HTTPS
connections that could transmit unapproved test/environment metadata. The runs
were stopped; they have not been retried through alternate execution. The
origin of that connection is unproven. No runtime-suite pass or frontend build
pass is claimed. The user chose to keep telemetry blocked and use clean hosted
CI before merging. A manual draft Git checkpoint is required to run that CI;
it does not accept the phase or authorize merging.

The workflow installs/audits locked dependencies separately, then runs quality
checks under a dedicated unprivileged UID with IPv4/IPv6 egress denied except
for the synthetic local PostgreSQL service. A clean environment disables tracing
and carries no App, model or repository secrets. The hosted firewall setup and
the complete checks still require a successful hosted run.

The user's first hosted screenshot shows dependency installs/audits succeeded,
but the isolated check user could not traverse the runner workspace path. Tests
had not started. The CI helper now grants that UID search-only ACLs on workspace
ancestors, restores their original ACLs on exit and checks workspace readability
before invoking the suites. Provider/telemetry egress restrictions are unchanged.
The next hosted run passed the external TCP-denial probe, lint, formatting and
strict Python types. Backend tests reached 233 passed and two failed (all fourteen
GitHub provider unit cases passed). Frontend checks had not started. The failures
were an old configuration test matching field names containing `secret`, and
Alembic treating `:true` inside a JSON literal as a bind parameter. The assertion
now checks actual sensitive values and masking. Migration 0011 uses literal driver
SQL online and escapes text-parser colons for offline rendering, with an offline
JSON-preservation assertion. Both repairs require a new hosted run; no complete
backend, frontend or phase pass is claimed.

Native migration 0011, real App authorization, real signed delivery, bounded
ingestion/revisions, browser review and dependency advisory checks remain open.
No live validation report is fabricated. Model requests are unnecessary here.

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
   Set **Callback URL** to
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

8. Start three terminals from the Engram root:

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
