# Iteration 9: findings
| # | Case | Where found | What happened | Decision / action | For the documentation repository | Consequences |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | AC-I9-05 as written also matches `AGENTS.md` (protected, "Until T-I9-02 is accepted ... `make ci-wait`") and history files (`i4-build-state.md`, `change-requests/`) | T-I9-00 | the check says "outside docs/, tasks/, reports/, plans/" | read by its pass condition (no target, directory, rule or list): those files are excluded in the check | name the exclusions in the check; drop the transitional sentence in the next package | none so far |
| 2 | 14 agent worktrees of iteration 5 are left in `.claude/worktrees/` | T-I9-00, `git worktree list` | cleanup of iteration 5 left them | removed on 2026-12-14 with the owner's consent (all clean; local branches kept) | none | about 1 GB of disk freed |
