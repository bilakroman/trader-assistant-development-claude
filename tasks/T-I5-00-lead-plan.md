# T-I5-00 The lead's plan: plans per debt, order, briefs

Complexity: design (the lead itself; never delegated)
Depends on: -

## Goal

Before any worker starts, the lead collects the facts, plans each debt (TD-3, TD-4, TD-5), decides the order and
the parallel work, and writes one brief per worker, so that every worker receives what its part needs and no more.

## Allowed paths

`plans/lead-i5.md`, `plans/briefs/**`, `i5-build-state.md`, `reports/T-I5-00.md`.

## Contracts and sources

`docs/design-i5.md` ("Planning duty of the lead", "Constraints on the order of work", the three debt sections),
`tasks/T-I5-01 .. 03`, `AGENTS.md` ("Briefs for workers"). Read the code the debts concern only as far as the
plan needs (list in `design.md`, "Planning duty of the lead", item 1); read by section, never a whole file.

## Deliverables

1. `plans/lead-i5.md` with, for each debt: numbered requirements with their sources, the current state in short
   facts from the code, the target state, the split into briefs, the verification plan (heavy jobs marked), the
   risks.
2. In the same file: the order table (brief, depends on, parallel with, write set, heavy jobs, log paths), the
   traceability table (requirement -> brief or recorded decision), and the model chosen for each brief with the
   reason (`AGENTS.md`, "Orchestration").
3. `plans/briefs/<task-id>-<n>.md` for every worker and every verifying agent, in the template of `AGENTS.md`.
4. `i5-build-state.md` with the order, the status of every brief, the log paths and the next step.
5. No separate message: the owner reads `plans/lead-i5.md`. A difference between the facts of the code and the
   task text that changes a requirement is a change request (`AGENTS.md`), not a message.

## Verification

- The checklist of `design.md` ("Planning duty of the lead", item 5) is answered line by line at the end of
  `plans/lead-i5.md`, each line with "yes" and where, or with the reason it does not apply.
- No two briefs that the order table marks parallel share a path in their write sets (the lead re-checks it with
  a listing of the write sets; no tool is required).
- Every brief is complete: for each requirement of its part the brief gives the source, the current state and the
  expected result, so that the worker does not have to search for them; and the lead has estimated that the
  work of the brief fits in one agent's context (`AGENTS.md`, "Briefs for workers", item 3); a brief whose work
  does not is split along a natural border.
- After this task the lead starts a fresh session from the state file, the plan and the briefs (D-053 rule 1).
