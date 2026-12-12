# Brief T-I8-<task>-V: verifying agent (one per task, the lead names the task and branch in the call; T-I8-06 has its own)
Agent: verifier, Sonnet
Read first: tools/wait/AGENT-RULES.md, then plans/briefs/_common-i8.md.
In your own worktree of the task branch repeat the commands of the "Verify" section of `plans/briefs/<task>-*.md`; do not
change files (decision log and `reports/<brief>.md` excepted). For T-I8-01 follow AC-I8-03: run the tools as
`tools/README.md` describes them (safe mode for those that change state) and report mismatches and what was only read.
For T-I8-02 also re-check NC-I8-01, NC-I8-02 and AC-I8-05 (names and equal/not only). Return exit codes, counts, log paths.
