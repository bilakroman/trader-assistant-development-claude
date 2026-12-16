# Iteration 9 summary (lead, 2026-12-16)
Status: all tasks done and merged into `integration/i9` (code head ac24050); the owner accepted the live check on
2026-12-16. Not yet in `main`: the merge waits for the owner's word.

## Result
| Work | PR | Checks |
| --- | --- | --- |
| T-I9-00 rows, pin, plan | - | AC-I9-01 |
| T-I9-01 log tool | #104 | AC-I9-02 (verifier 01-V) |
| T-I9-02 `wait-for ci-run`, `wait-sweep` | #105 | AC-I9-03..05 (02-V) |
| T-I9-03 pause of the replay, Go 1.26.12 | #107 | AC-I9-06..09, 16 (03-V) |
| T-I9-04 markers of the module, TD-19 | #106 | AC-I9-10..12 (04-V) |
| T-I9-05 pause control in gateway and web | #108 | AC-I9-13..15, 17 (05-V) |
| T-I9-07 former external-liquidity markers (live check remarks) | #109, #110 | dev acceptance of strategy-execution |
| T-I9-08 browser ports of `ta-dev` on 0.0.0.0 (owner) | #111 | lint-tools, test-tools |
| T-I9-09 defaults ATR 7 x 2 (owner) | #112 | 649 unit tests, lint, boundaries |

## AC-I9-18, dev acceptance on integrated code
| Service | Code | Result |
| --- | --- | --- |
| market-data | 1905d83 | 37 PASS / 0 FAIL; no change of its code since |
| gateway | 1905d83 | 26 / 0; no change since |
| web | 1905d83 | 37 / 0; no change since |
| strategy-execution | ac24050 (final) | 21 / 0, run 20261216T120108Z-dev-strategy-execution |

## AC-I9-19, the owner's verdict
First check (2026-12-14): pause, resume, stop and start work; three remarks on markers (findings 13..15).
Remarks 2 and 3: rule of hiding changed (findings 14a, 14b, 15a). Remark 1: tech debt. Then the owner ran the
module with ATR 7 x 2, asked to make it the default and accepted: "принимаю, повторный просмотр вживую не требуется"
(2026-12-16). The acceptance run on the final code is automated; the owner did not look at ac24050 itself.
Explanation of the module as built: `reports/i9-market-structure-algorithm.md`.

## TD-19, audit
- TD-19: not reproducible in the service as wired; fixed with a unit test on the domain class (findings 3).
- `make audit`: red on `npm audit` of `gateway`, `tar` (high), deferred by the owner to 2026-12-21 (findings 7);
  `cross-spawn` (critical) fixed (cd731f2). Go, Python, `web`, PHP scans clean.

## CI, intermittent checks
- CI failures: none seen. Manual re-runs: none (`reports/i9-pushes.md`).
- AC-I3-09: no failure recorded.

## Real runs that found what self-tests missed
- The owner's live check: hidden former external liquidity and the missing marker at a trend break (findings 14, 15);
  the sets expected the then-required behaviour, so this is a gap of the requirements (MS-39, MS-47).

## Change requests
- CR-T-I9-07-1: keep former external-liquidity markers (MS-39, MS-47).
- CR-T-I9-08-1: browser-facing ports of the dev stack on 0.0.0.0.
- CR-T-I9-09-1: ATR defaults 7 and 2 (MS-21 says 14 and 1.5).

## Open
- Display of several groups on one candle (findings 13): tech debt.
- `tar` in `gateway` (2026-12-21).
- A candidate of internal liquidity appears at any erasing of a level against the trend, without a threshold (MS-14);
  the owner asked why on 2026-12-15; no change requested.
- Kept former external markers are not in the snapshot restored after a restart of the service.
- README of set `10-storage-and-events` does not match its regenerated `expected.json`.
- Comment "the ATR needs 14" in `tests/acceptance/sets/strategy-execution/test_d_market_structure.py:68` (protected).

## Deviations of the lead
- `deploy/compose.dev.yaml` changed (owner agreed): the checks of every unit were not run locally, only those of
  `tools` and the CI of PR #111.
- The push log and the lead's decision log were not kept after 2026-12-14; the push log is completed from GitHub,
  the decisions are in the state file, the briefs and the change requests.
- Workers of T-I9-08-1 and T-I9-09-1 left no decision log. T-I9-07-2 was reviewed by its diff, without a verifier;
  T-I9-07-1, 08-1, 09-1 had no verifying agent either (the lead checked the diff, the CI and, for 07-1 and 09-1,
  the dev acceptance).

## Logs and transcripts
- Decision logs: `reports/i9/<agent>/decisions.md`; incidents: `reports/i9/incidents.md`.
- Transcripts: `transcripts/i9/sessions` (4 lead sessions and their agents), logs in `transcripts/i9/logs`
  (ignored by git once `integration/i9` is in the checkout). Missing: logs under `/tmp/ta-i9` and scripts lost at
  reboots; the end of the last session after the copy; sessions of the documentation repository.

## Cleanup
See `i9-build-state.md`.
