# Iteration 8 summary (lead, 2026-12-12)
Status: all tasks done, merged into `integration/i8` (1d0c7cc); FINISHED. The owner accepted on 2026-12-12 and asked to merge code and records into
`main` by one pull request (from `integration/i8`).

## Result
| Work | PR | Checks |
| --- | --- | --- |
| T-I8-00 contracts 1.5.0 | - | AC-I8-01 PASS |
| T-I8-01 tool descriptions (TD-18) | #96 | AC-I8-02, 03 PASS |
| T-I8-02 one `secrets/` directory (BL-5) | #97 | AC-I8-04..06, NC-I8-01, 02 PASS |
| T-I8-03 message to the owner (BL-1) | #98 | AC-I8-07, 08, NC-I8-03 PASS; AC-I8-11 PASS (owner confirmed receipt) |
| T-I8-04 `dev-up` restarts a named service (TD-16) | #100 | AC-I8-09 PASS |
| T-I8-05 TD-12, TD-15 | #99 | AC-I8-10, 12 PASS |
| T-I8-06 counters and marker fields (TD-17) | #102 | AC-I8-13, 14 PASS |
| T-I8-07 marker presentation in web, web acceptance | #95, #101 | AC-I8-15..19, NC-I8-04 PASS |
| T-I8-08 integrated code | - | AC-I8-20 PASS: market-data 30/0, strategy-execution 19/0, gateway 23/0, web 31/0; dev stack started; AC-I8-21 PASS |

## Secrets, names only
`secrets/` in the root of the project, git-ignored:
- `deploy/prod/`, `deploy/dev/`: `app_account`, `db_{market_data,strategy_management,strategy_outcomes}_password`,
  `{grafana_admin,postgres_admin,prometheus_admin,redis_admin,redis_gateway,rabbitmq_admin,kafka_admin,kafka_ui_admin}_password`,
  `kafka_{gateway,market_data,strategy_execution,strategy_management,strategy_outcomes}_password`,
  `rabbitmq_{strategy_execution,strategy_management}_password`, `prometheus_web.yml`, `session_signing_key`;
  `dev` also `app_password.txt`.
- `deploy/test/<project>/`: throwaway secrets of a test run, removed with its stack.
- `work/` (secrets of the work on the project): `telegram_bot_token`, `telegram_chat_id`.

## Message tool
`tools/owner-message/`, `make owner-message LABEL=Решение|Прерывание|Пауза TEXT="..."`. It is on `integration/i8`, so
until the merge it runs from a worktree of that branch.

## TD-12, cause
The integration tests were wrong, not the service: M3 is aggregated from M1 and published since contract set 1.3.0, but
the tests' tables of timeframes lacked it, and three tests failed. The tests are strengthened; no service code changed
for it.

## CI and intermittent checks
- CI failures: none. Manual re-runs: none (push log `reports/i8-pushes.md`).
- `make audit` reports GO-2026-7049, -7051, -7052 (go1.26.11); non-blocking in CI (D-064), findings 5.
- AC-I3-09: no failure seen.

## Real runs that found what self-tests missed
None recorded.

## Change requests
None.

## Open
- Possible bug in the market structure module: marker events of versions queued during a history read are probably never
  published (findings 2; owner: later iteration).
- Go 1.26.12 pin in `market-data`, a separate pull request (findings 5).
- Old secret files: deleted on 2026-12-12 after the merge, with the owner's consent (21 files in `deploy/secrets/`, the
  templates stay; `~/.claude/ta-dev/`); each had an identical copy in `secrets/` (findings 7).
- Two gaps in the new web checks (findings 10).
- The new marker colours and tooltips are checked by the web set, not looked at on a real chart by a person.

## Cleanup
Removed: the worktrees of the tasks and verifiers, their local branches, `/tmp/ta-i8` logs (the T-I8-08 step summary is
in `reports/i8/lead/`); the worktree `i8-int` after the merge. Kept: GitHub branches, `ta-dev` volumes, images (all
reusable), history of runs, collector CSV.

Findings: `reports/i8-findings.md`. Resources: `reports/i8-resources.md`. Logs: `reports/i8/` (decision logs per agent,
incident log `reports/i8/incidents.md`).
