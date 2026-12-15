# tools/stack: the stacks of the projects

Three Compose projects never meet (`docs/design-i6.md`, TD-6 (a)):

| Project | Name | Host ports | Secrets | Commands |
| --- | --- | --- | --- | --- |
| Production | `trader-assistant` | working ports (8080, ...) | `secrets/deploy/prod/` | `make up`, `down`, `clean` |
| Dev | `ta-dev` | working port + 7500 (8080 -> 15580) | `secrets/deploy/dev/` (`DEV_SECRETS_DIR`) | `make dev-*` |
| Test | `ta-test`, `ta-test-<set>` | working port + 10000 | `secrets/deploy/test/<project>/` | runner, `make clean-test` |

`secrets/` is that of the **main working copy**, printed by `secrets-root.sh` from any working copy (it takes the
parent of `git rev-parse --git-common-dir`): no working copy has its own copy of a secret file. Containers that mount
a whole working copy get an empty directory in its place.

`guard.sh` lets the test commands act only on a test project (it refuses `ta-dev` and `trader-assistant`) and only on
the directory `secrets/deploy/test/<that project>/`;
`clean-test.sh` selects only the test projects by label. `dev-guard.sh` lets the dev commands act only on `ta-dev`
with the secrets directory `secrets/deploy/dev/` only; a `PROJECT=` or `DEV_PROJECT=` on the
command line that is not `ta-dev` is refused.

## The test project (`test-stack.mk`)

| Command | What it does | Result |
| --- | --- | --- |
| `make test-up` | creates throwaway secrets and starts `ta-test` on the test ports | the output of `make up`; the stack stays |
| `make clean-test` | removes **every** `ta-test*` project (also the running sets of other agents) and its secrets | `removing project <name>` lines; exit 0, 1 when a removal failed |

`make integration`, `integration-replay` and `outage-strategy-execution` start `ta-test` and leave it running;
remove it with `make clean-test` when no other agent has a test project.

**Parallel test stacks are not independent.** They share the images of the host (fixed tags
`trader-assistant/*:local`), its memory and CPU, and `clean-test` removes all of them; `ta-test` also has fixed host
ports and fixed secrets directory, so two runs of it cannot run at once. In iteration 7 two service sets failed while
other agents built and ran stacks (`reports/i7-findings.md`, row 10: the image of a running container was gone; the
cause stayed open).

## What to know before using the dev stack

- **`dist/` of `gateway` and `web`.** The dev overlays mount `services/<service>/dist` and do not create it
  (`create_host_path: false`). `make dev-up` builds it for the services it starts. `make acceptance-dev
  SERVICE=gateway|web` does not: in a fresh working copy build it first, from the root of that working copy:
  `DEV_COMPOSE=true tools/stack/dev-apply/prebuild.sh gateway web`. It prints
  `dev-apply: gateway compiled (the container is not running) in N ms` and `dev-apply: web built in N ms; ...`,
  exit 0.
- **What `make clean` removes.** The containers, the networks and the named volumes (the data) of `PROJECT`, by
  default the production project `trader-assistant`. It does not remove images, `dist/`, secret files or
  `tests/acceptance/.runs/`; `make down` keeps the volumes too. Neither touches `ta-dev` (use `dev-down`,
  `dev-clean`).
- **The dev password without a terminal.** `make dev-set-password` reads three lines from stdin (user name,
  password, password again):
  `p=$(cat <password file>); printf '%s\n%s\n%s\n' <user name> "$p" "$p" | make dev-set-password`
  (it prints `account '<name>' written`). Set it before `make dev-up`: the gateway reads it at start; the effect on
  an already running gateway was not checked.
- **Results and background use** of each command are in [`../README.md`](../README.md).

## The dev project (`dev-stack.mk`)

| Command | What it does |
| --- | --- |
| `make dev-up [SERVICES="<svc> ..."] [FORCE=1]` | Creates the missing dev secrets, prints the services, the sum of their `mem_limit` and `MemAvailable`, stops with exit 3 when the sum exceeds `MemAvailable` minus 500 MiB (unless `FORCE=1`; running services are not counted), builds the images, starts (and, with `SERVICES`, restarts: below) the named services with what they need (`depends_on`) or the whole stack, compiles `gateway` and builds `web` into their `dist/` first when they are among the started services
(`dev-apply/prebuild.sh`: Compose does not create the mounted directory), waits for readiness, prints the page address (`http://127.0.0.1:15580/` when `web` runs) |
| `make dev-apply SERVICE=<svc>` | Applies the working copy of one running service (`dev-apply/apply.sh` picks the script of its group, below) and prints `dev-apply: <svc> applied in N ms`; no other container restarts |
| `make dev-status` | The registry of the users (agent, service, time), containers of `ta-dev`, the secrets directory, the page address |
| `make dev-leave` | Releases the services of `AGENT`; when no agent is left, runs `dev-down` (below) |
| `make dev-down` | Refused while another running agent holds a service. Stops and removes the containers and their anonymous volumes (the image volumes of `kafka`, which carry no project label); the named volumes (the data) and the secrets stay |
| `make dev-clean [CONFIRM=1]` | Lists the containers, networks, volumes (Compose label `ta-dev`) and the secrets directory; without `CONFIRM=1` removes nothing and exits 1; with it removes exactly those, each checked again by its label |
| `make dev-set-password` | The application account (user name and password) in the dev secrets; `make set-password` stays the working stack's |

