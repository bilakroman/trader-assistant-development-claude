# agent-status

A read-only view of the Claude Code agents working in this repository (the lead session and the
subagents it starts). The owner sees what each agent is doing, at which step its plan is, and when
something is stuck that the agent itself does not see. It costs no model tokens: it reads files
that Claude Code and the agents already write, and changes nothing.

## Run it

```sh
make agent-status                       # full report
make agent-status ARGS=--line           # one line, e.g. for a terminal title or status line
make agent-status-watch                 # the same report, refreshed every 30 s until Ctrl+C
make agent-status-watch AGENT_STATUS_INTERVAL=10 ARGS=--window-hours=2   # other interval, options
tools/agent-status/agent-status --help  # all options
```

Without `make`, for reference (the targets run exactly this):

```sh
tools/agent-status/agent-status [options]                # what make agent-status runs
watch -n 30 tools/agent-status/agent-status [options]    # what make agent-status-watch runs
```

It needs only `python3` (3.12 or newer) on the host and runs outside containers: the files it
reads (`~/.claude`, `/tmp/claude-<uid>`, `/proc`) are on the host. Run it from the repository root
or pass `--repo`.

Exit code: `0` no alerts, `2` at least one alert, `1` the tool could not run (for example no
transcript directory). `make` shows exit 2 as `Error 2`; that is the alert signal, not a fault.

## What it reads

| Source | Gives |
| --- | --- |
| `~/.claude/projects/<repository path>/<session>.jsonl` | the lead sessions: last action, turn state, background tasks and their end notices |
| `.../<session>/subagents/agent-*.jsonl` and `*.meta.json` | the subagents: description, last action, state |
| `/tmp/claude-<uid>/.../tasks/<id>.output` | output of each background (and foreground) command: time of the last line, last lines |
| `/proc/<pid>/fd` | whether a process still writes that output file (own processes only) |
| `plans/*.md` of the repository and of every `git worktree` | ticked steps and the first open step of each plan |

Only agents whose transcript changed within `--window-hours` (default 6) and plans changed within
the same window are shown. `CLAUDE_CONFIG_DIR` overrides `~/.claude`; `--transcripts` overrides the
whole directory.

## The report

- **FINDINGS** - what needs attention, alerts first.
- **AGENTS** - one line per agent: state, time since its last event, last action.
  `working` (a tool call runs), `thinking` (the model is answering a tool result or notice),
  `waiting` (turn ended, background tasks still run), `idle` (lead waits for the owner),
  `finished` (subagent handed back), `failed` (subagent ended by an error such as the usage limit).
- **BACKGROUND TASKS** - running tasks and tasks ended within `--recent-minutes` (default 30):
  state, time since the last output line, owner, task, and the output file of running commands
  (`tail -f` it in another terminal to watch it; do not paste it into the agent's chat).
- **PLANS** - plans with open steps: done/total and the first open step.

## Findings

| Code | Level | Meaning | What to do |
| --- | --- | --- | --- |
| `STALLED` | alert | a running command printed nothing for `--quiet-minutes` (10); the process is alive | look at the output file; the command may hang on a prompt, a lock or a network call |
| `WAITING-ON-DEAD` | alert | the agent waits for a background command, but no process writes its output and no end notice came | the agent will not wake up by itself; tell it, or restart the step |
| `NO-RESPONSE` | alert | the last event is a tool result or notice and the model has not answered for `--no-response-minutes` (15) | usage limit, API error or a closed session; check the session |
| `AGENT-FAILED` | alert | a subagent ended with an error (the notice text is shown) | resume or restart the step after the cause is gone |
| `ERROR-IN-OUTPUT` | warning | a command still runs and its last lines match `--error-pattern` | the agent sees it only at the end; decide whether to stop it |
| `SUSPICIOUS-SUCCESS` | warning | a command exited 0 but its last lines match `--error-pattern` | check that the agent did not take a failure for a pass |
| `LEFTOVER` | warning | the agent is done, but a process it started still writes its output | stop it if it is not needed (a test stack, a watcher) |

The error pattern matches `ERROR`, `FAIL`/`FAILED`, `Error:`, `Traceback`, `panic:`, `fatal:` and
`Exception`; change it with `--error-pattern`.

## Limits

- It sees agents of this repository's Claude Code sessions only (the transcript directory is
  derived from the repository path; worktree sessions started separately have their own directory,
  pass it with `--transcripts`).
- The state is derived from files: an agent that is busy in a single long model call looks
  `thinking` until the call ends.
- The transcripts hold the full conversation. The tool prints only short descriptions, but its
  input is private: do not publish the transcript directory.
