# T-I2-09 Integration of the full stack

Complexity: standard
Depends on: T-I2-02 .. T-I2-08

## Goal

All 16 long-running containers run together from `make up` with the start
order, limits, networks, secrets and health checks of `docs/design.md`; the
page works end to end after login.

## Allowed paths

`deploy/**`, `Makefile`, `tools/**`, `README.md` at the repository root, and
defect fixes in `services/**` limited to what integration reveals. Each
service fix is listed in the report.

## Deliverables

1. Complete `deploy/compose.yaml`: dependency conditions, start waves, limits,
   restart policies, the three networks, read-only root file systems where the
   service allows it, `no-new-privileges`, published ports only as listed.
2. `make up` with the 300 s timeout and a clear message for missing secrets.
3. The Grafana dashboard shows real data for every panel.
4. Root `README.md` for the operator: prerequisites (Docker, `make`), first
   start (`make secrets`, `make set-password`, `make up`), where the Grafana
   password is, the Makefile targets, troubleshooting of the most likely
   failures (missing secret, port taken, slow first start on two cores).

## Verification

- `make clean && make secrets && make up` exits 0 within 300 s on the target
  laptop; `make compose-check` exits 0.
- Manual check in a browser: login, M1/M5/M15, start, markers, stop, reload,
  Grafana dashboard with data.
- `make measure` after 10 minutes with an active run: no container above its
  memory limit; result attached to the report.