Browser-facing ports (web, grafana, prometheus, rabbitmq UI, kafka-ui) listen on all addresses (`0.0.0.0`) in `ta-dev` only,
so that the VM's port forwarding reaches them (`deploy/compose.dev.yaml`, `ports: !override`; CR-T-I9-08-1); the printed
address `http://127.0.0.1:<port>/` stays valid on the VM. Postgres, Redis, the Kafka admin port and GELF stay on
`127.0.0.1`; the working and test stacks are not changed.

Debug is on: `deploy/compose.dev.yaml` sets `LOG_LEVEL: debug` for every service that reads it. The overlays never set
`mem_limit` or `cpus`; the sum `dev-up` prints includes the one-shot `*-init` containers (whole stack: 3376 MiB of
the permanent containers + 320 MiB of `kafka-init` and `rabbitmq-init`).

### `dev-up` on a running stack

- **Memory.** The limits of the services of the selection that already run are not added to the request (their memory
  is missing from `MemAvailable` already); `dev-up` lists them as `already running, not counted`. A selection that
  runs completely is never refused for memory. The secret files and log drivers of the whole selection are still checked.
- **With `SERVICES=`.** Every named service that has a container (running or stopped) is recreated
  (`up -d --no-deps --force-recreate`, the line `dev-up: restarting <names>`), so it takes the current image,
  configuration and `DEV_SRC_*`. Dependencies and other services are not restarted: missing and stopped ones are
  started, running ones keep their container even when `dev-up` rebuilt their image. A shared service (`kafka`,
  `postgres`, the observability, ...) is never recreated, also when named.
- **Without `SERVICES=`.** Nothing is forced: a plain `up -d`, which recreates only what Compose finds changed.
- **The registry** is asked first: a service held by another agent is refused (exit 4) before any build or restart.

### The working copy of a service

Each service runs on the code of a working copy chosen by `DEV_SRC_<SERVICE>` (upper case, dashes as underscores:
`DEV_SRC_MARKET_DATA`, `DEV_SRC_STRATEGY_EXECUTION`, `DEV_SRC_STRATEGY_MANAGEMENT`, `DEV_SRC_STRATEGY_OUTCOMES`,
`DEV_SRC_GATEWAY`, `DEV_SRC_WEB`); the default is the repository root where `make` runs. The make layer passes them
as absolute paths to Compose; the per-service files `deploy/dev/<service>.yaml` (every file there is included) use
`${DEV_SRC_<SERVICE>}/services/<service>/...` as the bind-mount source. Example:
`make dev-up SERVICES=strategy-outcomes DEV_SRC_STRATEGY_OUTCOMES=../ta-worktrees/T-x`. One service has one agent at a
time.

`dev-stack` (Python, `devstack/`) holds the rules: `ports` (the port plan, checked: offset not 0 nor 10000, every port
below 32768 and equal to no working or test port), `preflight` (memory and the secret files of the selection) and
`restart` (which of the named services `dev-up` recreates).
Tests: `make test-tools` (`tests/`, the scripts run on a copy with a fake `docker`).

### The registry of the users

Several agents use `ta-dev` at once (AGENTS.md "Rules of the tools" item 8, D-092 item 4). The commands keep a registry
of who holds which service container.

- **Where.** `registry.json` in `$DEV_REGISTRY_DIR`, else `${XDG_STATE_HOME:-~/.local/state}/ta-dev/` (outside git;
  a lock file beside it serialises the commands). Each entry: `agent`, `service`, `since` (time), `pid` and a start
  marker of the process that holds it.
- **Who is the agent.** `AGENT=<name>` on the command line; the default is the name of the directory `make` runs in
  (the worktree, for example `T-I7-02-1`). The process is `AGENT_PID=<pid>`; the default is the nearest ancestor of
  `make` called `claude`. When none is found the command stops and asks for `AGENT_PID`. A reused pid is not taken for
  the agent: the start time of the process is compared too.
- **Take.** `make dev-up [SERVICES=..]` takes the application services it starts (the named ones and the application
  services they need; kafka, postgres, redis, rabbitmq, their init containers and the observability are shared and never
  held), `make dev-apply SERVICE=<svc>` takes that one service when it is free. Both stop before any build or restart.
