# Iteration 3: summary

Package 1.2.0 (documentation commit fb5759d). Branch `integration/i3`; `main` untouched until the owner accepts.

## Tasks

| Task | PR | Status |
| --- | --- | --- |
| T-I3-01 test isolation | 29 | accepted, merged |
| T-I3-02 market-data (import, replay, aggregation with gaps) | 32 | accepted, merged |
| T-I3-03 strategy-execution (strategy API, five demo strategies) | 30 | accepted, merged |
| T-I3-04 strategy-management and gateway | 28 | accepted, merged |
| T-I3-05 web (H1, source label, runtime config) | 31 | accepted, merged |
| T-I3-06 integration (two modes, upgrade check) | 33 | accepted, merged |
| T-I3-07 acceptance tests | 34, 36 | merged (36 fixes three test-harness defects) |
| T-I3-08 defects, final runs, reports | 35, 36 and this report | done by the lead |

Defects found after integration and fixed: `data_rewound` unknown to strategy-management and gateway (T-I3-04); gateway dropped `histdata` candles (`CANDLE_SOURCES`); `make up` printed no import hint and `wait-ready.sh` could not see a restarting container; `acceptance-regression` called the wrong runner. AC-I3-09 failure in the first suite run came from the dropped candles; the web needed no change.

## Automated checks (final runs, 2026-11-24, from a clean state)

- `make acceptance` (fast set): PASS, 1927 s; AC-I3-01..14, 16, 18, 20 and NC-I3-01..08 pass, including the `make clean-test` part of AC-I3-01.
- `make acceptance-regression`: PASS, 5833 s; the (R) checks and all iteration 1 and 2 checks in generator mode (AC-I3-15).
- Every task PR had a green CI run before merge; verification by a separate agent for T-I3-01..06.

## AC-I3-19 (real data smoke)

Run on one file only (EURUSD, owner instruction): 695 513 rows imported equal to the data lines, second run all `unchanged`, replay `source` `histdata`, 24 strategy events in 5 minutes, no memory problems. Time and memory are recorded, not thresholds (owner). Details in `reports/i3-resources.md`. Six of seven files were not run.

## AC-I3-17 (owner acceptance, 2026-11-24)

Working stack on the real files (seven files imported in 2 min 48 s), secrets rotated. Owner confirmed: (a) replay from the first row 2025-01-01T22:00Z, M1/M5/H1 switch, H1 replays, source label `Historical data (histdata) EURUSD`; (b) all five strategies show their markers (`every-fifth-candle`, `demo-buy`, `demo-sell`, `demo-message`, `demo-h1-direction`; the H1 direction was not compared candle by candle, the owner accepted it as correct); (c) axis time zone: winter start 2025-01-15T00:00Z shows 01:00 at UTC+1, summer start 2025-07-15T00:00Z shows 02:00 (UTC+2). AC-I2-18 is closed.

## Open items

- Dependency vulnerabilities (found 2026-11-27, after the iteration was merged): `composer audit` reports 6 advisories in `symfony/framework-bundle`, `symfony/http-kernel` and `symfony/routing` of `strategy-management` (probably also `strategy-outcomes`); fixed versions exist (7.4.24 and later on the 7.4 line). To be fixed in a separate pull request; since D-064 the CI audit reports them as a warning without blocking, while the acceptance `make audit` still requires exit 0.
- Image names: `gateway` and `strategy-execution` in `deploy/compose.yaml` have no `image:` name, so every Compose project builds its own copy (`ta-test-gateway`, `ta-test-07-gateway`, `trader-assistant-gateway`, ...) and test runs leave duplicate images. Give both an explicit name like the other services (`trader-assistant/gateway:local`, `trader-assistant/strategy-execution:local`).
- CI runtime: `actions/checkout` v4.2.2 targets Node.js 20, which GitHub has deprecated (runs are forced to Node.js 24 with a warning). Update the action to a release built for Node.js 24, pinned by commit hash.
- Fast set takes 32 minutes against the 15-minute target; the acceptance suite leaves its `ta-test` project stopped but present, and a running one blocks the next test stack on the port offset.
- Only `make clean-test`, `docker prune` and volume removal of own projects were used; nothing else was deleted from the disk.

## Closed after the report

- Secrets were rotated on 2026-11-24 together with the acceptance (working volumes of iteration 2 destroyed with the owner's yes). The copies of the old secret files (`~/ta-secrets-old-2026-11-24`) were deleted by the owner. The leaked old values stay in the git history of the private repository; by the owner's decision of 2026-11-20 rotation is enough, no history rewrite.
- The plan-file rule of `AGENTS.md` (plan file `plans/<task-id>.md`, context recovery) is in the documentation repository as D-061 (commit `2338a6c`, 2026-11-24, `packages/i3/AGENTS.md`).
- The `BUY n/12` (`SELL n/12`) wording of `design-i3.md` is clarified in the documentation repository as D-062 (same commit, `packages/i3/design.md`): the texts are `BUY k`, where `k = n / 12`; the owner confirmed this reading on 2026-11-24, it matches the service and the oracle, no code change.

## Incidents

- First branch cut from a stale local `main` (workers blocked, fixed by merging origin/main).
- Working secrets committed by `git add -A` and pushed to the private repository; untracked afterwards, history keeps them (see open items).
- A verifier ran `make clean-test` and removed a worker's stack; verifiers use their own project names since.
- A host (VM) crash on 2026-11-24 interrupted T-I3-07; its worker resumed from its branch and transcript.
