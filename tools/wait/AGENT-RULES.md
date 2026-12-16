# Rules for waiting (agents and the lead)

Rules W-1 .. W-9 for every agent of the development repository. Briefs reference them by number. They are written so
that the documentation repository can copy them into `AGENTS.md` ("Context economy"). The tool is described in
[`README.md`](README.md).

1. **W-1. No home-made waits.** Do not write `until ...; do sleep N; done`, `while ...; sleep`, `sleep N; tail`,
   `pgrep -f`/`pkill -f` of a pattern, or `( cmd ) &` to wait. Use instead:
   - a process ends: `make wait-for WAIT="pid <N>"` (add `--log <file>` when it writes a log);
   - a file appears: `make wait-for WAIT="file <path>"`;
   - the CI of a pull request: `make wait-for WAIT="ci-run --pr <n>"`; right after a push
     `WAIT="ci-run --commit $(git rev-parse HEAD)"` (GitHub may still report the previous head);
   - the CI after a merge: `make wait-for WAIT="ci-run --commit <merge sha>"` (`--pr` is the head of the pull
     request, not the merge);
   - a CI run or attempt whose id is known: `make wait-for WAIT="ci-run <run-id>"`;
   - a container exits: `make wait-for WAIT="container <name>"`;
   - any other condition: `make wait-for WAIT="probe -- <command>"`, where the command exits 0 for true, 10 for
     "not yet" and anything else for an error.
   A process is ended by its pid (`kill <pid>`), never by a pattern that the killing command's own line contains.
2. **W-2. Check the query before a long wait.** A probe or a CI query is run once by hand before it goes into the
   background; the tool also runs it once before the loop and ends with `error` on any exit code outside 0 and 10,
   on a missing field or an unreadable answer. A failing or mistyped command never looks like "not yet".
3. **W-3. Run it as it is.** Start the wait with `run_in_background`, without an outer `timeout` (the tool has
   `WAIT_MAX_S`) and without a pipe (`| tail` replaces the exit code). Its output goes to a log under the task's log
   directory when the brief names one.
4. **W-4. Read the result line.** The authoritative result is the line
   `wait-for: RESULT=<done|failed|error|stuck|timeout> code=<n> ...`; `make` reports it as `Error <n>` with its own
   exit 2. `done` (0): go on. `failed` (10): the event happened and failed: read the diagnosis (failing jobs,
   container exit code) and fix the cause. `error` (1): the wait itself is wrong (arguments, query, missing object):
   fix the wait, do not repeat it unchanged. `stuck` (5): nothing moved for the stuck limit: read the process tree and
   the log lines of the diagnosis, then end or report the stuck work. `timeout` (3): the work moved but took longer
   than `WAIT_MAX_S`: report it; do not raise the limit to make a wait pass.
5. **W-5. One wait, one notice.** One background wait per event, ending once. Do not start a second wait for the same
   event, do not wait on progress lines, do not poll the wait's output file.
6. **W-6. A worker ends its own background commands.** Before its final report a worker (and a verifying agent)
   stops every background command it started, then runs `make wait-sweep DIR=<its worktree>`; with leftovers (exit 6)
   it ends them with `KILL=1` and names them in its report.
7. **W-7. The lead sweeps after every report.** After each final report of a worker or a verifying agent, the lead
   runs `make wait-sweep DIR=<that agent's worktree>` and, if processes are left, `KILL=1`, and records the leftovers
   in its state file.
8. **W-8. No push to `integration/**` while its push run is in progress.** A push cancels the running CI of the
   branch (its cache warm-up). Before the lead pushes to `integration/**` it waits for the running push run with
   `make wait-for WAIT="ci-run <run-id>"`.
9. **W-9. Scale only in tests.** `WAIT_POLL_S`, `WAIT_STUCK_MIN_S`, `WAIT_STUCK_FACTOR` and `WAIT_MAX_S` are lowered
   only for tests and manual checks of the tool; real waits use the defaults.
