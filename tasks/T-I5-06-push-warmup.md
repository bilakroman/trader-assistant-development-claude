# T-I5-06 CI: a push warms only the images of the changed elements

Complexity: standard (CI logic with a silent-skip risk)
Depends on: T-I5-03 merged. Added in iteration 5 by the owner's decision of 2026-12-05 (21 push runs on `integration/i5` in one day, 15 of them successful and only about three needed).

## Goal

A push to `main` or `integration/**` builds only the toolchain images of the elements the push changed (to keep the build cache of the base branch warm for new pull requests, D-069); a push that changes documentation only builds nothing. A full warm-up
stays available, on purpose. The rules for pushing to a base branch are written next to the CI description, for agents and for the documentation repository.

## Allowed paths

`.github/workflows/ci.yaml`; `tools/elements/**` (the planner mode, tests, `README.md`, and the new `CI-RULES.md`); `Makefile` only if a target is needed (not expected); `plans/<brief ids>.md`, `reports/T-I5-06.md`. Not allowed: `services/**`, `deploy/**`,
`tests/acceptance/**` (except nothing), `tools/wait/**` (T-I5-05 runs in parallel), `AGENTS.md`, `docs/**`.

## Contracts

None. `docs/design-i4.md` ("CI builds", rules 1-6), `docs/design-i5.md` ("TD-5" item 5), D-064, D-069; the present `ci.yaml` (steps `Plan checks`, `Check the plan`, `Build toolchain images`) and `tools/elements/`.

## Deliverables

1. **Push planning.** On a push event the planning step diffs `github.event.before..github.event.after` and asks the reader of `tools/elements` for the images of the changed elements (`--format github`, a push mode that returns no checks). The build step builds only those images.
   A push whose changes need no image (documentation, `Makefile`, `reports`, `plans`, ...) builds nothing, ends green, and writes the summary line `Push changes need no image; warm-up skipped.`.
2. **Full warm-up** (every toolchain image as today, `make ci-image-names`) in exactly these cases: the push creates a branch (`before` all zeros) or `before` is not reachable (forced push); the workflow is started by hand (`workflow_dispatch`, no input needed); the reader cannot map a path (`unmapped path`, the existing fail-safe).
3. **Unchanged:** a pull request plans and runs exactly as after T-I5-03; a push still runs no check; the audit rule; no automatic retry; the cache report step (always); the guard step (a plan with a missing or invalid output fails the job, NC-I5-04); `make ci-image-names` is the full list.
4. `tools/elements/CI-RULES.md`, next to `README.md`: how the push planning works, which pushes warm what, how to start a full warm-up by hand (`gh workflow run ci.yaml --ref <branch>`), and the rules for agents and the lead: a push to `main` or `integration/**` starts a run, so working
   records (state, plans, reports) are pushed to a branch that does not match `integration/**` (for example `records/<iteration>`) and reach the base branch with the code or at the end; never push to the base branch while its push run is running (wait with
   `tools/wait` `ci-run`, or `make ci-wait`); a base branch is not pushed twice in a row with the run of the first unread. Written so that the documentation repository can copy the rules.
5. Tests of the planner's push mode in `tools/elements/tests` (documentation only, one service, a Dockerfile of one service, two services, `tools/**`, an unmapped path, a new branch, an unreachable `before`); `make lint-tools`, `make test-tools` exit 0.
6. Report `reports/T-I5-06.md`: the cases below with run ids, the images each built, the time compared with a full warm-up (about 200 s today).

## Verification

Scratch branches named `integration/scratch-T-I5-06-<case>` (they match the push trigger; created from `task/T-I5-06`; **never deleted**); every run must end green except the negative one, with no automatic retry:
- (a) a change in `docs/` only: no image built, the summary line present;
- (b) a comment in `services/web/src`: only `dev-web` built, no check run;
- (c) a comment in `services/strategy-management/Dockerfile`: only `dev-strategy-management` built;
- (d) the first push of a new branch (every case above starts so; one run is read for this): every toolchain image;
- (e) `gh workflow run ci.yaml --ref <scratch branch>`: every toolchain image;
- (f) negative: a scratch change that removes an output the plan relies on: the run fails at the guard step, no step is silently skipped.
Then the pull request `task/T-I5-06` -> `integration/i5`: CI green. No acceptance set.
