# wait-for

One tool for every wait of an agent or the lead (task T-I5-05). It waits for the **owner of the event** (a process,
a file, a CI run, a container, a probe command), prints one start line, nothing while it waits, and ends exactly once
with one result line and a short diagnosis. It recognises a wait that makes no progress without guessing how long the
work takes. The rules for agents that use it are in [`AGENT-RULES.md`](AGENT-RULES.md).

Python standard library only; runs on the host through the wrapper `tools/wait/wait-for`
(`python3 -m waitfor`). It never runs a shell string, never uses `eval`, and never searches processes by their
command-line text.

## Commands

```
tools/wait/wait-for [--result-file FILE] <subcommand> ...
make wait-for WAIT="<subcommand> <arguments>" [RESULT_FILE=<path>]
make wait-sweep DIR=<directory> [KILL=1]
```

| Subcommand | Ends when | Result |
| --- | --- | --- |
| `pid <N> [--log FILE]` | the process ends (a zombie has ended too) | `done` (exit 0). The exit code of a process that is not the tool's child cannot be known |
| `file <path> [--log FILE]` | the file exists | `done` |
| `ci-run <run-id> [--attempt N]` \| `ci-run --commit <sha>` \| `ci-run --pr <number>` | the run exists and has status `completed` | `done` only for conclusion `success`; any other conclusion `failed` (10) with the unsuccessful jobs |
| `container <name>` | the container is `exited` or `dead` | `done` for exit code 0, `failed` (10) otherwise; the container's exit code is in the result line |
| `probe [--progress-from-output] [--log FILE] -- <argv...>` | the command exits 0 | exit 0 true (`done`), exit 10 "not yet", **any other exit code ends the wait with `error`** |
| `sweep <directory> [--kill]` | at once | `done` (0) when no process is left, `leftovers` (6) with the list; `--kill` ends them and exits 0 |

Checks before waiting: the first look is made before the loop. A `pid` that does not exist, a `probe` whose first exit
code is not 0 or 10, a `ci-run` that `gh` cannot read (also a run id, commit or pull request that does not exist)
and a `container` that `docker inspect` does not know end the wait at once with `error`.

`ci-run` takes the run in one of three ways:

| Form | The run waited for | Use it |
| --- | --- | --- |
| `ci-run <run-id>` | that run; with `--attempt N` that attempt | a run whose id is known (a re-run, a dispatched run) |
| `ci-run --commit <sha>` | the newest run of the CI workflow (`ci.yaml`) for the commit, of any event; `<sha>` is 7 to 40 hex digits | after a merge or a push to a base branch (`--commit <merge sha>`), and right after any push |
| `ci-run --pr <number>` | the newest `pull_request` run of the head commit of the pull request | the checks of a pull request |

After a merge use `--commit <merge sha>`: `--pr` still means the head commit of the pull request, not the merge.
Right after a push GitHub may still report the previous head of a pull request: use
`--commit $(git rev-parse HEAD)` then. A pull request from a base branch also has a push run of its head commit,
which runs no check: `--pr` never takes it.

A run that does not exist yet (the first seconds after a push or a merge) is waited for. No run at all (a commit
that is not built, for example `[skip ci]`) ends the wait as `stuck` after `WAIT_STUCK_MIN_S`, at the latest after
`WAIT_MAX_S`. A failed run is reported with its link in the result line and one line per unsuccessful job with the
names of its failed steps.

It reads `gh api repos/<repo>/actions/runs/<id>` (with `--attempt N`: `.../attempts/<N>`) and its `/jobs`.
The repository comes from `GH_REPO`, else from the `origin` remote. The fields `status`, `conclusion`, `run_attempt`,
`html_url`, `jobs[].name|status|conclusion|steps` and `steps[].name|status|conclusion` must be present; a missing
field or an answer that is not JSON is an `error`, never "not yet" (finding 8 of `reports/i5-findings.md`: a wait on
a field that does not exist waited 57 minutes for a finished run).

`sweep` finds processes by their working directory (`/proc/<pid>/cwd` under `<directory>`), never by command-line
text, and never lists the tool itself or its ancestors (the shell, `make`, the agent that started it). It also leaves
out the pipeline that reads its output (`make wait-sweep DIR=. | tail -3`): the processes that hold the read end of
the pipe of its standard output or error (`/proc/<pid>/fd`), those that read the output of these, and so on, each
with its ancestors and descendants. `--kill` sends
SIGTERM by pid, SIGKILL after 5 s to those left, and ends with `error` if one survives.

## The result line and the exit codes

```
wait-for: waiting for pid 4242 (poll 10 s, stuck after max(300 s, 5 x longest gap), safety 7200 s)
wait-for: RESULT=stuck code=5 waited=300s pid 4242: no progress
wait-for:   progress: 0 changes, last change at 2026-12-05T12:00:00+00:00 (300 s ago), longest gap 0 s, stuck limit 300 s (...)
wait-for:   process tree:
wait-for:   pid 4242 S cpu 0.0s age 310s: sleep 1000
```

