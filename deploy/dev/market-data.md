# market-data in the dev project (for agents)

Runs as `ta-dev-market-data-1`, image `trader-assistant/market-data:dev`, built from the working copy
`DEV_SRC_MARKET_DATA` (default: the repository root where `make` runs). Start:
`make dev-up SERVICES=market-data DEV_SRC_MARKET_DATA=<working copy>` (with what it needs).

## Apply a change

A Go binary does not run with the code mounted: the container is read-only with 128 MiB (a compiler does not fit and
the limit must not change). An apply therefore rebuilds the image from the working copy and recreates that one
container:

    COMPOSE="<the dev compose command>" tools/stack/dev-apply/go.sh market-data

`make dev-apply SERVICE=market-data` is the short form once the target dispatches (T-I6-02-4). The script runs
`build market-data` and `up -d --no-deps market-data` (dependencies stay untouched), waits until the container is
healthy and prints `dev-apply: market-data applied in <ms> ms`.

Time: median of three applies **12 s** with a warm build cache (11.5, 12.1, 15.2 s); the first build after the
image has never been built (or after `docker builder prune`) compiles everything: about 160 s.

## When it does not apply

- The build fails: the compiler message is in the output of `go.sh`; fix the code, apply again.
- `go.sh` exits 1 with "stopped" or "not healthy": `docker logs --tail 50 ta-dev-market-data-1`.
- The old behaviour is still there: check that `DEV_SRC_MARKET_DATA` points to the working copy you edited.
- Never use `down`/`up` of the project: it touches the other agents' containers.

## Debug log

`LOG_LEVEL` is `debug`. JSON lines on stdout: `docker logs --tail 50 ta-dev-market-data-1`; filter with
`grep '"level":"debug"'`. Fields: `timestamp`, `level`, `service`, `message`, `correlation_id`.
