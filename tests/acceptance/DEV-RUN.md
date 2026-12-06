# The dev run of one service

`make acceptance-dev SERVICE=<service>` (`tests/acceptance/run-set.sh --dev <service>`) runs the acceptance of one
service on its permanent dev image (`docs/design-i6.md`, items 12 and 13; AC-I6-15). It is a mode of the set runner,
so the project, the trap, the journal, the summary and the removal are those of a set run.

## What runs

- The set of the service (the one `sets/<set>/set.env` whose `SET_SERVICES` names it) in its temporary project
  `ta-test-<set>`, as in `make acceptance-set`, plus two overlays: `deploy/dev/<service>.yaml` (the dev image
  `trader-assistant/<service>:dev` and the working copy of this runner mounted where the dev image needs it) and
  `sets/common/compose.dev-run.yaml` (the build taken away: the dev image is used as it is).
- Block `image-build`: the dev image is looked up by id, before and after; it is never built. The other images of the
  set (`kafka-init`) and the acceptance image are built as in a set run (normally a cache hit).
- Block `compose-check`: `compose-check --service` for each service of the set (not the stubs) on the configuration
  of the dev run: limits, health check, hardening, user, networks, ports (`docs/design-i6.md`, item 10).
- After the start: every container of the service must run the dev image with the id found before the build.
- Block `checks:main`: the tests of the set and the common checks of `sets/common/` of the kinds `behaviour` and
  `dev` only, the user and secrets checks per service among them (AC-I2-14, AC-I6-13). `sets/conftest.py` selects
  them by the kind marker (`ACCEPTANCE_KINDS=behaviour,dev`, `acceptance/kindselection.py`).
- Results: `tests/acceptance/.runs/dev-<service>/` with `summary.txt`, `journal.csv`, the logs, `kinds.txt` (every
  test with its kind, `ran` or `not-run`) and `dev-run.txt` (the dev image id, the image of each container, the
  counts per kind); the history goes to `~/.claude/run-history/dev-<service>/`.

## What is skipped, and why

- The tests of the kind `prod`: they check the artifact that goes to production (the `prod` image, the deployment as
  shipped), which the dev image is not. They run in the set run and the system set.
- The tests of the kind `tool` (checks of the runner, of the stubs, of the isolation of the project) and those
  without a kind: they are not about the service.
- Other sets and the system set: the system set and `make acceptance-all` stay prod acceptance (item 13).

## Before the run

- The permanent dev image must exist: the run does not build it. If it is missing it stops with
  `make dev-up SERVICES=<service>` (which builds it; then `make dev-down`). A service whose dev image needs built
  files in the working copy (gateway, web) needs them there too; `make dev-up` builds them.
- The host load rule (D-082): the run refuses to start when the 1-minute load average is above 5.
- The services of the dev run are those with a dev overlay and one service set: gateway, market-data,
  strategy-execution, strategy-management, strategy-outcomes, web. Any other name exits 2 and lists them.
