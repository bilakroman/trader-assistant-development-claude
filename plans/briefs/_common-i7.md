# Common part of the briefs of iteration 7 (each brief names it; read once)

- Repository: `/home/roman/Documents/projects/trading/trader-assistant-development-claude`. Your worktree:
  `../ta-worktrees/<brief-id>` on branch `task/<brief-id>`, created by you from `origin/integration/i7`
  (`git worktree add ../ta-worktrees/<brief-id> -b task/<brief-id> origin/integration/i7`). Work and commit only there.
- AGENTS.md sections to read: "Hard rules", "Working method", "Code standards" (your language), "Checks of code,
  contracts and host load", "Context economy and visibility", "Completion report", "Rules of the tools" (item 1),
  and `/docs/verification-rules.md`.
- Plan file: `plans/<brief-id>.md` in your worktree (template of AGENTS.md), committed on your branch; the lead copies
  it to the records. Report: `reports/<brief-id>.md` on your branch.
- Logs of long commands: `/tmp/ta-i7/<brief-id>/` (create it). Long commands run in the background with a `timeout`
  prefix; read the result lines only.
- Do **not** push, open a pull request or merge: the lead integrates. Commit locally (Conventional Commits, ending with
  the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`).
- Do **not** use the dev stack (`make dev-*`) or `make acceptance-*` unless your brief says so: until the registry of
  T-I7-01-1 is merged one agent at a time owns it.
- Known red: `make acceptance-selftest` fails on `integration/i7` with the contract pin 1.3.0
  (`selftest/test_contracts.py`, CR-T-I7-00-1). Do not touch it unless your brief says so.
- Before the report: stop your background commands, `make wait-sweep DIR=<your worktree>` (W-6).
- One message to the lead at the end: status, exit codes, counts, at most 20 failing lines, the paths of the logs and
  of `reports/<brief-id>.md`, the head commit.

## Economy and early questions (owner, 2026-12-10, after the usage spike of wave 1)
- **Commit after each step** (data files, code, tests, plan tick): a stop or a pause of the lead must lose nothing.
- **Ask early.** A rule with more than one plausible reading, or context you do not have, is a question to the lead
  (SendMessage, one short message with the options and your recommendation) within your first steps, not a guess
  written into the final report. Do not spend long reasoning on one reading before asking.
- If after ~20 minutes you have written no file of your result, commit what you have and tell the lead why.
