# Iteration 4: summary

Package 1.3.0 (documentation commit 88443fb). Branch `integration/i4`; final run on 52d8657 plus the test fix of
T-I4-09b (PR 62). Lead: Claude (Opus, then Sonnet 5.5). 2026-11-27 .. 2026-11-30. Status: accepted by the owner
(AC-I4-16, 2026-11-30).

## Results

Final `make acceptance-all` on 52d8657 (2026-11-30, 84 min 58 s, log
`ta-worktrees/acceptance-logs/T-I4-10/acceptance-all.log`):

| Set | Result | Checks | Duration |
| --- | --- | --- | --- |
| market-data | PASS | 28 | 9:07 |
| strategy-execution | PASS | 17 | 8:36 |
| strategy-management | PASS | 14 | 8:46 |
| strategy-outcomes | PASS | 7 | 1:29 |
| gateway | PASS | 22 | 5:55 |
| web | FAIL -> PASS after T-I4-09b | 22/23 -> 23/23 | 13:15 (13:47 in the re-run) |
| system | FAIL | 31/32 | 37:35 |

- AC-I4-12 (web) failed on a defect of the check (CR-T-I4-10-2): it expected M3 to be remembered on a page opened in a
  fresh browser context (empty local storage). Owner decision: the lead fixed the test (T-I4-09b, PR 62); web set
  re-run PASS 23/23, acceptance-selftest 0 (42 passed, catalog complete).
- AC-I3-09 (system) is a known intermittent defect (CR-T-I4-10-3, owner decision 2026-11-30: handed to a later
  iteration). On the merged code it passed twice (141 s, 152 s) and failed once: the page shows the run
  `failed`/`data_rewound` but never reloads the rewound candles.
- Gate steps: AC-I4-01 `make audit` exit 0 (no advisories; `symfony/*` of strategy-management and strategy-outcomes at
  v7.4.24 / v7.4.25, list in reports/T-I4-02.md); every `uses:` pinned by commit hash and on Node.js 24 (checkout
  v7.0.1, setup-buildx v4.4.1, github-script v9.0.0); no Node.js 20 warning (T-I4-02; CI log of the last pull request, PR 62 run 46396010329: 0 matches). AC-I4-15 `make lint` exit 0
  (services and tools; the acceptance suite's own lint runs at the start of every set, owner decision on
  CR-T-I4-10-1). AC-I4-02/03 pass in the sets (image names, isolation); `make compose-check` 0.
- Every automated check of acceptance-i4.md passes except AC-I3-09 (known defect above).

## CI (AC-I4-17, D-069)

- Toolchain image cache: cold build step 644 s / job 14 min 10 s (run 46011540582); warm 152 s / job 5 min 23 s (run
  46013912671, every vertex CACHED); manual re-run of an unchanged commit (46023647165 attempt 2): build step 2 min 25 s,
  job 5 min 15 s, nothing downloaded. Typical warm PR runs 5 .. 9 min.
- Broken toolchain build (scratch PR 43, run 46013959693): failed at `Build toolchain images` naming
  dev-market-data, the checks were skipped, no retry; PR closed unmerged.
- `make ci-cache-report` and `make ci-cache-clean` (without `CONFIRM=1`: lists only, deletes nothing) checked in T-I4-01.

Every CI failure and manual re-run of the iteration:

| Date | PR / branch | Run id | Failed step | Cause | Action |
| --- | --- | --- | --- | --- | --- |
| 2026-11-27 | PR 42 (f544617) | 46011540582 | Unit tests | base red: strategy-execution decoder vs the M3 contract examples (CR-T-I4-01-1) | none; owner pulled T-I4-07a forward |
| 2026-11-27 | PR 42 (e710697) | 46013912671 | Unit tests | same | none |
| 2026-11-27 | PR 43 scratch | 46013959693 | Build toolchain images | intended broken package (T-I4-01 verification) | PR closed unmerged |
| 2026-11-27 | PR 42 (3a7a2c7) | 46023647165 | none (green) | prescribed manual re-run of an unchanged commit (warm cache) | re-run by the lead |
| 2026-11-27 | integration/i4 (32242f7) | 46026758550 | (cancelled) | warm-up cancelled by concurrency after a lead push | process fix: no lead push while a warm-up runs |
| 2026-11-27 | PR 45 (T-I4-02) | 46027081947 | Build toolchain images | pecl.php.net HTTP 500 (outside the code), cold cache | re-run by hand (--failed) by the lead |
| 2026-11-27 | PR 46 (T-I4-03) | 46027295680 | Build toolchain images | pecl download failed (outside the code), cold cache | re-run by hand (--failed) by the lead |

## Catalog

`tests/acceptance/CATALOG.md`: 95 checks mapped, none left unmoved (`make acceptance-catalog`: complete). 23 checks
were split across sets (service part in the service set, the page part in web, whole-stack parts in system); 8 rows
name a part merged into or superseded by another check. Checks per set in the final run: market-data 28,
strategy-execution 17, strategy-management 14, strategy-outcomes 7, gateway 22, web 23, system 32 (a check split
over sets is counted in each).

## Durations

