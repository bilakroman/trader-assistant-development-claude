# gateway in the dev project (for agents)

The service runs from `trader-assistant/gateway:dev` (stage `dev` of its Dockerfile: Node, `node_modules` in `/`) and
executes the build of your working copy: `<working copy>/services/gateway/dist` (git-ignored), mounted read-only at
`/work/dist`. The compile does not run in the container (`tsc` does not fit its 192 MiB limit); a one-off container
does it. Limits are those of `deploy/compose.yaml`.

- Start: first build once (`DEV_COMPOSE=true tools/stack/dev-apply/node.sh gateway`, or `make dev-apply SERVICE=gateway`
  with the project not running), because Compose does not create the `dist` directory; then
  `make dev-up SERVICES=gateway`. A container started without a build prints a message and waits.
- Apply a change: edit `src/`, then `make dev-apply SERVICE=gateway` (`tools/stack/dev-apply/node.sh gateway`). It
  compiles into `dist/`, restarts this one container, waits for its health check and prints
  `dev-apply: gateway applied in N ms`. No other container is touched.
- Time: about 22 s (median of three: 21.4, 22.7, 31.8 s).
- It did not apply: a type error stops the script at the compile step and prints it; the running container keeps the
  old build only if `dist/` was not emptied, so fix the error and apply again. A health check that does not pass in
  120 s: read the log.
- Log: `docker compose -p ta-dev logs --tail 100 gateway` (JSON lines), `LOG_LEVEL=debug`.
