# Verification before a conclusion

Goes to `/docs/verification-rules.md` of the development repository. Protected. Owner decision D-093 of the
documentation repository; the Russian original is `docs/00-management/verification-rules.md` there.

Apply when an answer, a report, a brief, a change request or a finding states what is decided, what is open,
what is required, or draws a conclusion from the data at hand.

1. **The source wins over memory.** A statement of the state of things is made only after reading the main
   source of the topic in full (for a large file, the whole relevant section). Notes, briefs, summaries and
   earlier answers point to where to look; they are not facts. If sources disagree, the main source holds and
   the disagreement is named.
2. **Every conclusion has a basis.** A requirement, a condition, a "required" or a "decided" rests on a concrete
   record. Without one it is marked as an assumption. Decided, proposed and deferred are not mixed; a deferred
   item is not presented as a condition. Names of stages, decisions and entities that the records do not have
   are not introduced.
3. **Not found is not "not decided".** If a search by name finds nothing, search by meaning and read the
   section. If it is still not found, say so instead of drawing a conclusion.

## Main sources (development repository)

| Topic | Main source | Lower priority |
| --- | --- | --- |
| The work of a task | `AGENTS.md`, "Sources of truth" (task file, contracts, design, acceptance) | briefs, reports, state files |
| The market structure module | `/docs/market-structure.md` (its Russian source in the documentation repository: `docs/04-strategy/levels-and-liquidity/clarifications.md`) | the prototype in `records/i7/prototype/` |
| What the code does now | the code on the base branch | reports of earlier tasks |
