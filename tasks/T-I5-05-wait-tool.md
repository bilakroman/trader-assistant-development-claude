# T-I5-05 Waiting tool `wait-for` and the rules for agents

Complexity: standard (the progress detection is the delicate part)
Depends on: T-I5-01 .. T-I5-03 merged. Added in iteration 5 by the owner's decision of 2026-12-05 (after the waits of T-I5-01-3 and T-I5-01-V that could not end).

## Goal

Agents and the lead stop writing their own `until`/`sleep` loops. One tool waits for an event, ends exactly once with a result and a diagnosis, and recognises a wait that
makes no progress without a duration guess. The tool and the rules for agents are described in files next to each other, so that the documentation repository can build on them.

## Allowed paths

`tools/wait/**` (new: code, tests, `README.md`, `AGENT-RULES.md`); `Makefile` (the new targets and `.PHONY` only); `tools/dev/lint.sh`, `tools/dev/test.sh` (only to add `wait` to the
list); `tools/README.md` (one line); `plans/<brief ids>.md`, `reports/T-I5-05.md`. Not allowed: `services/**`, `deploy/**`, `tests/acceptance/**`, `.github/**`, `AGENTS.md`, `docs/**`.

## Contracts

None. Models: the structure and exit-code style of `tools/usage-limit/` and `tools/load-monitor/` (a wrapper, a package of small classes with ports, tests with injected time, `Makefile` targets that run as they are).

## Deliverables

1. `tools/wait/wait-for` (wrapper) and package `waitfor`; Python standard library only; object-oriented; no shell strings, no `eval`, no pattern search of processes by command line.
2. Subcommands, each waits for the **owner of the event**:
   - `pid <N>`: the process ends (also when it is a zombie). Progress signature: CPU time and I/O of its process tree, plus the growth of `--log FILE` when given.
   - `file <path>`: the file exists.
   - `ci-run <run-id> [--attempt N]`: through `gh api repos/<repo>/actions/runs/<id>` (repository from `GH_REPO` or the `origin` remote); done when the run (or the attempt) is completed; result `success` only for conclusion `success`. Progress signature: status and the states of the jobs and steps. Unknown fields or an unreadable answer are an error, not "not yet".
   - `container <name>`: the container exits (exit code of the container is the result). Progress: CPU and I/O of the container.
   - `probe [--progress-from-output] -- <argv...>`: runs the argument vector every `WAIT_POLL_S`; **exit 0 means true, exit 10 means "not yet", every other exit code is an error that ends the wait**
     (a failing or mistyped command can never look like "not yet"); standard output is the progress signature when `--progress-from-output` is given.
   - `sweep <directory> [--kill]`: lists processes whose working directory is under `<directory>` (the worktree of an agent that has reported), never the tool itself or its ancestors; exit 0 when none, exit 6 when some
     (listed with pid, age, command line), and with `--kill` terminates them by pid (TERM, then KILL after a grace period) and exits 0. For the lead, after every agent's final report.
3. **One outcome.** The tool prints one start line and nothing until the end, then one result line `wait-for: RESULT=<done|failed|error|stuck|timeout> code=<n> ...` and a short diagnosis. Exit codes: 0 done (for `ci-run`: success), 10 the event
   happened but failed (CI not successful, container exit code not 0), 1 error (bad arguments, probe error, unreadable source), 5 no progress, 3 the safety time passed, 6 (`sweep`, leftovers found). `make` turns any failure into exit 2 and prints
   `Error N`: the result line is the authoritative result (the target also writes it to `--result-file` when given).
4. **No progress** (not a duration of the work). The tool keeps the progress signature of the wait. It is "stuck" when the signature has not changed for `max(WAIT_STUCK_MIN_S, WAIT_STUCK_FACTOR x the longest gap between changes seen in this
   wait)`; defaults 300 s and 5 (`ci-run`: minimum 900 s, a run can sit in a queue). The diagnosis of a stuck wait names what is waited, the time of the last change, the process tree with CPU time, the last lines of `--log`. A wait
   whose signature changes never ends as stuck, however long it runs. The safety time `WAIT_MAX_S` (default 7200 s) is only the last resort and is reported as `timeout`.
5. **Checks before waiting.** `probe` is run once before the loop; an exit code outside {0, 10} ends the wait at once with `error`. `ci-run` and `container` check that the object exists.
6. Variables: `WAIT_POLL_S` (10), `WAIT_STUCK_MIN_S`, `WAIT_STUCK_FACTOR`, `WAIT_MAX_S`, so that tests run in seconds. `Makefile`: `wait-for` (`make wait-for WAIT="pid 123"` etc., run as it is, no outer `timeout`, no pipe) and `wait-sweep DIR=<directory> KILL=1`.
7. Unit tests with an injected clock, process table and command runner: every subcommand's done, failed, error, stuck and timeout; the probe with exit codes 0, 10, 1, 127; the wrong-field case of `gh` (simulated answer without the field) is an error; a long wait whose
   signature keeps changing is never stuck; the gap factor adapts; `sweep` never lists the tool or its ancestors and never matches by command-line text; the result line format. They run in `make test-tools` and `make lint-tools`.
8. `tools/wait/README.md`: the description (commands, codes, variables, the result line, what "progress" is for each subcommand, limits). `tools/wait/AGENT-RULES.md` next to it: the rules for agents (a short numbered list the briefs can reference):
   what to use instead of `until`/`sleep`/`pgrep -f`/`pkill -f`/`( cmd ) &`; how to read the result; one wait, one notice; the worker ends its own background commands and runs `sweep` before its report; the lead runs `sweep` for every reporting worker; the lead
   never pushes to `integration/**` while a push run is in progress (wait with `ci-run` first). Written so that the documentation repository can copy the rules into `AGENTS.md`.
9. Report `reports/T-I5-05.md`: the commands, the codes, the variables, the default values and their reason, what the progress signature is for each subcommand, what the tool cannot tell.

## Verification

- `make lint-tools`, `make test-tools` exit 0; the new tests are counted.
- Manual, light: `pid` on a sleeping process that ends; `pid` on a process that sleeps with no output and no CPU with scaled `WAIT_STUCK_MIN_S` (result `stuck`, diagnosis names the process); `probe` with a command that exits 1 (result `error` at once);
  `file`; `ci-run` on a finished run (47554045610 -> done) and on a run id that does not exist (`error`); `sweep` on a temporary directory with a started `sleep` whose working directory is inside it (lists it; `--kill` ends it).
- No acceptance set. Logs under `/tmp/ta-i5/T-I5-05/`.
