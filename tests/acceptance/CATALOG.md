# Acceptance check catalog

Every check id of `docs/acceptance.md` (iterations 1 and 2, with the iteration 1 ids it names),
`docs/acceptance-i3.md`, `docs/acceptance-i4.md` and of the mapping in `docs/design-i4.md` ("Where the existing
checks go"): the set or sets it runs in, the tests that carry its id, and how it runs or which step of the iteration
gate covers it.

- **Tests** is generated from the code: `make acceptance-catalog` (`python -m acceptance.setcatalog write`) writes
  every test function of `sets/` and `selftest/` whose name carries the id. Everything else is written by hand.
- **Self-check** (`make acceptance-selftest`, AC-I4-06): fails when an id of those documents has no row, when a row
  or a test names an id that does not exist, when the Tests column is not current, when a test is in a set its row
  does not name, and when a row names a set without a test and without a marker.
- **Markers.** `not moved yet` marks a check (or part of a split check) that still runs only in the iteration 3 suite
  (`checks/`, `make acceptance-i3`); the self-check accepts it only while `checks/` exists, so T-I4-05 must remove
  every one. `not written yet` marks a check of iteration 4 that a later task writes.
- **Split checks** name every set they go to; the Mode column says which part went where. A part that is moved keeps
  its pass condition (`docs/design-i4.md`, "Rules of the move").
- `each service set`: the test lives in `sets/common/` and runs in every service set.

| ID | Set | Tests | Mode | Notes |
| --- | --- | --- | --- | --- |
| AC-I1-01 | system | - | not moved yet | iteration 1 start of the stack; superseded by AC-I2-01 (clean start), no test of its own in the iteration 3 suite |
| AC-I1-02 | web, system | - | not moved yet (iteration 3 suite: `checks/test_page.py::test_AC_I1_02`) | kept by AC-I2-17 |
| AC-I1-03 | web, system | - | not moved yet (iteration 3 suite: `checks/test_page.py::test_AC_I1_03`) | kept by AC-I2-17 |
| AC-I1-04 | market-data, strategy-execution | `sets/market-data/test_a_generator.py::test_AC_I1_04_candle_stream_part` | split: candle stream part moved (consume `market.candles.v1` for 22 x T in generator mode: every message validates, the closed M1 candles are `candle.closed`, at least 20 of them, exactly one minute apart, each closed once: the candles that four `every-fifth-candle` events 5 minutes apart need); the events and `marker-times` are superseded by AC-I2-06 and AC-I2-08 (acceptance.md, AC-I2-17) and not moved yet with them (strategy-execution) | the iteration 1 check had no test of its own in the iteration 3 suite; condition from acceptance.md of iteration 1 (package 1.0.0) |
| AC-I1-05 | strategy-execution, web | - | not moved yet | superseded by AC-I2-08 (acceptance.md, AC-I2-17) |
| AC-I1-06 | market-data | `sets/market-data/test_a_generator.py::test_AC_I1_06_same_history_after_restart` | moved: first 300 candles of `GET /api/v1/candles` at market-data before and after the set's stack (market-data, PostgreSQL, Kafka) is stopped and started with its volumes (`make down && make up` of this service); identical `open_time`, `open`, `high`, `low`, `close` | old test: `checks/test_api.py::test_AC_I1_06` (through web); same condition |
| AC-I1-07 | each service set, system | - | not moved yet (iteration 3 suite: `checks/test_stack.py::test_AC_I1_07`) | every payload validates; in the sets the same rule is AC-I4-14 |
| AC-I1-11 | market-data, system | `sets/market-data/test_a_generator.py::test_AC_I1_11_other_generator_settings` | split: service part moved (empty database, `GENERATOR_CANDLE_INTERVAL_MS=1000`, `GENERATOR_SEED=7`, `GENERATOR_HISTORY_CANDLES=100`: pace of the first versions of M1 candles on `market.candles.v1` within 20 % of 1 s and at most 0.6 x the default 2 s; 100 history candles served, not identical to seed 42); "the page shows at least 100 candles" needs web and gateway: not moved yet (system) | old test: `checks/test_api.py::test_AC_I1_11` (pace over the WebSocket of web, history through web); same thresholds |
| AC-I2-01 | system | - | not moved yet (iteration 3 suite: `checks/test_i2_infra.py::test_AC_I2_01`) | - |
| AC-I2-02 | gateway, web | - | not moved yet (iteration 3 suite: `checks/test_i2_access.py::test_AC_I2_02`) | - |
| AC-I2-03 | gateway, web | - | not moved yet (iteration 3 suite: `checks/test_i2_access.py::test_AC_I2_03`) | - |
| AC-I2-04 | gateway, web | - | not moved yet (iteration 3 suite: `checks/test_i2_access.py::test_AC_I2_04`) | split: session part gateway, page part web |
| AC-I2-05 | web | - | not moved yet (iteration 3 suite: `checks/test_i2_chart.py::test_AC_I2_05`) | - |
| AC-I2-06 | strategy-management, web | - | not moved yet (iteration 3 suite: `checks/test_i2_runs.py::test_AC_I2_06`) | split: REST and command parts strategy-management |
| AC-I2-07 | strategy-management, web | - | not moved yet (iteration 3 suite: `checks/test_i2_runs.py::test_AC_I2_07`) | split: REST and command parts strategy-management |
| AC-I2-08 | web, system | - | not moved yet (iteration 3 suite: `checks/test_i2_runs.py::test_AC_I2_08`) | - |
| AC-I2-09 | strategy-management, system | - | not moved yet (iteration 3 suite: `checks/test_i2_runs.py::test_AC_I2_09`) | the count of stored events against the stream before the restart stays in the system set |
| AC-I2-10 | gateway, system | - | not moved yet (iteration 3 suite: `checks/test_i2_chart.py::test_AC_I2_10`) | split: buffer part gateway |
| AC-I2-11 | system | - | not moved yet (iteration 3 suite: `checks/test_i2_chart.py::test_AC_I2_11`) | - |
| AC-I2-12 | system | - | not moved yet (iteration 3 suite: `checks/test_i2_infra.py::test_AC_I2_12`) | - |
| AC-I2-13 | system | - | not moved yet (iteration 3 suite: `checks/test_i2_infra.py::test_AC_I2_13`) | in the service sets the same rule is AC-I4-14 |
| AC-I2-14 | system | - | not moved yet (iteration 3 suite: `checks/test_i2_infra.py::test_AC_I2_14`) | inspection; `make audit` part: gate step `make audit` (AC-I4-01) |
| AC-I2-15 | gate | - | gate step `make measure` (iteration 3 suite: `checks/test_i2_infra.py::test_AC_I2_15`) | resources recorded in reports/i4-resources.md |
| AC-I2-16 | gate | - | gate step `make lint` (stack stopped) | same as AC-I3-20 and AC-I4-15 |
| AC-I2-17 | web, market-data, system | - | derived: the iteration 1 checks in their sets; AC-I1-06 and AC-I1-11 (service part) moved to market-data (their own rows); AC-I1-02, AC-I1-03 (web, system) and AC-I1-07 not moved yet | see the rows of AC-I1-02, 03, 06, 07, 11 |
| AC-I2-18 | owner | - | owner, manual | closed in iteration 3 by AC-I3-17 (c) |
| AC-I2-19 | system | - | not moved yet (iteration 3 suite: `checks/test_i2_infra.py::test_AC_I2_19`) | - |
| AC-I2-20 | web | - | not moved yet (iteration 3 suite: `checks/test_i2_chart.py::test_AC_I2_20`) | - |
| AC-I2-21 | web | - | not moved yet (iteration 3 suite: `checks/test_i2_chart.py::test_AC_I2_21`) | - |
| NC-I1-01 | market-data | `sets/market-data/test_a_generator.py::test_NC_I1_01_candles_without_instrument` | moved: `GET /api/v1/candles` without `instrument` at market-data: 400, `application/problem+json`, `code` `VALIDATION_FAILED` | the iteration 1 check had no test of its own in the iteration 3 suite |
| NC-I1-02 | gateway | - | not moved yet | iteration 1 negative check; no test of its own in the iteration 3 suite |
| NC-I1-04 | gateway | - | not moved yet | iteration 1 negative check; no test of its own in the iteration 3 suite |
| NC-I1-05 | strategy-execution | - | not moved yet | same as NC-I2-04 and NC-I3-07 (one test, strictest condition, design-i4 rule 3 of the move) |
| NC-I2-01 | gateway | - | not moved yet (iteration 3 suite: `checks/test_i2_access.py::test_NC_I2_01`) | - |
| NC-I2-02 | strategy-management | - | not moved yet (iteration 3 suite: `checks/test_i2_access.py::test_NC_I2_02`) | - |
| NC-I2-03 | strategy-management | - | not moved yet (iteration 3 suite: `checks/test_i2_access.py::test_NC_I2_03`) | - |
| NC-I2-04 | strategy-execution | - | not moved yet (iteration 3 suite: `checks/test_i2_runs.py::test_NC_I2_04`) | - |
| NC-I2-05 | strategy-outcomes, system | `sets/strategy-outcomes/test_events.py::test_NC_I2_05_worker_stopped_every_event_stored_once` | split: storage part moved (worker of the set stopped by the runner for 10 x T while the check publishes the run's events; every event stored exactly once, count and sequences 1..n); live-markers part not moved yet (iteration 3 suite: `checks/test_i2_runs.py::test_NC_I2_05`) | old test: `checks/test_i2_runs.py::test_NC_I2_05`; same pass condition for the storage part |
| NC-I2-06 | strategy-execution | - | not moved yet (iteration 3 suite: `checks/test_i2_runs.py::test_NC_I2_06`) | - |
| NC-I2-07 | strategy-execution | - | not moved yet (iteration 3 suite: `checks/test_i2_runs.py::test_NC_I2_07`) | - |
| NC-I2-08 | gateway | - | not moved yet (iteration 3 suite: `checks/test_i2_access.py::test_NC_I2_08`) | - |
| AC-I3-01 | system | - | not moved yet (iteration 3 suite: `checks/test_i3_infra.py::test_AC_I3_01`) | - |
| AC-I3-02 | market-data | `sets/market-data/test_b_import.py::test_AC_I3_02_import_idempotent_and_replace` | moved: the import scenario of run-fast.sh (`make import-histdata` against the set's project with market-data stopped: twice, changed copy, `--replace`); same database queries and assertions | old test: `checks/test_i3_import.py::test_AC_I3_02`; memory of the import container: not asserted by the old test either (an OOM kill would fail the exit code) |
| AC-I3-03 | market-data | `sets/market-data/test_b_import.py::test_AC_I3_03_import_failures` | moved: invalid files, `HISTDATA_DIR` unset and not a directory (no import container), refusal while the replay of the set's market-data runs (1 candle per second) | old test: `checks/test_i3_import.py::test_AC_I3_03` |
| AC-I3-04 | market-data | `sets/market-data/test_c_replay.py::test_AC_I3_04_replay_start` | moved: one replay at 100 candles per second watched from its first message (restart of market-data); REST of market-data itself | old test: `checks/test_i3_replay.py::test_AC_I3_04`; same rate tolerance (median of 2 s windows within 20 %) |
| AC-I3-05 | market-data, system | `sets/market-data/test_c_replay.py::test_AC_I3_05_history_limited_to_cursor` | split: history limited to the cursor and the internal endpoint (full fixture, oracle, unknown instrument 404) moved; "not served by the gateway or web, no container port published" needs the whole stack: not moved yet (system) | old test: `checks/test_i3_replay.py::test_AC_I3_05`; a service set publishes no port at all (AC-I4-03) |
| AC-I3-06 | market-data | `sets/market-data/test_c_replay.py::test_AC_I3_06_aggregation_with_gaps` | moved: after `finished`, M5, M15, H1 of market-data equal the oracle | old test: `checks/test_i3_replay.py::test_AC_I3_06` |
| AC-I3-07 | market-data | `sets/market-data/test_c_replay.py::test_AC_I3_07_stream_rules` | moved: stream rules over the watched replay, nothing after the last candle | old test: `checks/test_i3_replay.py::test_AC_I3_07`; same settle time |
| AC-I3-08 | web, system | - | not moved yet (iteration 3 suite: `checks/test_i3_page.py::test_AC_I3_08`) | - |
| AC-I3-09 | market-data, strategy-execution, web, system | `sets/market-data/test_d_restart.py::test_AC_I3_09_restart_from_start_rewinds_the_stream` | split: market-data part moved (restart half way with `from-start`: the first M1 candle after it is the first fixture row, every key's `sequence` continues above the highest earlier value; replay at 50 candles per second); the run `failed` with `data_rewound` (strategy-execution), the page's full load (web) and the whole path (system): not moved yet | old test: `checks/test_i3_runs.py::test_AC_I3_09` |
| AC-I3-10 | market-data | `sets/market-data/test_d_restart.py::test_AC_I3_10_restart_continue` | moved: `REPLAY_ON_RESTART=continue`, `make replay-reset` with market-data stopped then a start from the first row, restart half way, no candle published twice, final M1, M5, M15, H1 equal the fixture and the oracle; replay at 50 candles per second | old test: `checks/test_i3_runs.py::test_AC_I3_10` |
| AC-I3-11 | strategy-outcomes, strategy-execution, web, system | `sets/strategy-outcomes/test_events.py::test_AC_I3_11_stored_events_equal_the_oracle` | split: storage part moved (the oracle's events of each of the five demo strategies, published by the check, are stored and returned by REST exactly: same comparison as before, `EventMatcher.stored_tuple` against `ExpectedEvent.as_tuple`, sequence 1..n, strategy, instrument, timeframe M5, every event type stored); the events against the oracle (strategy-execution), markers on the page (web) and the replay run (system) not moved yet (iteration 3 suite: `checks/test_i3_runs.py::test_AC_I3_11`, `test_AC_I3_11_event_types`) | old test: `checks/test_i3_runs.py::test_AC_I3_11` |
| AC-I3-12 | strategy-execution | - | not moved yet (iteration 3 suite: `checks/test_i3_runs.py::test_AC_I3_12`) | - |
| AC-I3-13 | web | - | not moved yet (iteration 3 suite: `checks/test_i3_page.py::test_AC_I3_13`) | - |
| AC-I3-14 | market-data, system | `sets/market-data/test_e_configuration.py::test_AC_I3_14_one_instrument_per_stack` | split: market-data part moved (`MARKET_INSTRUMENT=GBPUSD`: source `replay` `GBPUSD`, EURUSD candles 404 `NOT_FOUND`, GBPUSD M1 equal the fixture, M5, M15, H1 the oracle); the run (`POST /api/v1/runs` GBPUSD and EURUSD 404), its events and the page: not moved yet (system) | old test: `checks/test_i3_page.py::test_AC_I3_14` |
| AC-I3-15 | system | - | not moved yet (iteration 3 suite: `run-regression.sh`) | one end-to-end scenario in generator mode in the system set; the iteration 1 and 2 checks run in their sets |
| AC-I3-16 | system | - | not moved yet (iteration 3 suite: `checks/test_i3_infra.py::test_AC_I3_16`) | `make contracts` and the ledger; in the service sets the same rule is AC-I4-14 |
| AC-I3-17 | owner | - | owner, manual | - |
| AC-I3-18 | system | - | not moved yet (iteration 3 suite: `checks/test_i3_infra.py::test_AC_I3_18`) | `make audit` part: gate step `make audit` |
| AC-I3-19 | gate | - | gate step: real data smoke by the lead | - |
| AC-I3-20 | gate | - | gate step `make lint` (stack stopped) | the iteration 3 suite read its result: `checks/test_i3_infra.py::test_AC_I3_20` |
| NC-I3-01 | market-data, system | `sets/market-data/test_e_configuration.py::test_NC_I3_01_replay_without_imported_data` | split: service part moved (a market-data process of the set in replay mode for an instrument with nothing imported exits with code 2, its log names `make import-histdata`, the topic's end offsets are unchanged); `make up` printing the hint and exiting non-zero, and no other service becoming ready, are about the host Makefile and the whole stack: not moved yet (system) | old test: `checks/test_i3_import.py::test_NC_I3_01` |
| NC-I3-02 | market-data, web | `sets/market-data/test_e_configuration.py::test_NC_I3_02_start_after_the_data` | split: market-data part moved (ready, `finished` without `cursor_time`, nothing published, observed from before the start); page part (`replay-finished`): not moved yet (web) | old test: `checks/test_i3_page.py::test_NC_I3_02` |
| NC-I3-03 | market-data | `sets/market-data/test_e_configuration.py::test_NC_I3_03_invalid_values_stop_the_service` | moved: a market-data process of the set with each invalid value exits non-zero and names the variable | old test: `checks/test_i3_import.py::test_NC_I3_03` |
| NC-I3-04 | strategy-management | - | not moved yet (iteration 3 suite: `checks/test_i3_import.py::test_NC_I3_04`) | - |
| NC-I3-05 | market-data | `sets/market-data/test_a_generator.py::test_NC_I3_05_internal_endpoint_absent_in_generator_mode`<br>`sets/market-data/test_c_replay.py::test_NC_I3_05_internal_endpoint_errors` | moved: 404 in generator mode; 400 without `from` or `to`, `limit` honoured oldest first in replay mode | old tests: `checks/test_i3_import.py::test_NC_I3_05_generator`, `test_NC_I3_05_replay` |
| NC-I3-06 | strategy-execution | - | not moved yet (iteration 3 suite: `checks/test_i3_runs.py::test_NC_I3_06`) | - |
| NC-I3-07 | strategy-execution | - | not moved yet (iteration 3 suite: `checks/test_i3_runs.py::test_NC_I3_07`) | - |
| NC-I3-08 | system | - | not moved yet (iteration 3 suite: `checks/test_i3_page.py::test_NC_I3_08`) | - |
| AC-I4-17 | gate | - | gate step: CI runs of the iteration (T-I4-01) | - |
| AC-I4-01 | gate | - | gate step `make audit` and the CI log | - |
| AC-I4-02 | system | - | not written yet (T-I4-05) | - |
| AC-I4-03 | each service set | `sets/common/test_set_end.py::test_AC_I4_03_set_isolation` | last check of every service set; the facts come from the runner on the host (`collect-containers`) | the expected rows are written down in `acceptance/settable.py`, independent of `sets/<set>/set.env` |
| AC-I4-04 | selftest | `selftest/test_selection.py::test_AC_I4_04_selection_examples`<br>`selftest/test_selection.py::test_AC_I4_04_unmapped_path_reason`<br>`selftest/test_selection.py::test_AC_I4_04_documentation_only_needs_no_set`<br>`selftest/test_selection.py::test_AC_I4_04_every_set_says_why`<br>`selftest/test_selection.py::test_AC_I4_04_command_line_prints_the_library_plan` | `make acceptance-selftest` (no stack) | `make acceptance-plan` prints the same selection for the working copy |
| AC-I4-05 | each service set, system | `sets/common/test_set_start.py::test_AC_I4_05_forced_failure_switch` | first check of every set (the switch `ACCEPTANCE_FORCE_FAIL=1` of `run-set.sh`); removal of the project on exit, failure and interrupt by `run-set.sh` | the system set gets the same check when its checks are moved (T-I4-05) |
| AC-I4-06 | selftest | `selftest/test_catalog.py::test_AC_I4_06_catalog_is_complete`<br>`selftest/test_catalog.py::test_AC_I4_06_missing_id_fails`<br>`selftest/test_catalog.py::test_AC_I4_06_test_with_unknown_id_fails`<br>`selftest/test_catalog.py::test_AC_I4_06_not_moved_marker_expires_with_the_old_suite` | `make acceptance-selftest` (this catalog's self-check) | - |
| AC-I4-07 | all | - | `make acceptance-all` from a clean state | gate of the split (T-I4-05) |
| AC-I4-08 | market-data | - | not written yet (T-I4-09) | - |
| AC-I4-09 | market-data | - | not written yet (T-I4-09) | - |
| AC-I4-10 | gateway | - | not written yet (T-I4-09) | - |
| AC-I4-11 | strategy-execution, strategy-management, strategy-outcomes | - | not written yet (T-I4-09) | - |
| AC-I4-12 | web | - | not written yet (T-I4-09) | - |
| AC-I4-13 | system | - | not written yet (T-I4-09) | - |
| AC-I4-14 | each service set, system | `sets/common/test_set_end.py::test_AC_I4_14_observed_payloads_validate` | every set validates what it observes and produces (library validator); a ledger check closes every service set | `make contracts`: gate step |
| AC-I4-15 | gate | - | gate step `make lint` (stack stopped) | - |
| AC-I4-16 | owner | - | owner, manual | - |
| NC-I4-01 | market-data | - | not written yet (T-I4-09) | - |
| NC-I4-02 | market-data | - | not written yet (T-I4-09) | - |
| NC-I4-03 | selftest | `selftest/test_runner.py::test_NC_I4_03_unknown_set_starts_nothing` | `make acceptance-set SET=unknown`: the runner exits before Docker is touched; tested with a Docker stand-in | - |
| NC-I4-04 | each service set | `sets/common/test_set_end.py::test_NC_I4_04_stub_refuses_violation_and_fails_the_check` | every stub of a set refuses a violating request and records it, and a probe check that sends one fails with it; a set without a stub container proves it on a stub process in the acceptance container | the guard: autouse fixture `stub_contract_guard` of `sets/conftest.py` |
