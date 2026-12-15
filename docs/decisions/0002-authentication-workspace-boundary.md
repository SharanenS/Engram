# ADR 0002: Authentication and workspace authorization

Within the unchanged approved Phase 02 scope, use the supported Supabase SSR
server client with PKCE and server-managed HttpOnly, SameSite=Lax cookies.
Production HTTPS uses Secure cookies; explicit localhost development uses HTTP.
The browser talks to same-origin Next route handlers. It does not receive a
service-role key, database owner password or JavaScript-readable auth session.

Next refreshes sessions through proxy.ts/getClaims. A cookie session transports a
credential but never authorizes a workspace. FastAPI verifies the actual JWT with
Supabase getUser and checks issuer, audience, expiry, subject, session ID, role
and verified email. Decoding a token alone is not verification. HTTPX2 performs
verified HTTPS, refuses redirects, bounds response size/time and makes no
application retries. Its SOCKS extra supports the existing local proxy environment.

PostgreSQL remains canonical. Application requests use the publishable key and
the user's JWT through PostgREST, never owner/service-role credentials. A narrow
command function implements transactional bootstrap/invitation operations with a
fixed empty search_path and explicit identity/ownership checks. Table writes are
not granted to authenticated users. All five new tables enable RLS. Helper
functions bypass recursive membership policies only to check the caller's live
membership; they do not accept an actor ID from the request body.

Keep ownership on the workspace row and a minimal membership relation. There is
no department/job-title hierarchy or role-specific dashboard. Invite tokens use
32 random bytes; only SHA-256 hashes persist, with an email-bound recipient,
48-hour expiry, single use and owner revocation. Links are explicitly shared by
the owner; no invitation emails are sent automatically. Invitation tokens may be
held briefly in the browser tab's sessionStorage to survive sign-in; auth access
and refresh tokens remain in HttpOnly cookies.

Application session revocation is checked in SQL on every command and RLS read.
Logout denies the current session before revoking its Supabase refresh capability;
sign-out-all adds a user cutoff before provider global sign-out. Existing provider
JWTs can remain cryptographically valid until expiry, but cannot access this
application after its revocation checks. Membership removal similarly takes effect
on the next request. Password updates also require a live application session.

Same-origin checks, bounded JSON streams and local request limits protect mutations.
These in-memory limits cover the current single-process local deployment; they
are not distributed rate limiting. New hosts/replicas require a separately tested
deployment configuration. Authentication pages and protected layouts render
dynamically; no user-specific pages or setup-time disabled state are prerendered.

Retain one Alembic history. Revision 0002_identity_workspace creates iam/workspace
schemas and the public RPC. The canonical offline Alembic SQL was tested inside
a rollback-only Supabase transaction, then applied through the signed-in SQL
editor because native PostgreSQL sockets were denied by the agent environment.
Confirmed revision and RLS status afterward. No alternate migration authority or
changes to the managed auth/storage schema were introduced by the migration.

Strict TypeScript 7 exposed auth-js 2.120.0's WebAuthn declaration override bug.
A version/SHA-256 guarded postinstall repair omits only the native toJSON member
from the interface being overridden. Runtime JavaScript is unchanged; strict
checks stay enabled. Passkey login is not implemented. Dependency upgrades must
review/remove the repair rather than silently applying it to unknown content.