`wait-for: RESULT=<word> code=<n> [waited=<s>s] <subject>: <detail>`, followed by diagnosis lines that start with
`wait-for:   `. The result line is the authoritative result; `--result-file FILE` (`RESULT_FILE=` of the target)
writes the same lines to a file.

| RESULT | Exit | Meaning |
| --- | --- | --- |
| `done` | 0 | the event happened (for `ci-run`: success; for `container`: exit code 0) |
| `failed` | 10 | the event happened but failed: CI not successful, container exit code not 0 |
| `error` | 1 | bad arguments or variables, a probe error, an unreadable source, an object that does not exist, SIGTERM/SIGINT |
| `stuck` | 5 | no progress (below) |
| `timeout` | 3 | the safety time `WAIT_MAX_S` passed while there still was progress |
| `leftovers` | 6 | `sweep` only: processes are left under the directory |

`make` turns any non-zero exit into its own exit 2 and prints `make: *** [...] Error N`, where `N` is the tool's code.

## Progress and "stuck"

The tool keeps a **progress signature** of the wait and the times its value changes:

| Subcommand | Progress signature |
| --- | --- |
| `pid` | CPU time (user + system, also of waited-for children) and I/O (`rchar` + `wchar` of `/proc/<pid>/io`, where readable) of every process of the tree under the pid; a process that appears or ends in the tree is a change. Plus the size of `--log` |
| `file` | only the size of `--log` (without `--log` the signature never changes) |
| `ci-run` | the run's status and attempt, and name, status and conclusion of every job and every step |
| `container` | CPU microseconds and read/written bytes of the container's cgroup v2 group; when unreadable, the process tree of the container's main pid as for `pid`; plus its status |
| `probe` | the probe's standard output with `--progress-from-output`; nothing otherwise. Plus the size of `--log` |

The wait is **stuck** when the signature has not changed for
`max(WAIT_STUCK_MIN_S, WAIT_STUCK_FACTOR x the longest gap between changes seen in this wait)`. A wait whose work
moves in bursts therefore gets more patience; a wait whose signature keeps changing is never stuck, however long it
runs. The diagnosis names what is waited for, the time of the last change, the process tree with CPU time (`pid`,
`container`), the jobs and their current steps (`ci-run`), the last output (`probe`) and the last lines of `--log`.

The safety time `WAIT_MAX_S` is only the last resort; it is reported as `timeout`, not as success.

## Variables

| Variable | Default | Why |
| --- | --- | --- |
| `WAIT_POLL_S` | 10 | one look every 10 s costs nothing measurable (a `/proc` read, two `gh api` calls: 720 per hour, under the 5000 of the API) and ends the wait at most 10 s late |
| `WAIT_STUCK_MIN_S` | 300 (`ci-run`: 900) | a build step or a test may stay silent for minutes; a CI run can sit in the queue for a quarter of an hour. When set, it applies to every subcommand |
| `WAIT_STUCK_FACTOR` | 5 | a silence five times longer than any silence already seen in this wait is no longer the rhythm of the work |
| `WAIT_MAX_S` | 7200 | the longest wait of the project (a CI run with cold caches) stays below two hours |
| `GH_REPO` | `origin` remote | the repository of `ci-run` |

Every value must be a positive number; anything else is an `error`. Tests and manual checks scale them down.

## Limits

- `pid` cannot report the exit code of a process that is not its child: the result is `done` when it ends.
- `/proc/<pid>/io` of a process of another user (for example a root process in a container) is not readable: only
  its CPU time counts. A process that waits on the network without CPU or I/O of its own (`gh run watch`, a download
  stuck in a socket read) looks idle; give `--log` for such a process, or wait for the event itself (`ci-run`).
- `file` without `--log` has no progress source: it ends as `stuck` after `WAIT_STUCK_MIN_S`.
- `ci-run` follows the latest attempt when `--attempt` is not given; a re-run started after the run completed is not
  waited for. Jobs beyond the first 100 of a run are not read. With `--commit` and `--pr` the run is chosen when it
  first appears; a run created later for the same commit is not followed.
- `container` reads cgroup v2 only; on cgroup v1 it falls back to the process tree.
- A probe runs at most 120 s; a probe that hangs longer is an `error`.
- `sweep` finds only processes whose working directory it can read (the user's own processes).

## Tests

`make lint-tools` and `make test-tools` (in the `dev-tools` image). The tests inject the clock, the process table, the
command runner (a fake GitHub), the files and the cgroup reader. Only the tests of the host adapters and of `sweep`
in a real pipeline start processes.