- **A refusal.** Exit 4 and the message `busy: held by another agent: <service> (agent '<name>', pid <n>, since <time>)`:
  another running agent holds a service of your selection. Nothing was started or restarted. Wait for the holder to
  leave, or choose a selection without that service (a service that you need and another agent holds, for example
  `market-data` for `strategy-execution`, is also refused: the container belongs to one agent). The shared
  infrastructure is reused: an existing `kafka` or `postgres` is not restarted for the second agent.
- **Ended agents.** Every command (`dev-up`, `dev-apply`, `dev-status`, `dev-leave`, `dev-down`) first removes the
  entries whose process no longer runs (it prints a line on stderr for each) and so frees their services.
- **Release.** `make dev-leave` removes the entries of `AGENT`; if the registry is then empty it runs `dev-down`.
  Leave when your work on the stack is finished. `make dev-down` alone is refused while another running agent
  holds a service (exit 1); when it runs, the registry is cleared.
- **Look.** `make dev-status` first lists agent, service, time and pid.

### Logs of `ta-dev`

Every service of `ta-dev` logs with the Docker driver `local` (`deploy/compose.dev.yaml`, `logging: !override {driver: local}`
for each service; `!override` is needed because Compose would otherwise merge the gelf options into it). The working
stack uses `gelf` to the listener `alloy`; a partial `make dev-up SERVICES=...` starts no `alloy`, and with nothing
listening Docker lost every second line (CR-T-I7-02-1).

- **Where to read.** `docker logs ta-dev-<service>-1` (or `docker compose -p ta-dev logs <service>`) shows every line,
  in a partial start and in the whole stack alike. `dev-up` refuses to start when a service of the selection has another
  driver (a new service must be added to `deploy/compose.dev.yaml`).
- **Loki and Grafana.** The dev logs do not reach Loki, also when the observability runs in `ta-dev`: its Grafana shows
  metrics, not the dev logs. This is the price of complete `docker logs`; nothing is lost that `docker logs` shows.
- **Other projects.** The dev port plan moves `GELF_PORT` to 19701, so even a gelf container of `ta-dev` could not send to
  the listener of the working (12201) or a test stack; with `local` nothing is sent at all.

### Apply a change (`dev-apply/`)

| Service | Script | What it does | Time (median) |
| --- | --- | --- | --- |
| `strategy-outcomes`, `strategy-management` and their `-worker` | `php.sh` | the code is mounted: restart of the one container, migrations, health check | 4.6 s (so), 5.6 s (sm) |
| `market-data` | `go.sh` | rebuild of the image from the working copy, recreate the one container (`--no-deps`) | 12 s with a warm build cache (7.8 .. 22 s); the first build about 160 s |
| `strategy-execution` | `python.sh` | the code is mounted: restart of the one container | 6.5 s (6.3 .. 8.0 s) |
| `gateway` | `node.sh` | `tsc` in a one-off container into `dist/`, restart of the one container | 22 s (19 .. 34 s) |
| `web` | `web.sh` | `vite build` in a one-off container into `dist/`; nginx serves it at once, nothing restarts | 4 s (3.9 .. 5.7 s) |

The description for agents of each service is `deploy/dev/<service>.md`. The scripts read `DEV_COMPOSE` (the compose
command of `ta-dev`, set by the make target) and `DEV_SRC_<SERVICE>`; never the Makefile's `COMPOSE` (the working stack).

### Memory and the combinations that fit

Measured in T-I6-02-4 with `docker stats --no-stream` after readiness (whole dev stack, generator mode); a part is a
service with what it needs (`depends_on`). Limits in MiB, one-shot `*-init` included in "limits"; "used" is the sum of
the running containers.

| Part | Limits | Used |
| --- | --- | --- |
| infrastructure (kafka, postgres, rabbitmq, redis, inits) | 1728 | 530 |
| observability (loki, alloy, prometheus, grafana) | 704 | 460 |
| `strategy-outcomes` (+ kafka, postgres) | 1440 | 464 |
| `strategy-management` (+ kafka, postgres, rabbitmq) | 1824 | 552 |
| `market-data` (+ kafka, postgres) | 1408 | 436 |
| `strategy-execution` (+ kafka, postgres, rabbitmq, market-data) | 2176 | 567 |
| `gateway` (+ kafka, postgres, redis, market-data) | 1664 | 527 |
| `web` (+ gateway and its parts) | 1712 | 536 |
| whole stack | 3696 (3376 permanent) | 1238 |

Host: 5926 MiB, `MemAvailable` about 4570 MiB with nothing running. `dev-up` admits a selection when its limits are
at most `MemAvailable` minus 500 MiB. Combinations (D7 of the lead's plan, confirmed by these numbers):

- the whole dev stack runs **alone** (3696 MiB of limits of about 4070 MiB admissible);
- one dev part (1.4 .. 2.2 GB of limits) may run beside one service-set project (`ta-test-<set>`) when `dev-up`
  admits it with that project running (the check counts the memory the set already takes);
- never the whole dev stack beside a test project, never two test projects at once.
