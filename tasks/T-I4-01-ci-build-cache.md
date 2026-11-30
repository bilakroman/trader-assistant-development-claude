# T-I4-01 CI builds from a cache, cache monitoring

Complexity: simple
Depends on: -

## Goal

CI no longer fails because a toolchain image could not download its packages
on an unchanged commit: images come from a build cache, a failed build is
visible as such and is re-run by hand, the cache is monitored (owner decision
D-069). First task of the iteration.

## Allowed paths

`.github/workflows/**`, `Makefile` (the targets of the checks that build or
install toolchains, and the new `ci-cache-*` targets), `tools/ci-cache/**`
(new), helper image directories under `tools/` for the checks that install
packages at run time (`tools/contracts/**`, an audit helper directory),
`services/*/dev/Dockerfile` only where a layer order prevents caching (each
change named in the report).

## Contracts

None change. `docs/design-i4.md` ("CI builds"), D-064 (audit not blocking),
D-065 (waiting for CI).

## Deliverables

1. CI step `Build toolchain images` before the checks: `docker buildx` with
   `gha` cache per image scope, `--load` under the Makefile's tags; the
   checks reuse the images.
2. Helper images for `make contracts` and the `pip-audit` part of `make audit`;
   no `pip install` or other package install inside `docker run` of a check.
3. Build-only runs on `push` to `main` and `integration/**`.
4. No retry anywhere (workflow, Makefile, scripts); the job summary names the
   image whose build failed.
5. Cache report in the job summary with the 8 GB warning; `make ci-cache-report`
   and `make ci-cache-clean` (dry run by default, `CONFIRM=1` deletes exactly
   what it listed, `SCOPE=`, `CI_CACHE_MAX_AGE_DAYS=`); unit tests of the
   selection of entries to clean, on recorded API answers (no network).
6. Report: CI duration of the build step and of the whole job, cold cache and
   warm cache, from real runs.

## Verification

- On the task's pull request: a first run (cold cache) and a second run of the
  same commit, started by hand: the second run's log shows every toolchain
  layer as cached (no `install-php-extensions`, `composer install`,
  `npm ci`, `pip install` or `go mod download` executed) and the checks pass.
- A scratch branch (not merged) with a broken package name in one
  `dev/Dockerfile`: the job fails at `Build toolchain images`, names the image,
  the checks do not run, no retry is visible in the log. Close it without
  merging and list it in the report.
- `make ci-cache-report` prints usage and entries; `make ci-cache-clean`
  without `CONFIRM` lists candidates and deletes nothing (usage unchanged).
- `make lint` and `make test` locally exit 0; the build step adds no local
  requirement beyond Docker.
