# T-I6-02 TD-6 (a): the permanent dev environment

Complexity: standard
Depends on: T-I6-01 accepted and merged into `integration/i6`

## Goal

The dev images of the services are permanent (built once, named, kept; the same images serve the dev stack and the acceptance of T-I6-03). An agent can start a permanent development stack of its own (the whole stack or the needed parts), on the code of
its working copy, apply a change to one service with one command, and clean the stack, with debug on and
openable in a browser, without touching the production project or a test stack. Source: TD-6 of `plan.md`, D-080, D-082, D-083.

## Requirements

`design.md`, "TD-6", items 1 to 8, with the facts of the code in the table after item 13: the separate project,
ports, secrets and volumes (suggested `ta-dev`, +7500); the whole stack or named parts, with debug on (never in the `prod` stage), the address of the page printed and the application account settable; the code of a working
copy per service (one service, one agent); one apply command per service and a written description for each of
the six services; clean with a confirmation, never touching other projects, and not touched by `make clean-test`
or the test guard; no change of container limits; the memory the chosen parts need is printed before the start.

## Constraints that matter

- The existing files of `deploy/` and `contracts/**` are not changed; the overlay is a new file (`design.md`,
  constraint 5). A need to change an existing file is a change request to the owner.
- The `base` and `prod` stages of the service Dockerfiles keep their content (constraint 6, AC-I6-16); a new
  stage or a script beside them is allowed.
- The dev project name matches neither the working project nor the test pattern; the dev commands accept the dev
  project only; the test commands refuse it (NC-I6-03).
- The host has 5.9 GiB: the commands never start a part that would break the memory rule of D-082 without saying
  so before the start. Nothing is deleted without the explicit confirmation variable.
- Heavy runs go one at a time; the work of TD-6 uses the named blocks of T-I6-01 for the commands that start and
  apply.

## Deliverables

1. The project, the overlay, the commands (start, apply, status, stop, clean) and the guards.
2. For each of the six services: how to apply a change, how long it takes, what to do when it does not apply.
3. The unit tests of the commands and of the guards.
4. Rows in `CATALOG.md` for AC-I6-07 .. 11, AC-I6-17 and NC-I6-03.
5. Report: the real names, the memory of each part, the combinations of the dev stack and the test projects that fit.

## Verification

- **V** `make lint-tools`, `make test-tools`, `make acceptance-selftest`; for a service whose Dockerfile gained a
  stage, `make lint-<service>`, `make test-<service>`, `make boundaries-<service>`.
- **V** AC-I6-07 .. 11, AC-I6-17 and NC-I6-03 as written in `acceptance.md`. They start small parts of the dev stack, not
  the whole stack; the whole stack is started once by the lead only if the plan says it fits.
- No acceptance set is run.
