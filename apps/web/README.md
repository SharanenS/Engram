# Engram web

Next.js/React authentication and workspace shell in the approved dark neutral and
indigo direction. Phase 02 adds email/password auth, workspaces, navigation and
settings. Chat, graph, ingestion and integrations remain unavailable. Fonts are
self-hosted; no remote font service or AI provider is called.

From this directory with Node 24.15.0 (agent validation) or the Phase 00 validated
Node 22.23.4 installed:

```powershell
npm.cmd ci --no-fund --no-audit
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
npm.cmd run start
```

`dev` starts local development; `start` serves the production build. Both default
to 127.0.0.1:3000. For a busy port, use
`node run-next.mjs start --hostname 127.0.0.1 --port 58240`.
Do not stop unrelated processes just to reclaim a port.

The launcher disables Next telemetry for the child process without changing
global machine settings. `typecheck` generates Next route declarations before
strict tsc, including on a fresh checkout. Biome checks source lint and formatting.
The package lock is authoritative for this app; no root dependency install or
workspace symlink is required. Postinstall verifies a version/hash-guarded
auth-js declaration-only repair for TypeScript 7; runtime JavaScript is unchanged.

Production headers disable framing and MIME sniffing and restrict unused device
permissions. These are baseline headers, not a completed authentication or CSP
design. See the Phase 02 review for authorization boundaries and pending live checks.

From the repository root, serve the configured local production build with:

```powershell
.\.venv\Scripts\python.exe scripts/development/run_phase02.py web
```

Open http://localhost:58240 with API 8001 running separately. Use localhost
consistently; CSRF checks and callbacks require that exact origin. The launcher
exports only public Supabase configuration. Manual setup uses server-only
ENGRAM_SUPABASE_URL, ENGRAM_SUPABASE_PUBLISHABLE_KEY, ENGRAM_WEB_ORIGIN and
ENGRAM_API_ORIGIN. Never supply database owner/service-role credentials to this
app. Authentication/protected pages render dynamically; private data is not cached.


Phase 03 Knowledge supports private document import and inspection. Configure
the private bucket/worker/migrations before starting the updated app; follow
../../docs/development/PHASE_03_REVIEW.md. Parsed is not AI-indexed.


Phase 04 adds explicit AI activation, embeddings, vector retrieval and cited single-turn
answers. See [Phase 04 review and setup](../../docs/development/PHASE_04_REVIEW.md). The gateway defaults off; never pass the Gemini key to the web.

Phase 09 adds Integrations controls and server-only GitHub OAuth/webhook routes.
The browser receives no App private key, client secret or installation token.
See ../../docs/development/PHASE_09_REVIEW.md for local callback and public
webhook setup; real provider/browser verification remains pending.

Phase 10 replaces the Risk Alerts placeholder with a private review inbox,
historical records, activity and explicit check/review dialogs. Discuss in chat
prepares an unsent draft. Full runtime/type/build checks run in isolated hosted CI.
