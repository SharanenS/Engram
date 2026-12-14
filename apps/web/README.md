# Engram web foundation

Next.js/React landing page in the approved dark neutral/indigo direction. This is
the Phase 01 scaffold; sign-in, chat, navigation, graph and source integrations
are not implemented here. It makes no provider requests and loads no remote fonts.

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
workspace symlink is required.

Production headers disable framing and MIME sniffing and restrict unused device
permissions. These are baseline headers, not a completed authentication or CSP
design. Phase 02 introduces the approved application shell and authorization.
