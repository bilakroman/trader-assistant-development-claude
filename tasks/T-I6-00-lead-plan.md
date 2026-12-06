# T-I6-00 The lead's plan: collector, records branch, plans per debt, order, briefs

Complexity: design (the lead itself; never delegated)
Depends on: -

## Goal

Before any worker starts, the lead starts the iteration's tooling, collects the facts, plans each debt (TD-7,
TD-6), decides the order inside the constraints of the package, sets the paths and files of every brief, and
writes one brief per worker, so that every worker receives what its part needs and no more.

## Constraints that matter

- The order of the debts is fixed by the owner: all of TD-7 is accepted and merged into `integration/i6` before
  any work of TD-6 starts (`design.md`, "Constraints on the order of work", item 2). The order inside a debt, and
  the parallel work inside it, is the lead's decision.
- The package names no paths. The lead sets the write set of every brief from the code and checks that every
  requirement of the task can be met inside it (D-090): a new tool is added to the scripts that list the tools,
  every new id of `acceptance.md` gets a row in `tests/acceptance/CATALOG.md`.
- The existing files of `deploy/` and `contracts/**` are not changed (`design.md`, constraint 5).
- No message about the plan: the owner reads `plans/lead-i6.md`.

## Sources

`docs/design-i6.md` ("Planning duty of the lead", "Constraints on the order of work", the two debt sections),
`tasks/T-I6-01 .. 03`, `AGENTS.md` ("Briefs for workers", "Rules of the tools"). Read the code the debts concern
only as far as the plan needs (list in `design.md`, "Planning duty of the lead", item 1); by section, never a
whole file.

## Deliverables

1. The load collector and the monitor started (`make load-collector-start`, `make load-wait-critical`); the branch
   `records/i6`; `reports/i6-findings.md` and `reports/i6-pushes.md` created (D-089).
2. `plans/lead-i6.md` with, for each debt: numbered requirements with their sources, the current state in short
   facts from the code, the target state, the split into briefs, the verification plan (heavy jobs marked), the
   risks.
3. In the same file: the order table (brief, depends on, parallel with, write set, heavy jobs, log paths), the
   traceability table (requirement -> brief or recorded decision), the model chosen for each brief with the
   reason (`AGENTS.md`, "Orchestration"), the choice of the service set of AC-I6-01 and of the service of
   AC-I6-15 with the reason, and the combinations of the dev stack and the test projects that fit in memory.
4. `plans/briefs/<task-id>-<n>.md` for every worker and every verifying agent, in the template of `AGENTS.md`;
   each starts with the link to `tools/wait/AGENT-RULES.md`.
5. `i6-build-state.md` with the order, the status of every brief, the log paths and the next step.

## Verification

- The checklist of `design.md` ("Planning duty of the lead", item 5) is answered line by line at the end of
  `plans/lead-i6.md`, each line with "yes" and where, or with the reason it does not apply.
- No two briefs that the order table marks parallel share a path in their write sets (the lead re-checks it with
  a listing of the write sets; no tool is required).
- Every brief is complete: for each requirement of its part it gives the source, the current state and the
  expected result; the lead has estimated that the work of the brief fits in one agent's context; a brief whose
  work does not is split along a natural border.
- After this task the lead starts a fresh session from the state file, the plan and the briefs (D-053 rule 1).
