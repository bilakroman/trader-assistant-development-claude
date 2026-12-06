# T-I6-01 TD-7: time of runs by named blocks

Complexity: standard
Depends on: T-I6-00

## Goal

For every run of the acceptance runner and every CI run, the time is known by named blocks, with the results of
the checks, so that long operations are found, their share is seen, and runs are compared; the host load and the
memory of each block come from the collector's data. Source: TD-7 of `plan.md`, D-081, D-082 items 3 and 5.

## Requirements

`design.md`, "TD-7: time of runs by named blocks", items 1 to 9, with the facts of the code in the table after
them. In short: named blocks with begin and end (the build of images, the start, the wait for readiness, a change
of configuration, a restart or a failure by scenario, a group of checks, the stop and clean-up); a CSV journal
`time,run,set,block,event,result`; the existing `summary.txt` and the table of `make acceptance-all` unchanged;
the time of every check (`--durations`); the same form for the steps of a CI run; one analysis command with the
comparison of runs and a history that outlives the next run; the load and memory per block by joining with the
collector's CSV, a snapshot at the boundaries when the collector is absent.

## Constraints that matter

- A `begin` always has an `end`, also on failure, timeout, SIGINT and SIGTERM (NC-I6-01). The cleaning of the
  project at the exit of the runner (AC-I4-05) keeps working exactly as before.
- The absence of the collector never stops a run (NC-I6-02). The runner does not start the collector.
- No change of what a run checks and of what CI runs; the journal only observes.
- The history is kept outside git and outside the run directory; no tool deletes a history file.
- The runner and the acceptance code are protected paths (`AGENTS.md`, rule 2): the lead names the files in the
  brief. A check in `sets/**` is not changed in its assertions, only marked with blocks where the scenario makes
  a change of configuration, a restart or a failure.
- This task does not decide on parallel builds or on how dependencies are stored in the image build.

## Deliverables

1. The writer of the journal and the named blocks in the runner, in the bridge operations and in the checks that
   change the stack, with the unit tests (also for the format of the existing outputs, AC-I6-03).
2. The time of every check saved with the run.
3. The analysis command, the history and the join with the collector's CSV (and the snapshots).
4. The CI step command with a unit test on a recorded sample.
5. A short `README` of the journal: the names of the blocks, the columns, the commands, how the history is kept.
6. Rows in `CATALOG.md` for AC-I6-01 .. 06 and NC-I6-01 .. 02.
7. Report: the real names of the commands, the place of the history, and the one real run of the service set with
   the table of its blocks (the first data for the report of the iteration).

## Verification

- **V** `make lint-tools`, `make test-tools`, `make acceptance-selftest` and the style check of the acceptance code
  exit 0 (the new tests are counted in the summary lines).
- **V** AC-I6-01 .. 06, NC-I6-01 .. 02 as written in `acceptance.md` (one set run is shared by the checks that
  name it; NC-I6-01 needs two more short runs of the same set).
- No other acceptance set is run (D-083 item 6).
