# CR-LEAD-I4-3 Fewer wake-ups of agents

Raised by: lead, iteration 4, 2026-11-29, on the owner's request. Filed and resolved in the documentation
repository (docs PR 3, register row CR-LEAD-I4-3); this file only points to it.

## What was found
Every notice that reaches an idle agent (a subagent's final report or message, the end of a background command, a
`Monitor` event) starts a new model turn that re-reads the whole context: for the lead with 150-200 thousand tokens
that is as many cached input tokens per notice, before it decides whether to answer. The rules limited polling,
output and context size, but not the number of notices.

## Resolution
D-073, accepted as proposed: AGENTS.md "Context economy and visibility" items 8-14 (a wake-up costs a turn; a worker
sends the lead one message, its final report; one wait, one notice; batch the work of a turn; short reports; no reply
without news; parallel workers started together); item 7: briefs repeat rules 1-5 and 8-13. Merged into the
documentation repository as 5871190; AGENTS.md copied to this repository by PR 56 (merged e2ba9bc).

## Affects
`AGENTS.md`, section "Context economy and visibility".
