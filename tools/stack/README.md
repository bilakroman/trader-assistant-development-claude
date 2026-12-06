# tools/stack: the stacks of the projects

Three Compose projects never meet (`docs/design-i6.md`, TD-6 (a)):

| Project | Name | Host ports | Secrets | Commands |
| --- | --- | --- | --- | --- |
| Production | `trader-assistant` | working ports (8080, ...) | `deploy/secrets/` | `make up`, `down`, `clean` |
| Dev | `ta-dev` | working port + 7500 (8080 -> 15580) | `~/.claude/ta-dev/secrets/` (`DEV_SECRETS_DIR`) | `make dev-*` |
| Test | `ta-test`, `ta-test-<set>` | working port + 10000 | `/tmp/trader-assistant-test-secrets/<project>` | runner, `make clean-test` |

`guard.sh` lets the test commands act only on a test project (it refuses `ta-dev` and `trader-assistant`);
`clean-test.sh` selects only the test projects by label. `dev-guard.sh` lets the dev commands act only on `ta-dev`
with a secrets directory outside the repository and outside the test secrets; a `PROJECT=` or `DEV_PROJECT=` on the
command line that is not `ta-dev` is refused.

## The dev project (`dev-stack.mk`)

| Command | What it does |
| --- | --- |
| `make dev-up [SERVICES="<svc> ..."] [FORCE=1]` | Creates the missing dev secrets, prints the services, the sum of their `mem_limit` and `MemAvailable`, stops with exit 3 when the sum exceeds `MemAvailable` minus 500 MiB (unless `FORCE=1`), builds the images, starts the named services with what they need (`depends_on`) or the whole stack, waits for readiness, prints the page address (`http://127.0.0.1:15580/` when `web` runs) |
| `make dev-status` | Containers of `ta-dev`, the secrets directory, the page address |
| `make dev-down` | Stops and removes the containers; volumes and secrets stay |
| `make dev-clean [CONFIRM=1]` | Lists the containers, networks, volumes (Compose label `ta-dev`) and the secrets directory; without `CONFIRM=1` removes nothing and exits 1; with it removes exactly those, each checked again by its label |
| `make dev-set-password` | The application account (user name and password) in the dev secrets; `make set-password` stays the working stack's |

Debug is on: `deploy/compose.dev.yaml` sets `LOG_LEVEL: debug` for every service that reads it. The overlays never set
`mem_limit` or `cpus`; the sum `dev-up` prints includes the one-shot `*-init` containers (whole stack: 3376 MiB of
the permanent containers + 320 MiB of `kafka-init` and `rabbitmq-init`).

### The working copy of a service

Each service runs on the code of a working copy chosen by `DEV_SRC_<SERVICE>` (upper case, dashes as underscores:
`DEV_SRC_MARKET_DATA`, `DEV_SRC_STRATEGY_EXECUTION`, `DEV_SRC_STRATEGY_MANAGEMENT`, `DEV_SRC_STRATEGY_OUTCOMES`,
`DEV_SRC_GATEWAY`, `DEV_SRC_WEB`); the default is the repository root where `make` runs. The make layer passes them
as absolute paths to Compose; the per-service files `deploy/dev/<service>.yaml` (every file there is included) use
`${DEV_SRC_<SERVICE>}/services/<service>/...` as the bind-mount source. Example:
`make dev-up SERVICES=strategy-outcomes DEV_SRC_STRATEGY_OUTCOMES=../ta-worktrees/T-x`. One service has one agent at a
time.

`dev-stack` (Python, `devstack/`) holds the rules: `ports` (the port plan, checked: offset not 0 nor 10000, every port
below 32768 and equal to no working or test port) and `preflight` (memory and the secret files of the selection).
Tests: `make test-tools` (`tests/`, the scripts run on a copy with a fake `docker`).
