# T-I1-06 Integration of the full stack

Complexity: standard
Depends on: T-I1-02, T-I1-03, T-I1-04, T-I1-05

## Goal

All five services run together from `make up` with the start order, limits and
health checks of `docs/design.md`, and the page shows live candles and markers.

## Allowed paths

`deploy/**`, `Makefile`, `tools/**`, and defect fixes in `services/**` limited
to what integration reveals. Each service fix is listed in the report.

## Deliverables

1. Complete `deploy/compose.yaml`: dependency conditions on health, memory and
   CPU limits, restart policy `unless-stopped` for long-running containers and
   `no` for `kafka-init`, a private network, only `web` published on
   `127.0.0.1:8080`, read-only root file system where the service allows it,
   `no-new-privileges`.
2. `make up` waits for readiness with a 180 s timeout and prints which
   container is not ready on failure.
3. A short operator README at the repository root: prerequisites, the Makefile
   targets, configuration variables, how to read logs, troubleshooting of the
   three most likely failures.

## Verification

- `make clean && make up` exits 0 within 180 s on the target laptop.
- Manual check in a browser: candles move, a marker appears on every fifth
  candle.
- `make measure` after 5 minutes: no container above its memory limit.
- `docker compose ps` shows only `web` with a published port, bound to 127.0.0.1.
