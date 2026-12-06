# strategy-execution in the dev project (for agents)

The service runs from `trader-assistant/strategy-execution:dev` (stage `dev` of its Dockerfile: Python, the locked
packages) with the code of your working copy mounted read-only at `/app`
(`${DEV_SRC_STRATEGY_EXECUTION:-<repository root>}/services/strategy-execution`). Limits are those of `deploy/compose.yaml`.

- Start: `make dev-up SERVICES=strategy-execution` (with Kafka, RabbitMQ and market-data it needs).
- Apply a change: edit the file in your working copy, then `make dev-apply SERVICE=strategy-execution`
  (`tools/stack/dev-apply/python.sh strategy-execution`). It restarts this one container, waits for its health check and
  prints `dev-apply: ... applied in N ms`. No other container is touched.
- Time: about 8 s (median of three: 7.3, 8.0, 11.9 s).
- A new dependency needs a rebuild: `make dev-up SERVICES=strategy-execution` again (the image tag stays `:dev`). It
  reinstalls the packages and recreates this container; of the others only the one-shot `kafka-init` and
  `rabbitmq-init` run again (checked in T-I6-02-4).
- It did not apply: the script says `not running` (start it with `dev-up`), or the health check does not pass in 120 s:
  read the log (below); the traceback of an import error is the last lines.
- Log: `docker compose -p ta-dev logs --tail 100 strategy-execution` (JSON lines). `LOG_LEVEL` is `debug`, so the
  `debug` lines of the service are there; filter with `grep '"level": "debug"'`.
