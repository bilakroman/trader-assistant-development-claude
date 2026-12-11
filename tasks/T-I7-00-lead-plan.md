# T-I7-00 The lead's plan: tooling, prototype, catalogue rows, plans, order, briefs

Complexity: design (the lead itself; never delegated)
Depends on: -

## Goal

Before any worker starts, the lead starts the iteration's tooling, hands over the prototype, adds the catalogue
rows of every new id, collects the facts, plans each task, decides the order inside the constraints of the
package, sets the paths and files of every brief, and writes one brief per worker.

## Constraints that matter

- The package names no paths. The lead sets the write set of every brief from the code and checks that every
  requirement can be met inside it (D-090).
- `contracts/**` change only through this package (set 1.4.0); the existing files of `deploy/` do not change
  (`design.md`, constraint 6).
- The owner approves the expected markup of each synthetic set before the module is checked on it
  (`design.md`, constraint 3): the plan has this step, the lead sends the markups to the owner as a question
  (a milestone message, D-053 rule 4) and records the approval with its date in the plan.
- No message about the plan: the owner reads `plans/lead-i7.md`.

## Sources

`docs/design-i7.md` ("Planning duty of the lead", "Constraints on the order of work"), `docs/market-structure.md`,
`tasks/T-I7-01 .. 06`, `AGENTS.md` ("Briefs for workers", "Rules of the tools", "Verification before a
conclusion"), `contracts/README.md` ("Compatibility"). Read the code only as far as the plan needs, by section.

## Deliverables

1. The load collector (tag `i7`) and the monitor started; the branch `records/i7`; `reports/i7-findings.md` and
   `reports/i7-pushes.md` (D-089).
2. The prototype in `records/i7/prototype/` (`design.md`, "Planning duty of the lead", item 1).
3. The rows of `tests/acceptance/CATALOG.md` for every new id of `acceptance.md`, and the new wording of AC-I3-02,
   on `integration/i7` (D-092 item 1).
4. `make contracts` passes on the first commit of `integration/i7` (AC-I7-16).
5. `plans/lead-i7.md`: per task the requirements with their sources (`MS-n`, items of `design.md`), the current
   state, the target state, the split into briefs, the verification plan, the risks; the order table; the
   traceability table; the model of each brief with the reason; the step of the owner's approval of the markups.
6. `plans/briefs/<task-id>-<n>.md` for every worker and verifying agent, each starting with the link to
   `tools/wait/AGENT-RULES.md`.
7. `i7-build-state.md` with the order, the status of every brief, the log paths and the next step.

## Verification

- The checklist of `design.md` ("Planning duty of the lead", item 7) is answered line by line at the end of
  `plans/lead-i7.md`.
- No two parallel briefs share a path in their write sets.
- After this task the lead starts a fresh session from the state file, the plan and the briefs (D-053 rule 1).
