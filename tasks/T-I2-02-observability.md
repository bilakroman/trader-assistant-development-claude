# T-I2-02 Observability stack

Complexity: standard
Depends on: T-I2-01
Can run in parallel with: T-I2-03 .. T-I2-08

## Goal

Prometheus, Loki, Alloy and Grafana run within their limits; container logs
reach Loki without the Docker socket; Grafana shows the provisioned dashboard.

## Allowed paths

`deploy/observability/**`, the entries of `prometheus`, `loki`, `alloy`,
`grafana` in `deploy/compose.yaml`, the `logging` options of every service in
`deploy/compose.yaml`, `deploy/.env.example` (observability variables only).

## Contracts

`contracts/README.md`, rule 8 (`/metrics`); metric names in `docs/design.md`.

## Deliverables

1. The four containers with pinned images, limits, health checks, volumes and
   retention of `docs/design.md`; Grafana and Alloy published only on
   `127.0.0.1` as listed.
2. GELF logging driver for every container; Alloy pipeline GELF -> Loki with
   labels `service` and `level`.
3. Prometheus static scrape configuration for every target of
   `docs/design.md`; a target that does not exist yet is simply `down`.
4. Prometheus web interface on `127.0.0.1:9090` with basic auth from
   `prometheus_web.yml` (account `admin`); the Grafana datasource uses it.
5. Grafana provisioning: datasources, the dashboard of `docs/design.md`
   (panels for metrics not yet produced show "no data"), anonymous access off,
   admin password from its secret file.

## Verification

- `make up` brings all four containers to healthy within the limits.
- Within 2 minutes Loki returns log lines of `market-data`, `gateway` and
  `kafka` by `service` label (query through the Loki API from a container).
- Prometheus `up` is 1 for `market-data`, `strategy-execution` and `gateway`
  once they expose `/metrics` (stub targets are acceptable before 03, 06, 07).
- `curl 127.0.0.1:3000` without credentials does not reach the dashboard; with
  the admin password the dashboard exists.
- `docker compose logs gateway` still prints lines (dual logging).
- No container mounts the Docker socket or `/var/lib/docker`.
- `127.0.0.1:9090` answers 401 without credentials and 200 with `admin`.
