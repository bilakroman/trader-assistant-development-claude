# web in the dev project (for agents)

The service runs the runtime image of your working copy (`trader-assistant/web:dev`: unprivileged nginx with its
configuration and start script, built from the `prod` stage) with the static build of the working copy
(`<working copy>/services/web/dist`, git-ignored) mounted read-only over the served directory. A one-off container
(stage `dev` of the Dockerfile, `trader-assistant/web-build:dev`) runs `vite build`. Limits are those of
`deploy/compose.yaml`.

- Start: `make dev-up SERVICES=web`. When web is among the services it starts, `dev-up` first builds `dist/`
  (Compose does not create that directory). The page is at `http://127.0.0.1:15580/`.
- Apply a change: edit `src/`, then `make dev-apply SERVICE=web` (`tools/stack/dev-apply/web.sh`). It rebuilds `dist/`
  and prints `dev-apply: web built in N ms`. Nothing restarts; reload the page (the files are not cached by name).
- A change of `nginx.conf` or of `docker-entrypoint.d/` is not static: run `make dev-up SERVICES=web` (rebuilds the image
  and recreates the container).
- Time: about 5 s (median of three: 4.9, 5.4, 5.7 s).
- It did not apply: the build prints the Vite or TypeScript error; `dist/` stays as it was only if the error comes
  before the build starts, otherwise it is empty: fix and apply again.
- Log: `docker compose -p ta-dev logs --tail 100 web` is nginx's access log (JSON lines; nginx has no debug level).
  Errors of the page itself are in the browser console.
