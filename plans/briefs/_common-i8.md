# Common part of the briefs of iteration 8 (each brief names it; read once)

Read first: tools/wait/AGENT-RULES.md

- Model: Sonnet (owner: no Opus). Repository: `/home/roman/Documents/projects/trading/trader-assistant-development-claude`
  ("main copy", stays on `records/i8`). Your worktree: `../ta-worktrees/<brief-id>`, branch `task/<brief-id>`, created by you:
  `git worktree add ../ta-worktrees/<brief-id> -b task/<brief-id> origin/integration/i8` (or the base your brief names).
  Work and commit only there.
- AGENTS.md (of your worktree) sections: "Hard rules", "Working method", "Tools: read the list first", "Code standards"
  (your language), "Checks of code, contracts and host load", "Logs, waiting, trackers and messages", "Context economy and
  visibility", "Completion report", "Rules of the tools" (item 1); `docs/verification-rules.md`.
- **Decision log (D-095):** your own directory `<main copy>/reports/i8/<brief-id>/`, file `decisions.md`: one line per
  decision: time, decision, reason. Also record a tool judged unfit for a wait (what was needed, why) and a tool whose result
  did not give what was expected. You only write the file; the lead commits it. It is the one path outside your worktree.
- **Messages: only to the lead `main`.** No message to any other session.
- Plan file `plans/<brief-id>.md` and report `reports/<brief-id>.md` on your branch.
- Logs of long commands: `/tmp/ta-i8/<brief-id>/`. Long commands run in the background with a `timeout` prefix.
- Do **not** push, open a pull request or merge. Commit locally after each step (Conventional Commits, last line
  `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`).
- No stack, no `make dev-*`, no `make acceptance-dev` unless your brief says so.
- **Ask early.** A rule with two plausible readings or missing context is one short message to `main` in your first steps
  (options + recommendation), not a guess. No file of the result after ~20 minutes: commit and say why.
- Never print, log or copy the content of a secret.
- Before the report: stop your background commands, `make wait-sweep DIR=<your worktree>`.
- One final message: status, exit codes, counts, at most 20 failing lines, log paths, report path, head commit.
