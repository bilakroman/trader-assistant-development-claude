# CR-LEAD-I4-2 The five-hour usage limit without a model, and waits without a pipe

Raised by: lead, iteration 4, 2026-11-28, on the owner's request (conversation with the lead). Concerns the lead
and every agent that waits for a long command.

## What was found
- D-042 asks the lead to pause at 90 % of the account's five-hour limit, and D-053 item 3 asks for the check to be
  done by a script, not by the lead. No such script existed: the percentage could not be read without a model.
  The usage endpoint (`api/oauth/usage`) with the account token is blocked by the Claude Code policy as
  unauthorized access; `/usage` is typed by a person only.
- Claude Code passes `rate_limits` (used percentage and reset time of the five-hour and the seven-day window) to
  the status line command, and re-runs the status line every N seconds with `refreshInterval`. The values come
  from the process' shared state, so subagents' usage shows while the main session waits: verified live, the file
  moved from 25 % to 26 % on the timer while only a subagent was working.
- Within one window the used share does not fall, and nothing updates it while all work is paused; a resume
  condition "below N %" would therefore wait for ever. The reset time is known in advance.
- `make ci-wait` had no limit on the watch of the run. The lead ran it as `timeout 3600 make ci-wait PR=53 2>&1 |
  tail -5`: the outer `timeout` made up for the missing limit, and the pipe replaced the exit code with that of
  `tail`, so a failed CI would have ended with 0.

## Options
1. A tool that records the limits from the status line in a shared file, and commands of the lead that only read
   it: wait for 90 %, check before heavy work (85 %), wait for the reset time plus five minutes. The seven-day
   window is shown only. `make ci-wait` carries its own timeout; wait targets run as they are, and a command
   whose exit code is checked is not piped.
2. The usage endpoint with the account token. Rejected: blocked by the Claude Code policy; undocumented.
3. A watcher on the cheapest model that runs `/usage` (D-053 item 3 as written). Rejected: costs tokens and needs
   an interactive session.

## Recommendation
Option 1, built in the development repository (pull request 53, tests, lint and CI green):
- `tools/usage-limit`: `make usage-statusline-install` (once per machine; status line refreshed every 60 s),
  `make usage-check` (exit 0 normal, 3 hold heavy work at 85 %, 4 pause at 90 %, 1 no fresh data),
  `make usage-wait-stop` (background, exit 0 at 90 %, 3 after six hours), `make usage-wait-resume` (background,
  exit 0 five minutes after the reset). Several sessions write the file under a lock; within one window the larger
  share wins, so an idle session never lowers it.
- `make ci-wait`: `CI_WAIT_TIMEOUT` (3600 s, exit 124); the longest of the last 80 CI runs took 26 minutes.

## Affects
`AGENTS.md` of the current package (`packages/i4/AGENTS.md`: "Usage limits", "Context economy and visibility"
items 1 and 3, "Economy of model resources" items 2 and 3) and of every later package; the decision log (D-072,
refines D-042, D-053 item 3 and D-071); the change request register. No contract, design or acceptance change.
In the development repository: `tools/usage-limit/`, the `usage-*` targets and `CI_WAIT_TIMEOUT` of the Makefile,
`tools/dev/lint.sh` and `test.sh`, `tools/README.md`.

## Resolution
Accepted by the owner: D-072, documentation repository pull request 2 (merge 271c91f); `AGENTS.md` of this
repository from package i4 by pull request 54.
