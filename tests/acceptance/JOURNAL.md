# The journal of named blocks of a run

`docs/design-i6.md`, TD-7. Written by `journal.sh`, which `run-set.sh` and `run-sets.sh` source. The journal only
observes: it changes nothing that a run checks, and `summary.txt` and the table of `make acceptance-all` keep their form.

## Files

| File | Written by | What |
| --- | --- | --- |
| `.runs/<set>/journal.csv` | `run-set.sh` | the journal of one set run |
| `.runs/<set>/durations.txt` | `run-set.sh` | the time of every check: `<seconds> <phase> <test id>`, one line per phase (setup, call, teardown) as pytest prints them with `--durations=0 --durations-min=0`, from `pytest.log`, `pytest-host.log`, `pytest-final.log` |
| `.runs/<set>/logs/journal.log` | `journal.sh` | errors of the journal itself (a write that failed); they never stop the run |
| `.runs/journal-all.csv` | `run-sets.sh` | the journal of `make acceptance` / `make acceptance-all`: the acceptance image and one block per set |
| `${RUN_HISTORY_DIR:-~/.claude/run-history}/<set>/<run id>/` | `run-set.sh` | a copy of `journal.csv`, `durations.txt`, `summary.txt` at the end of the run |

The run id is `<UTC start YYYYMMDDTHHMMSSZ>-<set>` (`-all` for `run-sets.sh`). The history is outside git and outside
the run directory (which the next run removes); an existing run directory there is never overwritten, and no tool
deletes anything in it. The last line of a run names the run id and the history directory.

## Columns

`time,run,set,block,event,result`; `time` is UTC ISO 8601 with milliseconds (`2026-12-06T12:00:00.000Z`).

| event | block | result |
| --- | --- | --- |
| `begin` | a name of `journal-blocks.txt` | empty |
| `end` | the same name | `ok`, `failed` or `interrupted` |
| `check` | the test (as in `checks.txt`; its name carries the check id) | `pass`, `fail` or `skip` |
| `snapshot` | `host` | `load1=<x> mem_available_kib=<n>` from `/proc/loadavg` and `/proc/meminfo` |

Durations and shares are computed from the pairs at analysis time, not stored.

## Blocks

The names and their meaning are in `journal-blocks.txt`; a name that is not there is written anyway, with a warning.

- `run-set.sh`: one block per stage of `step`, mapped in `JOURNAL_STAGE_BLOCKS`: `leftover-removal`, `image-build`
  (twice in the system set), `acceptance-lint`, `compose-check` (the dev run only, `run-set.sh --dev`), `secrets`,
  `prepare`, `start` (`up -d`; the whole `set_start` of the system set, which waits inside), `wait-ready`,
  `checks:main`, `checks:host`, `finish`, `checks:final`. Each begins
  when the stage starts and ends when its command returns (`ok` for exit 0, else `failed`). Then `stop-cleanup`: from
  the collection of the logs to the check that nothing of the project remains (`failed` when something does).
- Scenario blocks: each bridge operation of `sets/<set>/ops.sh` is a block `<class>:<operation>`, begun before and
  ended after the operation by `bridge_loop` (it nests inside `checks:main`). The class of every operation
  (`config-change`, `restart`, `failure`, `operation`) is fixed in `journal-blocks.txt`.
- `run-sets.sh`: `image-build` and `acceptance-lint` of the acceptance image, then `set:<name>` around each set run.

Blocks nest. The check rows are written from `checks.txt` after the checks end, before `stop-cleanup`.

## Every begin has an end

`step` and `bridge_loop` write the end of their block when the command returns. When a run stops inside a block (a
failure, a timeout, SIGINT, SIGTERM), `on_exit` first calls `journal_close_open`, which ends every block of the run
that has no end yet, innermost first (also those begun by the bridge loop in the background), with `interrupted` after
a signal, `failed` after a failure, else `ok`; then `stop-cleanup` runs as for any run.

## Load

When no file `load-*.csv` of the collector (`LOAD_MONITOR_DIR`, default `~/.claude/dev-monitoring`) was written in the
last 60 s, each `begin` and `end` is followed by a `snapshot` row. The runner never starts the collector; without it
the run goes on as with it.
