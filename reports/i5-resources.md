# Iteration 5: resources

Iteration 5 changes the tools of work and the build of the images, not the services; no acceptance set and no system set ran (D-080 item 4, owner decision
of 2026-12-05). The memory budget of the permanent stack is unchanged (3376 MiB); no container was added or changed.

## Host load (collector, `~/.claude/dev-monitoring/load-2026-12-05-i5.csv`)

Collector started 2026-12-05 15:43 CET (T-I5-02 merged) and stopped at the acceptance, 22:02 CET; the figures cover the whole iteration, including T-I5-05 and T-I5-06
(1516 samples, every 15 s). The machine has 4 cores and 5.9 GiB of RAM.

| Value | Result |
| --- | --- |
| Mean load (1 min) | 1.18 |
| Peak load | 10.00 at 16:12 CET (during the builds of T-I5-01-2, the Go `-race` standard library and the lint of `market-data`) |
| 95th percentile | 5.28 |
| Time above 5 (all intervals) | 1200 s; longest in a row 330 s (D-082: up to 600 s allowed) |
| Time above 7 (all intervals) | 705 s; longest in a row 255 s (D-082: up to 300 s allowed) |
| Memory available (share of total) | minimum 65.2 %, mean 76.7 %; far from the 2 % "fully used" line |
| Swap used, maximum | 16 896 KiB |

`make load-wait-critical` ran for the whole iteration and never ended with 0: no rule of D-082 was broken (the longest runs above 5 and 7 stayed
under their limits). Peaks and averages are data for analysis, not deviations.

## Heavy jobs (from the workers' reports; load figures are the highest seen before a build)

| Job | Build / run time | Load |
| --- | --- | --- |
| T-I5-01-1 PHP: `dev` with `--no-cache`, then `prod` | 93 s / 4 s (`strategy-management`), 79 s / 2 s (`strategy-outcomes`) | up to 2.97 |
| T-I5-01-2: `dev` with `--no-cache`, `prod` after `dev`, `prod` after one source change | `market-data` 252 / 156 / 147 s, `strategy-execution` 33 / 10 / 3 s, `gateway` 49 / 1 / 22 s, `web` 34 / 1 / 7 s | peak of the iteration (10.0) in the Go builds and lint |
| T-I5-01-3: lint, test, `docker compose build` of the six | lint+test `market-data` 517 s with the image build; the rest under 40 s | 3.65 |
| Lead, AC-I5-13: six `docker compose build` and six `dev` builds, exports and comparison | one script, one service at a time (`/tmp/ta-i5/T-I5-04/ac13.log`) | within the collector data above |

Disk free: 13 GB at the start, 7.9 GB after AC-I5-13 (the images of the six services in both targets).

## CI (D-069): what CI built and ran for each pull request

| Pull request | Run | Images built | Steps run | Result |
| --- | --- | --- | --- | --- |
| 71 (TD-4), first commit | 47530973893 | (old CI: all 14) | - | cancelled by concurrency: the worker pushed the fix 869b06d (not a failure) |
| 71, 869b06d | 47531483548 | all 14 (old CI) | contracts, lint, tests, compose check, audit | success, 381 s |
| 72 (TD-3), 87ebe05, cold | 47538260714 attempt 1 | all 14: six `dev` targets and the helpers, no `prod` | all steps (old CI) | success, 390 s |
| 72, manual re-run of the same commit (AC-I5-04) | 47538260714 attempt 2 | all 14, every RUN layer CACHED | all steps | success, no package downloaded |
| 72, 130afb9 (report only) | 47544759457 | all 14 | all steps | success |
| 78 (TD-5), dc18bbe | 47552933528 | `dev-tools` and the audit images (planned from the list) | Plan checks, lint-tools, test-tools, boundaries, audit; contracts and compose check skipped | success, 422 s |
| push to `integration/i5` after PR 78 (334f55e) | 47554045610 | every toolchain image (cache warm) | no check | success, 201 s |

| 79 (T-I5-05), 9381152 | 47560850476 | `dev-tools` and the audit images (planned) | tools checks, audit | success, 113 s |
| push to `integration/i5` after PR 79 | 47561599377 | planned from the changed paths (full list before PR 80) | no check | success, 180 s |
| 80 (T-I5-06) | 47562512554, 47563331542 | as PR 78 for `tools` (14 images planned, the list of the changes) | checks of the changed units | success |
| push after PR 80 (`ci.yaml`, `tools/elements`) | 47564263797 | planned by the new push planner | no check | success, 219 s |
| push of the lead's records (documents only, 6309c6d) | 47567669894 | none (`Build toolchain images` skipped, summary line `Push changes need no image; warm-up skipped.`) | planning and guard only | success, 12 s |

Push runs of the day on `integration/i5`: 23 (17 green, 6 cancelled by the next push), 3120 s of runner time in the green ones; most were started by the lead's own record commits (finding 17). After T-I5-06 a push builds only the images of
the changed elements: scratch runs on `integration/scratch-T-I5-06-<case>`: docs only 19 s (no image), `services/web/src` 34 s (`dev-web`), a service Dockerfile 42 s (one image), a new branch 313 s and a manual run 338 s (all 14 images, cold cache).

Scratch pull requests of AC-I5-12 (closed, not merged): (a) 47549548660 `dev-web` and the audit images, `lint-web`, `test-web`, `boundaries-web`, compose check, audit; attempt 2 all layers
CACHED; (b) 47549552542 `make contracts` and the checks of every unit, 533 s; (c) 47549555244 documentation only, every code step skipped, 22 s; (d) 47549559542 all 14 images and the checks of every
unit, 544 s; NC-I5-04 47549563808 failed at `Check the plan` as required, 23 s. The runs (b) and (d) downloaded pip packages: a cold cache of the base branch (finding 15).
Comparison with before: a web-only change used to build 14 images and run every step; it now builds `dev-web` and the audit images and runs the checks of `web`.
