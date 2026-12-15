# Phase 02 authentication and app-shell review

Status: ready for a manual Git checkpoint with the review limitations below.
Hosted CI and merge acceptance remain pending. Phase 03 has not started.
Approved master specification v1.0 remains unchanged.

## Workspace-loading correction

User sign-in reached the app's generic workspace-loading error. Source inspection
found the PL/pgSQL UUID variable w conflicting with the workspaces row alias w
in snapshot's to_jsonb(w). An isolated PGlite 0.6.3 PostgreSQL/WASM reproduction
confirmed SQLSTATE 42702. The exact forward migration 0003_workspace_snapshot
successfully returned empty onboarding, populated workspace and profile states;
the expanded synthetic SQL tenant contract also passed. This is a local synthetic
reproduction, not access to the user's private account or a Supabase deployment.

The earlier Supabase SQL harness covered negative snapshot calls after revocation
but missed a successful snapshot. The PostgreSQL CI contract and SQL harness now
explicitly test successful empty/populated snapshots and saved profile preferences.
Historical revision 0002 remains unchanged. Revision 0003 preserves the function
signature, grants, authorization logic and all table/user/workspace data.

Application to Supabase is still pending because agent network/browser policy
prevents that private dashboard step. From a new PowerShell terminal in the repo:

```powershell
.\apps\backend\.venv\Scripts\python.exe scripts/development/phase02_database.py --apply
```

Then refresh the app; no application rebuild/restart or verification email is
needed for this SQL-only correction. Existing app/API terminals can stay open.

## Implemented

- Registration, email verification callback/resend, login, recovery/password
  update, refresh, logout and sign-out-all using Supabase Auth and supported SSR.
- Protected chat-first shell, six navigation sections, onboarding, workspace
  creation/switching, email-bound invitations, membership removal/leave, profile
  preferences and dark/light/system themes.
- Exact approved palettes, self-hosted Inter/JetBrains Mono, responsive sidebar,
  mobile drawer with keyboard focus handling, reduced-motion support and truthful
  unavailable states for later features. No simulated chat/ingestion/graph data.
- FastAPI verified identity and user-scoped Data API requests; canonical SQL
  membership/owner checks, RLS, invitation and session revocation controls.
- Two forward Alembic revisions, local development launch/check helpers, security
  tests and CI's isolated PostgreSQL service/tenant contract.

## Observed checks

- 26 backend tests passed; one local PostgreSQL-service test skipped because the
  agent cannot open native database connections. This is not counted as a pass.
- Ruff/security checks, formatting and strict mypy passed on application source.
- Four Node security tests passed: origin/CSRF, redirect safety, rate windows and
  streamed body bounds. Next typegen and strict TypeScript passed.
- npm audit and pip-audit reported no known vulnerabilities. Gitleaks scanned
  124 Git-visible files with no leaks found. Biome passed with five non-blocking
  CSS specificity warnings; these do not disable lint or type checks.
- Production webpack build completed with dynamic auth/protected routes, using
  two workers. The documented Windows output-directory/cleanup workaround was
  required locally; normal output cleanup remains in the committed config.
- Supabase PostgreSQL 17.12: complete migration and synthetic role/RLS contract
  executed in a rollback-only transaction. Tested cross-tenant reads/mutations,
  denied direct membership writes, wrong-recipient/replayed/revoked invitations,
  owner checks, live membership removal, session/global revocation and anonymous
  denial. Entire loaded SQL was verified through the editor. Rollback confirmed.
- Canonical Alembic migration then applied once through the existing signed-in
  Supabase console. Observed revision 0002_identity_workspace and five RLS-enabled
  tables. No persistent synthetic users, memberships or test workspaces created.
- Public Auth settings HTTP 200; API readiness HTTP 200; an unauthenticated
  workspace command returned HTTP 401. No real sign-in was automated.
- Both Node and Python provider HTTP transports returned 200 for public Auth
  settings. The live Data API rejected an anonymous workspace RPC with HTTP 401.

The SQL harness simulates trusted claims. Actual browser/JWT-to-RLS integration,
mail delivery and refresh/revocation UX still need the manual checks below.
Local checks do not establish hosted CI success or a guarantee of no vulnerabilities.
Automatic approval review declined opening the local app because the user reserved
browser review for themselves. No automated visual/authenticated browser review
is claimed. The app and API are started for that manual review.
During review, the agent-launched frontend later stopped when this environment
blocked outbound access to the configured Supabase HTTPS origin. The local server
was restarted and reported Ready. Auth requests from that review process remain
subject to the environment's network policy; no restriction was bypassed.
The user's subsequent registration attempt confirmed the same network-policy
termination. Repeated agent restarts cannot resolve it. Agent API was stopped to
free port 8001; the next review step is explicitly user-started API/web terminals
using run_phase02.py, or an authorized environment network-permission change.
No registration success, email delivery or authenticated review is claimed.