| Set | Target | Iteration 4 final | At the gate on the iteration 3 services (36df5db) |
| --- | --- | --- | --- |
| market-data | 10 min | 9:07 | 9:50 |
| strategy-execution | 10 min | 8:36 | 13:14 |
| strategy-management | 10 min | 8:46 | 8:21 |
| strategy-outcomes | 10 min | 1:29 | 2:11 |
| gateway | 10 min | 5:55 | 9:31 |
| web | 10 min | 13:15 (over) | 14:21 (over) |
| system | 30 min | 37:35 (over) | 35:07 (over) |
| all | | 84:58 | 93:35 |

Iteration 3: the fast set took 32 min and the regression 97 min for every check. In iteration 4 a change of one
service runs one set of 1.5 .. 13 min (example: a strategy-outcomes change selects only strategy-outcomes, 1:29); web
and system stay over their targets.

## Deviations and substitutions

- T-I4-01: CI sets `TOOLCHAIN_PREBUILT=1` and the Makefile only inspects the loaded tag instead of a cache-hit docker
  build (same effect); `tools/dev/lint.sh`, `test.sh`.
- T-I4-07a: the `Timeframe` part of T-I4-07 pulled forward (owner decision on CR-T-I4-01-1).
- T-I4-02a: race in deploy/wait-ready.sh fixed by the lead (iteration 3 code).
- T-I4-04a: guard pattern fixed by the lead (CR-T-I4-04-1).
- T-I4-05: done in steps by several workers; T-I4-05b web freshness timer (CR-T-I4-05-1 option 1); NC-I2-07 10 s
  reconnection margin (CR-T-I4-05-2, owner accepted).
- Gate "Split accepted": the system set re-run alone after a local-branch false positive of AC-I2-14 was removed.
- T-I4-07, T-I4-08, T-I4-06: no separate verifying agent for small changes or when the 7-day usage was at 90 %; the
  lead re-ran the checks itself.
- T-I4-09: management part of AC-I4-11 aligned with the owner decision on CR-T-I4-09-1.
- T-I4-10: the separate system set and `make acceptance BASE=origin/main` were not run: after PR 61 the code was the
  code of the T-I4-06 system run (PASS), and the selection against `main` chooses every set, i.e. the same as
  `acceptance-all`, which ran once from a clean worktree.

## Open change requests (for the documentation repository)

CR-T-I4-01-1, 04-1, 05-1, 05-2 (NC-I2-07 in acceptance.md), 09-1 (reword design-i3.md line 95 and the management
part of AC-I4-11), 10-1 (AC-I4-15 wording), 10-2 (AC-I4-12 test, fixed), 10-3 (AC-I3-09, next iteration), 10-4
(selection: `contracts/*.md` selects no set). CR-LEAD-I4-3 was accepted as D-073 and CR-LEAD-I4-4 fixed (3ef5652); the lead's other requests are in the state file.

## Known limitations

- AC-I3-09 intermittent (CR-T-I4-10-3): after a restart from the start the page sometimes misses the rewind.
- Web and system sets over their duration targets; system set peaks at load 8.7 during build and start.
- A change of `contracts/streams.md` or `ws-protocol.md` selects no set (CR-T-I4-10-4).
- The status line's usage file is refreshed only while a session answers (refreshInterval does not fire while waiting);
  fixed for `usage-wait-stop` by CR-LEAD-I4-4, the root cause stays.

## AC-I4-16 (owner)

Owner acceptance 2026-11-30: (a), (b), (c) accepted; old duplicate images of iterations 1 .. 3 deleted on the owner's
instruction (reports/i4-resources.md); the full T-I4-10 sequence not needed (covered by acceptance-all).

(a) Working stack in replay mode on the real files: chart, switch to M3 and back, `demo-h1-direction` events on M3.
(b) Two example changes on local scratch branches (worktree `ta-worktrees/i4-16-scratch`, never pushed or merged),
compared with `integration/i4`:

| Branch | Change | `make acceptance-plan BASE=integration/i4` |
| --- | --- | --- |
| scratch/i4-16-service | comment in `services/strategy-outcomes/src/Domain/EventDetails.php` | strategy-outcomes |
| scratch/i4-16-contracts | description in `contracts/schemas/candle-message.schema.json` | every service set and system |

Run in the worktree: `git checkout scratch/i4-16-service && make acceptance-plan BASE=integration/i4`, then the same
for `scratch/i4-16-contracts`.
(c) Images and durations: `reports/i4-resources.md`; old duplicate images listed there for the owner's decision.

## Lead's view for iteration Strategy

- Diagnose AC-I3-09 first, with the browser console and the gateway's WebSocket forwarding captured during the system
  set (the set removes its project at the end, so the capture must run during the set).
- Bring web (13 min) and system (37 min) under their targets: the web set's waits and the system set's image builds
  and start dominate.
- Resolve CR-T-I4-10-4 before relying on the selection for contract prose changes.
- Usage: the 7-day limit reached 90 % at the end of this iteration; long worker diagnoses with several system runs
  were the main cost. Prefer one capture-enabled run over repeated plain re-runs.
