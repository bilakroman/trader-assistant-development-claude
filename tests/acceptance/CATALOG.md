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
| AC-I1-04 | market-data, strategy-execution | - | not moved yet | superseded by AC-I2-06 (acceptance.md, AC-I2-17); the candle stream part goes to market-data |
| AC-I1-05 | strategy-execution, web | - | not moved yet | superseded by AC-I2-08 (acceptance.md, AC-I2-17) |
| AC-I1-06 | market-data | - | not moved yet (iteration 3 suite: `checks/test_api.py::test_AC_I1_06`) | kept by AC-I2-17 |
| AC-I1-07 | each service set, system | - | not moved yet (iteration 3 suite: `checks/test_stack.py::test_AC_I1_07`) | every payload validates; in the sets the same rule is AC-I4-14 |
| AC-I1-11 | market-data | - | not moved yet (iteration 3 suite: `checks/test_api.py::test_AC_I1_11`) | kept by AC-I2-17 |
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
| AC-I2-17 | web, market-data, system | - | not moved yet | derived: the iteration 1 checks AC-I1-02, 03, 06, 07, 11 in their sets |
| AC-I2-18 | owner | - | owner, manual | closed in iteration 3 by AC-I3-17 (c) |
| AC-I2-19 | system | - | not moved yet (iteration 3 suite: `checks/test_i2_infra.py::test_AC_I2_19`) | - |
| AC-I2-20 | web | - | not moved yet (iteration 3 suite: `checks/test_i2_chart.py::test_AC_I2_20`) | - |
| AC-I2-21 | web | - | not moved yet (iteration 3 suite: `checks/test_i2_chart.py::test_AC_I2_21`) | - |
| NC-I1-01 | market-data | - | not moved yet | iteration 1 negative check; no test of its own in the iteration 3 suite |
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
| AC-I3-02 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_import.py::test_AC_I3_02`) | - |
| AC-I3-03 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_import.py::test_AC_I3_03`) | - |
| AC-I3-04 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_replay.py::test_AC_I3_04`) | - |
| AC-I3-05 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_replay.py::test_AC_I3_05`) | - |
| AC-I3-06 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_replay.py::test_AC_I3_06`) | - |
| AC-I3-07 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_replay.py::test_AC_I3_07`) | - |
| AC-I3-08 | web, system | - | not moved yet (iteration 3 suite: `checks/test_i3_page.py::test_AC_I3_08`) | - |
| AC-I3-09 | market-data, strategy-execution, web, system | - | not moved yet (iteration 3 suite: `checks/test_i3_runs.py::test_AC_I3_09`) | - |
| AC-I3-10 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_runs.py::test_AC_I3_10`) | - |
| AC-I3-11 | strategy-outcomes, strategy-execution, web, system | `sets/strategy-outcomes/test_events.py::test_AC_I3_11_stored_events_equal_the_oracle` | split: storage part moved (the oracle's events of each of the five demo strategies, published by the check, are stored and returned by REST exactly: same comparison as before, `EventMatcher.stored_tuple` against `ExpectedEvent.as_tuple`, sequence 1..n, strategy, instrument, timeframe M5, every event type stored); the events against the oracle (strategy-execution), markers on the page (web) and the replay run (system) not moved yet (iteration 3 suite: `checks/test_i3_runs.py::test_AC_I3_11`, `test_AC_I3_11_event_types`) | old test: `checks/test_i3_runs.py::test_AC_I3_11` |
| AC-I3-12 | strategy-execution | - | not moved yet (iteration 3 suite: `checks/test_i3_runs.py::test_AC_I3_12`) | - |
| AC-I3-13 | web | - | not moved yet (iteration 3 suite: `checks/test_i3_page.py::test_AC_I3_13`) | - |
| AC-I3-14 | market-data, system | - | not moved yet (iteration 3 suite: `checks/test_i3_page.py::test_AC_I3_14`) | - |
| AC-I3-15 | system | - | not moved yet (iteration 3 suite: `run-regression.sh`) | one end-to-end scenario in generator mode in the system set; the iteration 1 and 2 checks run in their sets |
| AC-I3-16 | system | - | not moved yet (iteration 3 suite: `checks/test_i3_infra.py::test_AC_I3_16`) | `make contracts` and the ledger; in the service sets the same rule is AC-I4-14 |
| AC-I3-17 | owner | - | owner, manual | - |
| AC-I3-18 | system | - | not moved yet (iteration 3 suite: `checks/test_i3_infra.py::test_AC_I3_18`) | `make audit` part: gate step `make audit` |
| AC-I3-19 | gate | - | gate step: real data smoke by the lead | - |
| AC-I3-20 | gate | - | gate step `make lint` (stack stopped) | the iteration 3 suite read its result: `checks/test_i3_infra.py::test_AC_I3_20` |
| NC-I3-01 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_import.py::test_NC_I3_01`) | - |
| NC-I3-02 | market-data, web | - | not moved yet (iteration 3 suite: `checks/test_i3_page.py::test_NC_I3_02`) | - |
| NC-I3-03 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_import.py::test_NC_I3_03`) | - |
| NC-I3-04 | strategy-management | - | not moved yet (iteration 3 suite: `checks/test_i3_import.py::test_NC_I3_04`) | - |
| NC-I3-05 | market-data | - | not moved yet (iteration 3 suite: `checks/test_i3_import.py::test_NC_I3_05_generator`, `test_NC_I3_05_replay`) | - |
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
