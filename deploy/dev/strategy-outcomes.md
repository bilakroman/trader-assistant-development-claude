# strategy-outcomes in the dev project (for agents)

Runs as `ta-dev-strategy-outcomes-1` and `ta-dev-strategy-outcomes-worker-1` (same image `trader-assistant/strategy-outcomes:dev`, stage `devrun` of
the service Dockerfile) on the code of the working copy `DEV_SRC_STRATEGY_OUTCOMES` (default: the repository root where
`make` runs). Start: `make dev-up SERVICES=strategy-outcomes DEV_SRC_STRATEGY_OUTCOMES=<working copy>` (with what it needs).

## Apply a change

The directories `src`, `bin`, `config`, `public`, `migrations` and `composer.json` of the working copy are
bind-mounted read-only over `/app`; `/app/var` is a tmpfs. Save the file, then restart that one container:

    COMPOSE="<the dev compose command>" tools/stack/dev-apply/php.sh strategy-outcomes          # or strategy-outcomes-worker

`make dev-apply SERVICE=strategy-outcomes` is the short form once the target dispatches (T-I6-02-4). The script restarts only the
named container (migrations run again, the cache is rebuilt in the tmpfs), waits until it is healthy and prints
`dev-apply: <service> applied in <ms> ms`. The worker runs the same code: apply it separately when the change touches
the worker.

Time: median of three applies **6.1 s** on the development laptop (restart, migrations, healthcheck).

A new class is found without a rebuild (the autoloader of `devrun` is not class-map-authoritative). A change of
`composer.json` or `composer.lock` (new dependency) or of `docker/` needs a new image:
`make dev-up SERVICES=strategy-outcomes` rebuilds it, then apply.

## When it does not apply

- `php.sh` exits 1 with "stopped" or "not healthy": read the log (below); a PHP parse error or a failing migration
  stops the container.
- The old behaviour is still there: check that `DEV_SRC_STRATEGY_OUTCOMES` points to the working copy you edited
  (`docker inspect ta-dev-strategy-outcomes-1`, mounts) and that the file is under one of the mounted directories.
- The container is missing: `make dev-status`; start it with `make dev-up SERVICES=strategy-outcomes`.
- Never apply with `down`/`up` of the project: it touches the other agents' containers.

## Debug log

`LOG_LEVEL` is `debug`. JSON lines on stdout: `docker logs --tail 50 ta-dev-strategy-outcomes-1`; with a filter
`docker logs ta-dev-strategy-outcomes-1 2>&1 | grep '"level":"debug"'`. Fields: `timestamp`, `level`, `service`, `message`,
