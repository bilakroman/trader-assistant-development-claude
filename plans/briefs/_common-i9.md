# Common part of the briefs of iteration 9 (each brief names it; read once)

Read first: tools/wait/AGENT-RULES.md

- Model: Sonnet (owner: no Opus). Repository: `/home/roman/Documents/projects/trading/trader-assistant-development-claude`
  ("main copy", stays on `records/i9`). Your worktree: `/home/roman/Documents/projects/trading/ta-worktrees/<brief-id>`,
  branch `task/<brief-id>`, created by you from the main copy:
  `git fetch -q && git worktree add ../ta-worktrees/<brief-id> -b task/<brief-id> origin/integration/i9`. Work and commit
  only there.
- AGENTS.md (of your worktree) sections: "Hard rules", "Working method", "Tools: read the list first", "Code standards"
  (your language), "Checks of code, contracts and host load", "Logs, waiting, trackers and messages", "Context economy and
  visibility", "Completion report", "Rules of the tools" (item 1); `docs/verification-rules.md`. `tools/README.md`.
- **Decision log (D-095):** `<main copy>/reports/i9/<brief-id>/decisions.md` (your directory, the one path outside your
  worktree): one line per decision: time, author, decision and reason, written at the moment of the decision. Once
  `make agent-log` is on `integration/i9` (brief T-I9-01-1), write only by it:
  `make agent-log LOG=reports/i9/<brief-id>/decisions.md AUTHOR=<brief-id> TEXT="..."` (see its README; merge
  `origin/integration/i9` into your branch to get it). Before that: the same format, the time from `date -u +%FT%TZ`.
  Record also a tool judged unfit for a wait and a tool whose result did not give what was expected. The lead commits it.
- **Messages: only to the lead `main`.** No message to any other session.
- Plan file `plans/<brief-id>.md` and report `reports/<brief-id>.md` on your branch.
- Logs of long commands: `/tmp/ta-i9/<brief-id>/`. Long commands run in the background with a `timeout` prefix.
- Do **not** push, open a pull request or merge. Commit after each step (Conventional Commits, last line
  `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`), so that a stop loses nothing.
- No stack, no `make dev-*`, no `make acceptance-dev` unless your brief says so.
- **Ask early.** A rule with two plausible readings or missing context is one short message to `main` in your first steps
  (options + recommendation), not a guess. No file of the result after ~20 minutes: commit and say why.
- Never print, log or copy the content of a secret.
- Before the report: stop your background commands, `make wait-sweep DIR=<your worktree>`.
- One final message: status, exit codes, counts, at most 20 failing lines, log paths, report path, head commit.
