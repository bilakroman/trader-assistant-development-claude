# T-I5-01 TD-3: one Dockerfile per service, targets `dev` and `prod`

Complexity: standard (the two PHP services are the harder part)
Depends on: T-I5-00

## Goal

Each service builds its toolchain image (`dev`) and its runtime image (`prod`) from one `Dockerfile` with a
shared base stage, so that the base version and the extensions are written once and compiled once. Image names do
not change; CI builds `dev` only; Compose builds `prod`. Source: TD-3 of `plan.md`, D-080 items 1 and 4.

## Allowed paths

`services/*/Dockerfile`; `services/*/dev/Dockerfile` (removed); scripts and READMEs under `services/*/` that name
the old Dockerfile path (the toolchain sections only; also `services/market-data/dev/integration-stack.sh` and `services/strategy-execution/dev/integration-demo.sh`); `Makefile` (the image rules: `IMAGE_DOCKERFILE`,
`IMAGE_BUILD_ARGS`, `ci-image-*`, and what they need, including the `RUN_DEV` condition); `deploy/compose.yaml` (only `build.target: prod` on the six
services); `.github/workflows/ci.yaml` only if the build step needs it; `plans/<brief ids>.md`, `reports/T-I5-01.md`.

## Contracts

None change. `docs/design-i5.md` ("TD-3"), `docs/design-i4.md` ("CI builds", "Image names"), D-069, D-080.
`deploy/**` is a global setting (D-083 item 6): the owner's approval of the iteration package agrees to the one
change named above.

## Deliverables

1. For each of `market-data`, `strategy-execution`, `strategy-management`, `strategy-outcomes`, `gateway`, `web`:
   one `Dockerfile` with the stage `base` and the targets `dev` and `prod` (`prod` last); the old
   `dev/Dockerfile` removed; the dependency install before the copy of the source in both targets; the behaviour
   of both images as today (same user, entry point, ports, installed tools, toolchain paths such as `/node_modules`
   and `/opt/app`).
2. `Makefile`: the toolchain images of the services build `-f services/<service>/Dockerfile --target dev` with the
   service directory as context; the tags are unchanged; `tools` keeps `tools/dev/Dockerfile`; `make ci-image-*`
   uses the same build; the scope names of the CI cache are unchanged.
3. `deploy/compose.yaml`: `build.target: prod` for the six services.
4. The toolchain sections of the service READMEs and the scripts of `services/*/dev/` name the new place.
   Before any change the worker records the baseline of AC-I5-05 from `main`.
5. Report: for each service the stages and what the `base` holds; the build times of `dev`, then `prod`, then
   `prod` again after one source file changed; the CI run of the pull request (cold and re-run).

## Verification

Marked **V** are repeated by the verifying agent; the lead decides what a verifier needs at the plan's order
(D-053 item 5).

- **V** `docker build --target dev` and `--target prod` of each service succeed, run one at a time (D-082
  item 5); a build without `--target` equals `--target prod` (AC-I5-01).
- **V** `docker compose config` shows `build.target: prod` and the unchanged image names for the working
  project and for `ta-test`; `make ci-image-names` unchanged (AC-I5-02).
- **V** The layer checks of AC-I5-03 on `strategy-management`, `market-data` and one Node service (the other
  three follow the same pattern: the worker runs all six, the verifier three), and NC-I5-01 on a temporary copy.
- **V** `make lint-<service>`, `make test-<service>` and `make boundaries` (the general one until TD-5 lands) for
  each of the six services.
- **V** The image comparison of AC-I5-05 for each of the six (the baseline of `main` is recorded by the worker at the
  start, into a file whose path the brief names; the verifier compares against that file); builds one at a time,
  logs to files. No acceptance set is run: this iteration does not check the services' behaviour.
- On the pull request: CI is green; the build step builds `dev` targets only; a re-run of the unchanged commit
  downloads nothing (AC-I5-04).
