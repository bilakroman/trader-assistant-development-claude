# CR-LEAD-I4-1 Agents: context economy and visibility of their work

Raised by: lead, iteration 4, 2026-11-28, on the owner's request (conversation with the lead). Concerns every
agent: the lead, workers and verifying agents.

## What was found
An analysis of the two last lead sessions (iteration 3: 2026-11-20 .. 27, iteration 4: 2026-11-27 .. 28) from the
Claude Code transcripts, cost estimated at API prices to compare the parts:

| Session | Lead | Subagents (18 each) |
| --- | --- | --- |
| Iteration 3 | ~$24 | ~$130 |
| Iteration 4 | ~$14 | ~$109 |

- 85-90 % of the usage is spent by workers, not by the lead. 69 % of all of it is cache reads: the whole context is
  read again at every model call.
- Polling. The most expensive worker (T-I3-07, ~$58) made 176 `sleep N; tail log` calls out of 374; these calls
  alone cost ~$28. Other workers polled 28-35 times. D-053 item 2 ("no polling by a model") is followed by the lead
  only; the workers' briefs did not repeat it.
- Context growth. Workers reached 400-590 thousand tokens of context and were never compacted; the D-053 target of
  150-200 thousand applies to the lead only.
- Whole files in the context. Each large worker collected 420-480 thousand characters of tool output: `cat` of whole
  design and acceptance documents, the Makefile, contracts, logs, and `Read` of saved large outputs; all of it is read
  again on every later call.
- The owner cannot see what a worker does, which step it is at, or that it is stuck (a script that failed or printed
  an unexpected result while the agent waits), without asking the lead, which costs tokens.
- Waiting for CI right after a push is unreliable with `gh pr checks <n> --watch` alone (D-065): the run of the new
  commit may not exist yet, GitHub may still report the previous head of the pull request, or the new run may not be
  listed as a check yet; the command then stops at once or reports the old run. Agents built ad hoc shell loops
  around it, with mistakes (a wrong commit prefix that would have waited 20 minutes for nothing).

## Options
1. Rules for all agents in `AGENTS.md` (background runs with `timeout`, no polling, output to files, explicit check of
   the result, fixed log paths in the plan, hand-back at about 200 thousand tokens, briefs repeat the rules) plus a
   read-only tool for the owner, `tools/agent-status` (`make agent-status`), that reads the transcripts, the task
   output files, `/proc` and the plans, and flags stuck work without any model tokens.
2. A wrapper script for every long command (log file, heartbeat, expected-output check). Rejected: Claude Code
   already writes every command's output to a file and sends an end notice with the exit code; `timeout` and
   `Monitor` cover hangs; the wrapper adds a component every agent must remember to use.
3. Agents keep a progress log written by the model. Rejected: text the model writes to a file costs the same output
   tokens as text in the chat, and stays in its context.

## Recommendation
Option 1, with one tested command for the CI wait. Built on branch `tools/agent-status` of the development repository
(pull request 51, tests, lint and CI green):
- `tools/agent-status`, `make agent-status` and `make agent-status-watch` (refresh every `AGENT_STATUS_INTERVAL`
  seconds, 30 by default);
- `tools/ci-wait/ci-wait.sh`, `make ci-wait PR=<n>`: takes the pushed commit (the local HEAD on the pull request's
  branch, full SHA), waits until its CI run exists, then watches that run by its id (`gh run watch <id>`), checking
  every `CI_WAIT_INTERVAL` seconds (5 by default); prints only the stage lines (`run <id> found after <n> s, waiting
  for it to finish`) and the result, with the failed jobs and steps on failure; no retry (D-069). The polling ban of
  D-053 and D-065 is on polling by the model; the shell loop inside this one background command has an exit
  condition and a timeout, and the model makes no calls while it runs.

The proposed `AGENTS.md` text is in the pull request of the documentation repository that registers this request
(new section "Context economy and visibility", owner decision D-071).

## Affects
`AGENTS.md` of the current package (`packages/i4/AGENTS.md`) and of every later package; the decision log (D-071);
the change request register. No contract, design or acceptance change. In the development repository:
`tools/agent-status/`, `tools/ci-wait/`, `make agent-status`, `make agent-status-watch`, `make ci-wait`,
`tools/dev/lint.sh` and `test.sh` (the agent-status lint and tests), `tools/README.md`.