## Provider configuration and budget

Confirmed signup and email confirmation enabled; anonymous/social login disabled.
Added exactly these development callback URLs, without wildcards:

- http://localhost:58240/auth/callback
- http://localhost:58240/auth/callback?next=/reset-password

The existing Site URL remains http://localhost:3000; app requests specify the
allowed callback explicitly. No billing setting, paid upgrade, Azure resource,
AI request or automated email send occurred. Supabase's built-in sender is limited
to project-organization team email addresses and two emails/hour across the
project. Preserve that allowance for one verification and one recovery test;
avoid repeatedly clicking resend. Do not disable confirmation to bypass testing.
Sources: https://supabase.com/docs/guides/auth/auth-smtp and
https://supabase.com/docs/guides/auth/rate-limits (checked 15 December 2026).

## Manual browser checklist

Use http://localhost:58240 (the canonical origin, not its 127.0.0.1 alias).

1. Register using your Supabase organization-team email and a new test password
   of at least 12 characters. Open the verification email in the same browser
   used to register (PKCE). Check clear errors for invalid/expired links.
2. Sign in, create a clearly named test workspace, and confirm you land in the
   assistant shell. Later features/composer should be marked unavailable.
3. Open all six sections. Resize below 640px, at tablet width and desktop.
   Check drawer open/close/Escape/keyboard focus, labels and absence of overflow.
4. In Settings, save a display name and each theme; refresh to verify persistence.
   Create a second workspace and switch between them.
5. With a second verified test identity, create and explicitly share an invitation
   link. Verify correct-email acceptance, replay/wrong-account denial, member
   restrictions and immediate loss of access after owner removal.
6. Sign out; the old app tab must lose protected access. Test sign-out-all in two
   browser sessions. Account switching must not reveal the previous identity's
   workspaces. Exercise refresh after access-token expiry when practical.
7. Use one password recovery email, open it in the initiating browser, change
   the password yourself, and verify old/new credentials and session revocation.

Do not share passwords, email links or cookies in chat/screenshots. Report which
checks passed or failed. After fixes/review, stage/commit/push manually and require
hosted checks to pass before merging. No Git staging/commit/push was automated.


## Latest review checkpoint - 15 December 2026

The user reports other reviewed features are okay and confirms recovery email
now arrives. This confirms link receipt, not by itself password-change completion,
all negative authorization cases, token-expiry refresh, or email deliverability.
Earlier pending observations above are historical, not claims of current failure.

Changes after browser feedback:
- Settings now has navigation/loading feedback and streams account/preferences
  separately from people/invitations. The backend verifies identity once for a
  batched settings read and overlaps independent authorized RPCs. There is no
  cross-request authorization cache. The user still observes delay; do not claim
  it resolved. User explicitly deferred this to the next phase.
- Workspace switching uses a themed keyboard-accessible disclosure/popover with
  current-workspace indication, one focus ring, busy feedback and error handling.
- Assistant content is constrained to the available viewport, with tighter gaps
  on shorter screens and internal scrolling only when content needs it. Existing
  chat appearance and content are retained; final visual approval is user-owned.
- Callback handling distinguishes exchange/transport/recovery outcomes and
  supports an already verified session for repeated signup links. An existing
  session cannot replace a successful recovery exchange. The UI no longer
  assumes every callback failure means the account/link is invalid or expired.
- Recovery/resend now inspect provider errors, report rate limits/service failure,
  and distinguish request acceptance from confirmed delivery.
- Invitations refresh the list after creation and include a copy-link control.
  Optional SMTP sends use verified TLS/STARTTLS, bounded timeouts, no retries,
  no paid fallback, and a five-attempt/hour local-process guard. SMTP acceptance
  is not proof of inbox delivery; failed/unconfigured sends retain manual sharing.

Authorized read-only Supabase inspection confirmed custom SMTP disabled. No
provider settings were changed. SMTP credentials have not been configured or
requested in chat; no invitation delivery is claimed. Auth email delivery and
application invitation SMTP are separate configuration paths. A localhost link
is usable only where that development origin is reachable; external sharing needs
an accessible deployment URL.

Next-phase first task: reproduce the Settings delay on the running build, measure
navigation/proxy/context/Auth/RPC timing, remove remaining unnecessary waits while
preserving current authorization, and repeat the user's first-click browser test.
This is deferred review work, not a new approved scope or architecture change.

Latest local checks: 33 backend tests passed across the complete run plus the
new settings/authorization tests; one native PostgreSQL-service test remains
skipped locally. Nine frontend security/callback tests, strict TypeScript, Ruff
and strict mypy passed. Production webpack build passed after excluding the ignored alternate build
output from TypeScript inputs; no application types were skipped. The normal
output cleanup configuration was restored after the Windows directory workaround.
Gitleaks scanned 133 Git-visible files and found no leaks. Hosted CI remains pending.
Automated mail tests use synthetic adapters and make no external sends.
