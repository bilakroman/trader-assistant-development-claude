# usage-limit

The five-hour usage limit of the Claude account for the lead (D-042): a status line that records the limits, and
commands that check them or wait for them without spending model tokens.

## How it works

Claude Code passes the session data, including `rate_limits`, to the status line command as JSON on stdin. The
status line of this tool stores the five-hour and the seven-day window (used percentage, reset time) in a shared
file, by default `~/.claude/usage-limits.json` (`USAGE_LIMIT_FILE` overrides it), and prints one line:

```
Sonnet 5.5 · 5h 42% ↻17:30 · 7d 17%
```

It runs after every answer and, through `refreshInterval`, every 60 seconds, so the file also follows subagents
while the main session waits. Several sessions write the same file: under a lock, the larger share of the same
window wins and a later window replaces an earlier one, so an idle session never lowers the value. A window whose
reset time has passed counts as 0 %.

## Commands

| Command | What it does | Exit code |
| --- | --- | --- |
| `make usage-statusline-install` | Copies the tool to `~/.claude/usage-limit/` and sets `statusLine` in `~/.claude/settings.json` (refused if another status line is set). Once per machine, again after a change of the tool | 0, 1 error |
| `make usage-check` | Prints the five-hour level | 0 normal, 3 hold heavy work (>= 85 %), 4 pause (>= 90 %), 1 no fresh data |
| `make usage-wait-stop` | Background: checks every 30 s, ends at >= 90 % (`PAUSE`); stale data does not end it (a warning line, then it waits on) | 0 pause, 3 six hours without it (start again), 1 no usage file or another error |
| `make usage-wait-resume` | Background, after a pause: waits until the stored reset time plus 5 minutes (`RESUME`) | 0 resume, 1 error |

The waits carry their own timeout. Run every target as it is: no outer `timeout`, and no pipe such as `| tail`
or `| grep`, which would replace the exit code with the pipe's and hide a failure.

"No fresh data" means the file is older than 180 seconds: no status line has run lately. Claude Code runs the status
line, also its `refreshInterval` timer, only while the line is on screen; a permission prompt, `/help` or the list of
slash-command suggestions hides it, and the timer stops until they close. `usage-check` reports stale data with exit 1;
`usage-wait-stop` prints a warning, keeps waiting and prints "usage data is fresh again" when the file is written again,
so a hidden status line does not wake the lead (CR-LEAD-I4-4). Stale data also means the stored share may be behind:
a session's `rate_limits` change only with that session's own API responses.

## The lead's cycle

The binding text is `AGENTS.md`, section "Usage limits" (D-072, D-074); in short:

1. When work starts or resumes: start `make usage-wait-stop` in the background. Exit 3: start it again. Exit 1
   (no usage file or another error): fix it before going on. Stale data does not end the wait (CR-LEAD-I4-4).
2. Before a worker, a verifying agent or another heavy job: `make usage-check`. Exit 3 or 4: do not start it.
   Exit 1 with the stale-data message: nothing to fix; heavy jobs one at a time only, not in parallel, until a later
   `make usage-check` ends with 0. Exit 1 with any other error: fix it as in step 1. The lead does not check the
   age of the usage file itself: the commands decide whether the data is stale.
3. `usage-wait-stop` ends with 0 (`PAUSE`): stop the workers and the stack, commit and push the plans and the
   state file, notify the owner, start `make usage-wait-resume` in the background.
4. `usage-wait-resume` ends with 0 (`RESUME`): resume the work, notify the owner, go to step 1.

The seven-day window is shown in the status line only; no command acts on it.
