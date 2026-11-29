# CR-LEAD-I4-4 `usage-wait-stop` waits on through stale data; AGENTS.md "Usage limits" step 1

Raised by: lead, iteration 4, 2026-11-29. Owner decided on 2026-11-29 (conversation with the lead): change the tool in
the development repository now (branch `integration/i4`), and change the agents' instructions through the
documentation repository.

Registered in the documentation repository as CR-LEAD-I4-4, decision D-074 (docs PR 4). Filed first under the
name CR-LEAD-I4-3 (commit 3ef5652); that id belongs to the wake-ups request.

## What was found
- AGENTS.md, "Usage limits", step 1 (D-072): "Exit 1 (no fresh data): the status line does not run; fix that before
  going on." `make usage-wait-stop` ended with exit 1 as soon as the shared file `~/.claude/usage-limits.json` was
  older than 180 s.
- On 2026-11-28 22:20 it ended that way (file 195 s old, i4-build-state.md); the cause was then recorded as
  "refreshInterval does not fire while sessions wait".
- Investigation on 2026-11-29 (Claude Code 2.1.332):
  1. A measurement of 5.5 minutes with two idle sessions: each wrote the file every 60 s. `refreshInterval` does fire
     while a session waits.
  2. In the Claude Code code, the `refreshInterval` timer belongs to the status line component and runs only while
     the component is mounted. When the prompt footer is replaced (a permission prompt, also one raised by a
     background subagent; `/help`; the slash-command suggestion list), the component unmounts and the timer stops
     until it closes. The documentation says only that the status line "temporarily hides during ... permission
     prompts". On 2026-11-28 the last write was 6 s after the end of a turn, the next one only at the next
     notification, more than 3 minutes later.
  3. `rate_limits` passed to the status line comes from the session's own last API response. An idle session keeps
     the file fresh, but the percentage it writes is not newer than its last request.
  4. Upstream report of a status line that stops being invoked in one session for good:
     anthropics/claude-code#82537 (closed without a fix note).
- With exit 1 on stale data, restarting the wait while the status line is still hidden ends it again at once: each
  restart is a full model turn, a loop of wake-ups until the dialog closes.

## Change made in the development repository (tools/usage-limit, `integration/i4`)
- `usage-wait-stop`: stale data no longer ends the wait. It prints `warning: usage data is N s old ...; waiting on`
  once per gap and `usage data is fresh again` when the file is written again; it ends as before with 0 (`PAUSE`) or
  3 (six hours, `TIMEOUT`). Exit 1 remains for a missing usage file and other errors.
- `usage-check` is unchanged: exit 1 on stale data.
- Risk accepted by the owner: while no status line runs, the wait cannot see the share rise; the 90 % pause is seen
  only when a status line writes again.

## Options for AGENTS.md
1. Step 1: "Exit 1 (no usage file or another error): fix that before going on. Stale data does not end the wait; it
   prints a warning and waits on." Step 2 unchanged (`usage-check` exit 1: heavy jobs one at a time).
2. Keep the text: it no longer triggers on stale data, but describes a behaviour the tool no longer has.

## Recommendation
Option 1. Also record in D-072 (or a new decision) the cause found: the status line, and its timer, runs only while
it is on screen; dialogs stop it; `rate_limits` follows only the session's own requests.

## Affects
`AGENTS.md` ("Usage limits", step 1); the decision register (D-072 note or a new decision); the iteration report of
i4. No contract, design or acceptance check is affected. The tool's README in the development repository is already
updated.
