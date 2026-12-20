# 0009: Read-only GitHub App ingestion

Date: 20 December 2026. Status: implemented locally; native/provider and runtime
verification gates remain open. Planning specification unchanged.

Workspace owners connect an explicitly selected public/synthetic repository
through a GitHub App. The App requests Contents, Issues, Pull requests and
Metadata **read-only** repository permissions, with no organization or account
permissions. OAuth identifies the GitHub user and verifies repository admin
access; it does not substitute for Engram workspace ownership.

The callback binds a ten-minute, single-use state to the Engram user, workspace
and Auth session. PKCE uses a challenge in PostgreSQL and an HttpOnly callback
cookie. OAuth tokens are not persisted. Installation tokens are narrowed to one
repository and retained only in worker memory. The App private key stays in an
ignored local file. A separate random server credential permits the narrow
database receipt/connect functions; only its digest is stored in PostgreSQL.

Webhook signatures are checked against bounded original bytes before parsing.
Only delivery identifiers, hashes, event types and provider IDs are retained;
delivery IDs deduplicate scheduling. The receiver acknowledges durable database
receipt, while the worker performs bounded reads. Repository writes, comments,
reviews, merges and workflow dispatch are not supported.

PostgreSQL remains authoritative. Imports become private Knowledge sources with
immutable revision snapshots and ordinary parsed chunks. Git blobs use immutable
SHAs; pull requests retain base/head and explicitly report unavailable patches.
Existing parser screening applies. Source text is untrusted data and is never
executed. Component mapping is owner-supplied metadata, not an extracted claim.
No embedding, generation or graph extraction is automatically requested.

Worker claims carry a lease and revision fence. Requeue/disconnect supersedes old
claims. A sync keeps prior ready evidence until a replacement snapshot commits.
Unchanged revisions skip content retrieval. Deleted upstream files are retired;
manual source deletion is not silently undone. Abandoned uploads enter the
existing cleanup queue. Original deletion remains asynchronous.

Current source access additionally requires an active connection/repository and
a provider access check no older than five minutes. File-scope narrowing applies
immediately. Successful jobs reconcile every two minutes while the worker runs.
Local disconnect and processed revocation events invalidate evidence immediately.
Missed provider events can leave a bounded access-check window; this is not a
claim of instantaneous external revocation. Stop the worker and imported evidence
fails closed after the check expires.

Pilot bounds: three repositories, five file prefixes, twenty selected text/code
files, five recent commits, ten recent issues, ten issue comments, ten review
comments and five pull requests per reconciliation. Trees over 5,000 entries,
oversize responses/files and unsupported content fail closed. This is bounded
incremental ingestion, not a complete history mirror. Rate limits pause work;
other provider failures require inspection rather than model retries.

Provider references:

- [GitHub App installation tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)
- [GitHub App user authorization](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-with-a-github-app-on-behalf-of-a-user)
- [Webhook validation](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)

Prevention warnings, Slack/Gmail ingestion and persistent third-party user-token
storage remain later phases. This phase does not change model caps or budgets.
