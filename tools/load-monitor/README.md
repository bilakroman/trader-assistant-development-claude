# load-monitor

Records the host load of the development machine and tells the lead once when the rule of D-082 breaks
(`docs/design-i5.md`, TD-4). Python 3.12, standard library only, no host installation, no system service.

## Commands

| Command | Does |
| --- | --- |
| `make load-collector-start` | Starts the collector detached (`setsid`, user session). A second start prints that one runs and exits 0. Prints the cleanup request when files older than one month exist |
| `make load-collector-stop` | Sends SIGTERM and waits for the end |
| `make load-collector-status` | Running or not, newest file, row count, last row, the cleanup request |
| `make load-wait-critical` | The monitor; run it in the background as it is (own `timeout 22200`, no outer timeout, no pipe) |

The wrapper is `tools/load-monitor/load-monitor` (`start`, `stop`, `status`, `wait-critical`; `run` is the collector itself).

## Files

Directory `LOAD_MONITOR_DIR` (default `~/.claude/dev-monitoring/`, created if missing), outside the repository.
File `load-<UTC date>-<LOAD_TAG>.csv`, tag default `dev` (it names no iteration; the lead's plan sets the iteration's tag, for example `LOAD_TAG=i7` in iteration 7, giving `load-<date>-i7.csv`). Columns: `time` (UTC ISO 8601), `load1`, `mem_available_kib`,
`mem_total_kib`, `swap_used_kib`. Also `collector.pid`, `collector.log`, `cleanup-request.txt`.

A new file is created at a start, when the tag changes and at a start on a new day; a collector that is already
running keeps its file past midnight until it is stopped. A start with the same tag and day appends to that file.
It never appends to a file of another tag or day. At a start, files older than one month are listed in
`cleanup-request.txt` (name and age) and printed; **nothing is deleted**, the owner decides.

## Monitor exit codes

| Code | Meaning |
| --- | --- |
| 0 | Critical: load above `LOAD_WARN` for more than `LOAD_WARN_S`, or above `LOAD_HIGH` for more than `LOAD_HIGH_S`, or `mem_available_kib` at most `LOAD_MEM_FULL_PERCENT` % of `mem_total_kib` for more than `LOAD_MEM_S`, each in a row up to the newest row. The message names the rule, duration, maximum and the heaviest agent processes and containers |
| 1 | Error: directory or file missing or unreadable, bad setting (the message names the directory) |
| 3 | `LOAD_WAIT_MAX_S` without a critical signal: start it again |
| 4 | Newest row older than four sampling intervals: the collector stopped; the message gives `make load-collector-start` |

`make load-wait-critical` exits 2 for any failing recipe (GNU make); the real code is in the line `Error N` and in
the message, same as the usage targets. The monitor never lists itself or its ancestors (shell, make, timeout)
as agent load.

A single peak is not critical. The monitor prints one start line, then nothing until the result.

## Variables

| Variable | Default |
| --- | --- |
| `LOAD_MONITOR_DIR` | `~/.claude/dev-monitoring` |
| `LOAD_TAG` | `dev` (the lead's plan sets the iteration's tag, `LOAD_TAG=i7` in iteration 7) |
| `LOAD_SAMPLE_S` | 15 (the collector accepts 10 to 15; the monitor uses it for the staleness limit of 4 intervals) |
| `LOAD_POLL_S` | 15 |
| `LOAD_WARN`, `LOAD_WARN_S` | 5, 600 |
| `LOAD_HIGH`, `LOAD_HIGH_S` | 7, 300 |
| `LOAD_MEM_FULL_PERCENT`, `LOAD_MEM_S` | 2, 300 |
| `LOAD_WAIT_MAX_S` | 21600 |
| `LOAD_AGENT_ROOTS` | colon-separated; default the repository and `<repository>-worktrees` if it exists |
| `COMPOSE_PROJECT_NAME` | the working Compose project, default `trader-assistant` |

## How agents are told apart, and the limits

Processes: `ps -eo pid=,pcpu=,args= --sort=-pcpu`; a process is the agents' when `/proc/<pid>/cwd` is under one of
`LOAD_AGENT_ROOTS`. The five heaviest are listed. Limits: `ps` CPU is the average over the process lifetime, not the last
minute, so a long-running idle-ish process can rank above a fresh burst; processes of other users have unreadable
directories; a process whose directory is outside the roots (for example a shell in `/tmp`) is not counted.

Containers: `docker ps` (name, Compose project, working-directory labels) joined with `docker stats --no-stream`; the
agents' when the project starts with `ta-` or equals the working project, or the working directory is under the roots.
Limits: needs docker access; a container without Compose labels is not attributed.

When `ps` or `docker` cannot be read, or no process directory is readable, the message says the choice of whom to pause is
by the complexity and duration of the agents' tasks and lists no system process.
