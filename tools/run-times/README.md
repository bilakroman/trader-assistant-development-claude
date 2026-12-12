# run-times

Shows the time of a run of the acceptance runner by its named blocks (TD-7): blocks with duration and share, the slowest
checks, the time no block covers, a comparison of runs and the host load per block. Python 3.12, standard library only.
It only reads: no command writes or deletes a file of the history or of the collector.

## Commands

    make run-times RUN=<id|path|latest|<set>:latest>            # report of one run
    make run-times RUN=<id> COMPARE="<id> [<id> ...]"           # comparison of RUN with the runs of COMPARE
    make run-times RUN=<id> LOAD=1                              # blocks with load and memory columns
    make run-times RUN=list                                     # runs of the history

The same through the wrapper: `tools/run-times/run-times <run> [--compare <run> ...] [--load]` and `tools/run-times/run-times list`.
`<path>` is a run directory or its `journal.csv`. No verdict is printed and no threshold is applied.

## Where the history is

`${RUN_HISTORY_DIR:-~/.claude/run-history}/<set>/<run-id>/{journal.csv,durations.txt,summary.txt}`, run id
`<YYYYMMDDTHHMMSSZ>-<set>`. It is outside git; the runner copies a run there; nothing deletes it. The collector files are read from
`${LOAD_MONITOR_DIR:-~/.claude/dev-monitoring}` (`load-<date>-<tag>.csv`, any tag, every UTC day the run touched).

## Columns

- `block`, `n` (how many times the block ran), `seconds` (own time), `share %` (own time of the run's length).
- Rule of no double count: the innermost open block owns each slice of time. A parent shows only its own remainder, so the
  seconds of all blocks plus `unaccounted` equal the length of the run (first row to last row).
- `unaccounted`: time inside the run that no block covers (gaps between blocks, or work the runner did not name).
- Slowest checks: the ten longest lines of `durations.txt`, with the result of the check row of the journal when its id matches.
- Comparison: the own seconds per run by block name, `-` for a block that is missing in a run, and the difference of every
  later run to the first.
- `--load`: `load1 mean/peak` and `mem_used mean/peak MiB` (`mem_total_kib - mem_available_kib`) of the collector rows inside
  the block (all its spans). A block with no row inside is shown with the nearest rows (to its begin and to its end) and marked
  `(nearest)`. When the collector has no row inside the run (between its first and last journal row), the snapshot rows of the journal are used and the first column is
  headed `snapshot` (memory is then the lowest `mem_available`); with neither, every cell is `n/a`.

## Journal checks

A `begin` without `end`, an `end` without `begin`, a block ended out of order and times that go back are printed as
`WARNING` lines at the top of the report; the unclosed block is closed at the last row for the numbers.

## CI steps

    make ci-times RUN=<run id>                    # CSV of the steps of a GitHub Actions run on stdout
    make ci-times RUN=<run id> OUT=<dir>          # also writes <dir>/ci-<run id>.csv (never overwrites; an existing file is an error)
    make ci-times RUN=<id> FROM_FILE=<json>       # a recorded answer instead of the query

The run data are read after the run with two read-only calls of `gh api` (`actions/runs/<id>` and
`actions/runs/<id>/jobs?filter=latest`); the CSV has the journal columns, so `make run-times RUN=<csv file>` shows the steps and
their shares unchanged. The history of CI runs is `${RUN_HISTORY_DIR:-~/.claude/run-history}/ci/` (pass it as `OUT`).

- `run` is `ci-<run id>-<attempt>` (the attempt of a re-run is in it), `set` is `ci`, `block` is `<job>/<step name>`.
- Result from the conclusion: `success` -> `ok`, `failure` and `timed_out` -> `failed`, `skipped`, `cancelled`.
- A step with no times (skipped) is written as a `begin` and an `end` of zero length at the end time of the previous step
  (the begin of the job for the first one), result `skipped`.
- `<job>/unaccounted` is the job time minus the sum of its steps (gaps between steps, never negative), written as one block
  after the last step; so the seconds of all blocks equal the job time. Jobs that run in parallel overlap in the CSV and
  give `WARNING` lines of the report; the CI of this repository has one job.
- A run or step that is not complete (no conclusion) is an error.

## Result and background use

A table on stdout; `make ci-times ... OUT=<dir>` also writes one CSV file. Exit 0; an error (unknown run, existing
CSV file, failed query) prints `run-times: <reason>` and ends with 1 (`make` exits 2). `make ci-times` without `RUN`
stops with a `make` error. Both are short: no background needed.
