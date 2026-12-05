# Recipes of T-I5-01 (shared by T-I5-01-1, -2, -3 and the verifier)

Baseline directory (outside git, durable): `BASE_DIR=$HOME/.claude/dev-monitoring/i5-baseline/<service>/`.
Images of the baseline are tagged `ta-i5-base/<service>:prod` and `:dev`; new ones `ta-i5-new/<service>:prod` and `:dev`. Both families are
created by the agents, so they may be removed by them (`docker image rm`), never any other image. Remove a baseline image after its data is recorded
(disk: 13 GB free at the start, F9). Builds one at a time, `COMPOSE_PARALLEL_LIMIT=1`, logs to files, `docker build --progress plain`, `df -h /` after each.

**Baseline (before any change of the service, on the unchanged tree):**
- `docker build -f <svc>/Dockerfile -t ta-i5-base/<svc>:prod services/<svc>` (equal to what Compose builds: no args, context `services/<svc>`).
- `docker build -f services/<svc>/dev/Dockerfile -t ta-i5-base/<svc>:dev services/<svc>`.
- For each image, into `BASE_DIR`: `<t>.config.json` = `docker image inspect <img>` reduced to `Config.{User,Entrypoint,Cmd,ExposedPorts,WorkingDir,Healthcheck,Env,Labels}`
  (python3 one-liner, `sort_keys`); `<t>.files.txt` = `docker create` + `docker export | tar -tv` reduced to `size path` sorted by path (drop times and owners
  that vary), the container removed after.
- For `dev`: `dev.tools.txt` = versions of what lint and test use, by running the image: Go: `go version`, `golangci-lint --version`, `go env GOFLAGS CGO_ENABLED GOCACHE`;
  Python: `python --version`, `ruff --version`, `mypy --version`, `pytest --version`, `pip list --format freeze`; Node: `node --version`, `npm --version`, `npm ls --prefix / --depth=0`;
  PHP: `php -v`, `php -m` (extensions), `composer --version`, `composer show -d /opt/app --format=json` names and versions.
- `cat` nothing into the context: write files, then `wc -l`.

**Comparison (after the change):** build `ta-i5-new/<svc>:dev` with `-f services/<svc>/Dockerfile --target dev` and `:prod` with `--target prod`; produce the same files into
`$BASE_DIR/../new-<svc>/` and `diff` them. Every difference is listed in the report with the reason (a comment-only or timestamp-only difference is named as such); none may change how
the image runs. Also build with no `--target` and compare the image id to `--target prod` (AC-I5-01).

**Layer checks (AC-I5-03, on a clean builder: `docker builder prune -f` is allowed only for the builder cache of this work; ask the owner before any other deletion):**
1. `docker build --target dev ...` then `docker build --target prod ...` of the same service: the second log shows the `base` stage steps as `CACHED`
   (for PHP: `install-php-extensions` not executed again). Keep both logs.
2. `touch`-style change of one source file (a comment in a file under `src/` or the Go/Python package; revert after) then `--target dev` again: the dependency steps
   (`composer install`, `go mod download`, `npm ci`, `pip install`) show `CACHED`. Revert the change afterwards and check `git status`.
3. NC-I5-01: copy the Dockerfile to a temporary path outside the repository (and copy the context if needed), move the dependency install after the source copy, repeat step 2:
   the check fails (the step is not cached). The real file is untouched.

**Per service the report holds:** the stages and what `base` holds; build times of `dev`, then `prod`, then `prod` after one source change (seconds).

**Run order of a unit's checks after the Makefile change (T-I5-01-3):** `make lint-<s>`, `make test-<s>`, `make boundaries` (the general one until T-I5-03 lands).
