# web

TypeScript, React, Vite; nginx at runtime (`docs/design.md`). Layers: `domain/`, `api/`, `ui/`.
Implemented by task T-I1-05; nothing is here yet, so `make lint-web` and `make test-web` report
"nothing to do".

## Toolchain convention (for T-I1-05)

The Makefile plugs a service in when `services/web/dev/Dockerfile` exists, so T-I1-05 needs no
Makefile change:

- `dev/Dockerfile`: toolchain image; build context is this directory, which is mounted at `/work`
  when the scripts run. Install locked dependencies outside `/work` (for Node: `npm ci` in `/`).
- `dev/lint.sh` (`make lint-web`), `dev/test.sh` (`make test-web`, unit and component tests, no
  network). `dev/integration.sh` (`make integration-web`) is optional.
- The container runs as the host user; use `/tmp` for caches.
- The runtime `Dockerfile` and nginx configuration are separate from the `dev/` files.
