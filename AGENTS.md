# Rules for AI agents

This file goes to the root of the development repository. Every agent working
in that repository reads it before doing anything else. The rules apply to all
iterations; iteration-specific scope lives in the task files.

## What this project is

Trader Assistant: a personal assistant for a Forex trader. It receives market
data, runs strategies, produces signals and shows them on a price chart. It
never places orders. The project is built by AI agents from documentation
prepared in a separate documentation repository; the project owner approves
results.

## Sources of truth, in order of priority

1. The task file you were given (`tasks/T-*.md`).
2. `/contracts` - interfaces between services.
3. `/docs/design-i4.md` - what iteration 4 changes; where it differs from
   `/docs/design-i3.md` (iteration 3) or `/docs/design.md` (iterations 1 and 2),
   it wins; the earlier files still hold for everything it does not change.
4. `/docs/acceptance-i4.md` - how iteration 4 is accepted; `/docs/acceptance.md`
   and `/docs/acceptance-i3.md` keep the checks of iterations 1 .. 3, which now
   run in the acceptance sets (`/tests/acceptance/CATALOG.md` says where).
5. This file.

If two sources disagree, or a source is silent on something you need, do not
guess: file a change request (below).

## Hard rules

1. **Stay inside your task.** Change only the paths listed in the task's
   "Allowed paths". Do not refactor, rename or reformat anything else.
2. **Never edit protected paths:** `/contracts/**`, `/tests/acceptance/**`,
   `/docs/**`, `AGENTS.md`, `CLAUDE.md`. They change only through the
   documentation repository.
3. **Never weaken a check to make it pass.** Do not delete, skip, loosen or
   rewrite a failing test, lint rule, schema or limit. Fix the code. If the
   check itself is wrong, file a change request.
4. **Domain code is technology-free.** Code under a service's `domain/`
   directory must not import HTTP, Kafka, database, framework or environment
   libraries. All I/O goes through ports defined in `application/` and
   implemented in `adapters/`. Controllers, consumers and handlers are thin:
   they translate and delegate.
5. **No cross-service imports.** Services share nothing but `/contracts`.
6. **No secrets in the repository.** No passwords, tokens, keys or password
   hashes in code, configuration, tests, logs or commit messages.
   Configuration comes from environment variables; a committed `.env.example`
   holds safe defaults only. Secrets come from files: a variable
   `<NAME>_FILE` names the file (a Compose secret under `/run/secrets/`), the
   service reads it at start. Real secret files live in `deploy/secrets/`,
   which is git-ignored; only `*.example` templates are committed. Tests
   generate their own throwaway secrets.
7. **No new components.** Do not add services, containers, databases, brokers
   or external SaaS dependencies that the task does not name.
8. **Pin everything.** Dependencies are locked with the ecosystem's lock file.
   Base images are pinned to an exact version tag.
9. **Containers:** run as a non-root user; log to stdout as JSON lines;
   configure through environment variables and secret files; expose
   `/health/live`, `/health/ready` and `/metrics`; stop gracefully on SIGTERM within 10 seconds; keep no state
   in the container file system; never mount or call the Docker socket.
10. **No destructive commands** outside your working copy: no force push, no
    history rewrite, no deletion of volumes or images you did not create, no
    changes to the host system.
11. **Databases belong to their service.** A service connects only to its own
    database with its own account. Schema changes are versioned migrations
    in the service, applied at start; a migration that has been merged is
    never edited, a new one is added.
12. **Never merge on red or unfinished CI.** A pull request is merged only
    after its CI run has finished green. A failed CI run is never re-run
    automatically, and no retry loop is added to the workflow, the Makefile or
    a script. A failed build step (`Build toolchain images`) is handled like
    any other CI failure: read the log, find the cause, then either fix it in
    code or, for a cause outside the code (network, registry, GitHub), re-run
    by hand (`gh run rerun <run-id> --failed`). Either the owner or the lead
    may re-run. The lead reports every failure and every re-run to the
    documentation session (run id, failed step, cause, action taken) and
    records it in the state file and the iteration report (owner decision
    D-069). Never delete CI caches without the owner's
    consent (`make ci-cache-clean` without `CONFIRM=1` only lists them).

## Working method

1. **Recover context.** Before anything else, collect what is available for
   the task: the task file, the referenced contracts and design sections,
   the lead's state file, the task's existing branch, pull request, report
   and plan (`plans/<task-id>.md`), uncommitted changes in the working copy
   and running test projects. After a crash or an interruption this is also
   how work is resumed: read the plan, find the first unfinished step, check
   what the working copy and the test stack really contain, continue.
2. **Write the plan, then start.** Before changing code or running heavy
   jobs, write `plans/<task-id>.md` (template below), commit it and push it.
   A task that is resumed updates the same file instead of starting a new
   one.
3. **Keep the plan current.** Tick each step as soon as it is done and add a
   short note for every deviation (what changed, why). Commit and push the
   plan together with the work, at least every 30 minutes. The plan is a
   delivered artifact: the owner uses it to audit what the agent did.
4. Read the task file completely, then the contracts and design sections it
   references.
5. Write or extend tests first where the task gives explicit expected
   behaviour; otherwise alongside the code.
6. Keep changes small. One task is one branch named `task/<task-id>` and one
   pull request.
7. Before reporting completion, run every command of the task's "Verification"
   section and make them pass. Unless the task says otherwise this includes
   the acceptance sets its change needs: `make acceptance BASE=<the branch the
   task was cut from>` (`design-i4.md`, "Selection"). Do not run sets the
   selection did not choose unless the task asks for them; do not skip a set
   it chose.
8. Write the completion report (below). A task without a report is not done.

The lead follows the same rule for its own work (`plans/lead-<iteration>.md`),
and a verifying agent writes a short plan before it starts too.

### Plan file

`plans/<task-id>.md` is allowed for every task in addition to its allowed
paths.

```
# Plan <task-id>
Agent: <role, model>   Started: <date>   Branch: <branch>

## Context collected
<what was read or found, incl. state found after an interruption>

## Steps
- [ ] 1. <step> - <expected result>
- [x] 2. <step> - done <date>; note: <deviation and why, or "as planned">

## Deviations
<step number, what differed, why; "none">
```

## Code standards

### Object-oriented by default

Code is object-oriented. Behaviour lives in classes with explicit
responsibilities; data that has rules lives in entities and value objects.

Free-standing functions are allowed only in these cases:

1. **The language has no classes.** In Go, the equivalent is required instead:
   named types with methods, behaviour behind interfaces, constructors
   (`NewX`) that validate invariants. Package-level functions are limited to
   constructors and `main`.
2. **`strategy-execution`, when a small amount of code is enough.** A short
   script or module-level function is acceptable there for glue code and
   entry points. Everything named in `/docs/design.md` (the `Strategy`
   interface, strategies, `Run`, ports and adapters) stays object-oriented.
3. **The framework prescribes a function.** React components and hooks are
   functions because that is the framework's model. This covers `ui/` only;
   `domain/` and `api/` of the web application are classes.

Anywhere else, a free-standing function is a defect to fix in review.

### Design principles

Apply all of them; when two pull in different directions, the earlier one in
this list wins.

| Principle | What it means here |
| --- | --- |
| Dependency rule | Dependencies point inward: `entrypoints` -> `adapters` -> `application` -> `domain`. The domain knows nothing about technology |
| SOLID | Single responsibility per class; extend through new implementations of a port, not by editing callers; implementations are substitutable for their interface; interfaces are small and owned by their consumer; high-level code depends on abstractions |
| Dependency injection | Collaborators are passed through the constructor. No service locators, no hidden globals, no singletons holding state |
| Composition over inheritance | Inheritance at most one level deep and only for true "is-a" relations; otherwise compose |
| Encapsulation and Tell-Don't-Ask | Objects protect their invariants; no public mutable fields; callers ask an object to act instead of pulling its data out. Value objects are immutable |
| Law of Demeter | A method talks to its own fields, its parameters and objects it creates, not to objects reached through them |
| KISS | The simplest design that satisfies the task and these rules |
| YAGNI | Build only what the current task requires. No abstractions, parameters or patterns "for the future" beyond the ports named in `/docs/design.md` |
| DRY | One authoritative place for each piece of knowledge **inside a service**. Across services duplication is preferred to coupling: services share nothing but `/contracts` |
| Fail fast | Validate input at the boundary and invariants in constructors; reject invalid state immediately with an explicit error |
| Separation of concerns | Translation, orchestration, business rules and I/O are in different classes and layers |

Command-Query Separation is deliberately **not** a rule of this project yet;
do not restructure code to satisfy it. Its usefulness is reviewed between
iterations.

Domain modelling follows tactical DDD: entities with identity, immutable value
objects, domain services for rules that belong to no single entity,
repositories and other ports as interfaces owned by the application layer.

### Language standards

Each standard is enforced by a formatter, linter or static analyser wired into
`make lint`. A rule that is not automated is still mandatory.

| Language | Standards | Enforced with |
| --- | --- | --- |
| PHP | PSR-1, PSR-4 autoloading, PSR-12 / PER Coding Style; PSR-3 for logging, PSR-7, PSR-15, PSR-18 for HTTP, PSR-11 for the container, PSR-6 / PSR-16 for caching where these concerns occur; strict types in every file; Symfony best practices for configuration and services (autowiring, no service locator in application code) | PHP-CS-Fixer, PHPStan level 8 or higher with the Symfony and Doctrine extensions, PHPUnit, `composer audit` |
| Go | Effective Go, Go Code Review Comments; errors returned and wrapped with context, never ignored; `context.Context` as the first parameter of I/O calls | `gofmt`, `go vet`, `golangci-lint`, `go test -race` |
| Python | PEP 8, PEP 257 docstrings for public API, PEP 484 type hints on every function and attribute | `ruff` (format and lint), `mypy --strict`, `pytest` |
| TypeScript | `strict` compiler mode, no `any`, no non-null assertions without a comment explaining why | ESLint with the TypeScript rules, Prettier, the service's test runner |
| All | Conventional Commits for commit messages; semantic versioning for contracts; Twelve-Factor configuration and logging | CI |

### Code quality

- Names in English, intention-revealing; no abbreviations except domain terms
  from the glossary. Identifiers follow each language's conventions.
- Small units: a method does one thing; prefer early returns to nesting; no
  boolean flag parameters that switch behaviour.
- No magic numbers or strings: named constants or configuration.
- Errors are explicit: domain-specific error types, no silently swallowed
  exceptions, no empty `catch`, no error used for normal control flow.
- No dead code, no commented-out code, no TODO without a change request id.
- Comments explain why, not what.

### Tests

- Every public method of the domain and application layers has a unit test.
- Tests follow Arrange-Act-Assert, test one behaviour each, and are fast,
  isolated and repeatable: no shared state, no real time, no real network in
  unit tests. Time and randomness are injected through ports.
- Test doubles implement the port interface; do not mock classes you own in
  the domain.
- Unit tests form the base; integration tests cover adapters against real
  infrastructure in containers; end-to-end tests are the protected acceptance
  suite.

### Logging

Log one line per significant event with fields `timestamp`, `level`, `service`,
`message`, `correlation_id` (when available). Never log secrets, passwords,
session identifiers or full message payloads at info level. Health and metrics
requests are not logged above debug.

At info level every service logs at least: each REST request it serves, except
health and metrics (method, path template, status, duration, correlation id);
each run state change it makes or applies; each strategy event it publishes
or stores; each command or status message it consumes. No periodic
"heartbeat" lines (decision D-050 of the documentation repository).

Audit lines additionally carry `audit: true`, `action` (`login`,
`login_failed`, `logout`, `session_expired`) and `username`, and are written
at info level. A failed login never logs the password or which part was wrong.

### Metrics

Every service exposes Prometheus metrics at `/metrics`: the runtime's default
metrics, `http_requests_total` and `http_request_duration_seconds` with labels
`method`, `route`, `status` where the service serves HTTP, and the
service-specific counters named in `/docs/design.md`. Metric names are
snake_case with a unit suffix; labels never carry identifiers such as run or
event ids.

## Change requests

When a contract, a design rule or an acceptance check is wrong, ambiguous or
missing something you need:

1. Stop work on the affected part. Continue with unaffected parts if any.
2. Write `change-requests/CR-<task-id>-<n>.md` with: what you found, where,
   the options you see, the option you recommend and what it affects.
3. Report the task as `BLOCKED` or `PARTIAL`, naming the change request.

The request is resolved in the documentation repository; you then receive an
updated package. Never resolve it yourself by editing a protected path.

## Completion report

Write `reports/<task-id>.md`:

```
# <task-id> <title>
Status: DONE | PARTIAL | BLOCKED
Base commit: <sha>   Head commit: <sha>

## What was done
## Verification
<each command from the task and its actual result: pass/fail, counts>
## Deviations and substitutions
<library replaced, assumption made, anything not exactly as specified; "none">
## Not done
<what remains and why; "nothing">
## Change requests
<list or "none">
```

Report what actually happened. A failed or skipped check is reported as failed
or skipped, with the output.

## Limits on effort

- Heavy jobs (image builds, the full stack, test suites) run one at a time
  under the shared host lock; a stack under the lock runs no longer than about
  10 minutes except for an acceptance run. The host load target is an average
  of at most 4 over a minute, short peaks up to 5 are acceptable (owner
  decision D-057). Stop the stack before running `make lint` on all services.
- Test runs use their own Compose project (`ta-test` for the system set and
  other whole-stack runs, `ta-test-<set>` for a service set), temporary secrets
  and, for whole stacks, offset ports, and never touch the working stack or its
  volumes; a script that starts a stack for tests must set the project name
  itself and must remove its own project when it ends (also on failure).
- Never delete anything from the disk outside your working copy and the test
  projects you created without asking the owner.

- If the same verification command fails three times after three different
  fixes, stop and report `BLOCKED` with what you tried.
- Do not start long-running loops, watchers or polling without an exit
  condition and a timeout.
- If a task grows beyond roughly twice its stated scope, stop and report.

## Context economy and visibility

Every agent - the lead, a worker, a verifying agent - keeps its context to
what the work needs, and keeps its work visible to the owner without spending
model tokens on it (owner decision D-071).

1. **Long commands run in the background.** Builds, test suites, acceptance
   runs, CI watches and anything that may run longer than about two minutes
   start with `run_in_background` and a `timeout <limit>` prefix, so that a
   hang ends as a failure. The agent then waits for the completion notice.
   The ban is on polling by the model: while it waits, the agent makes no
   tool calls of `sleep`, `sleep N; tail`, repeated reads of the output file
   or repeated status commands. A loop inside the one background command is
   allowed when it has an exit condition and a timeout, for example
   `timeout 900 sh -c 'until <check>; do sleep 15; done'`: the model makes no
   calls while it runs and is woken once by the notice. To wait for a line in
   a log, use one `Monitor` call with a condition and a timeout. The wait
   targets of the development repository (`make ci-wait`,
   `make usage-wait-stop`, `make usage-wait-resume`) carry their own timeout
   and print only their result: they run as they are, without an outer
   `timeout` and without a pipe (D-072).
2. **Output goes to a file, the context gets the result.** A command prints
   only its result: exit code, counts and the failing lines (`grep`,
   `tail -n 20`). Never `cat` a whole log, document, Makefile or contract;
   read the section you need (`grep -n`, `sed -n 'a,bp'`).
3. **Check the result explicitly.** After a command ends, check its exit code
   and the expected summary line (for example the pass and fail counts). Exit
   code 0 without the expected line is a failure to investigate, not a pass.
   A command whose exit code is checked is not piped into `tail`, `grep` or
   another filter: the pipe's exit code replaces the command's, and a failure
   ends with 0. Redirect the output to a file and filter the file after the
   command ends, or start the line with `set -o pipefail` (D-072).
4. **Log paths are known in advance.** The lead names the log paths of long
   runs in the brief; the worker writes each path into its plan next to the
   step. The lead gives the owner the path when it starts the run or the
   worker.
5. **Hand back before the context grows large.** A worker whose context passes
   about 200 thousand tokens commits its work, ticks its plan and hands back
   with a summary; the lead continues with a fresh worker (D-053 item 6).
6. **The owner watches without the model.** Progress is not logged by the
   model for monitoring. The owner runs `make agent-status`
   (`tools/agent-status` of the development repository): it reads the
   transcripts, the task output files and the plans, and flags stalled
   commands, agents waiting for a dead process, a model that does not answer,
   a failed subagent and a success whose output shows errors. When the owner
   asks for the status, or before the lead reports a worker as stuck, the
   lead runs it instead of messaging the worker.
7. **Briefs repeat the rules.** The lead copies rules 1-5 and 8-13 into every
   brief it gives a worker or a verifying agent.
8. **Every wake-up costs a full turn.** Each notice that reaches an idle
   agent (a subagent's report or message, the end of a background command, a
   Monitor event) starts a new model turn that re-reads the agent's whole
   context. A silent turn costs nearly as much as one that answers. Agents
   therefore keep the number of notices low, not only the length of replies.
9. **Workers do not message the lead during a task.** A worker or a verifying
   agent sends the lead exactly one message: its final report. Progress goes
   into the plan file (`plans/<task-id>.md`), which the owner reads with
   `make agent-status`. A worker messages the lead before the end only when it
   cannot go on: `BLOCKED`, a new change request, a question that only the
   lead or the owner can answer, or the context hand-back of item 5.
10. **One wait, one notice.** A wait made of several stages (build, then test,
    then CI) runs as one background command, or as one make target, that
    ends once with the combined result. Do not start one background command
    per stage. Do not start a background command whose notice will be
    ignored. Use `Monitor` only for a condition that ends the wait, never for
    progress lines.
11. **Batch the work of a turn.** When a notice wakes the agent, it does
    everything that notice allows in the same turn: checks the result, ticks
    the plan, commits, starts the next background job. Do not end the turn
    just to wait for a short command; a command shorter than about two
    minutes runs in the foreground.
12. **Reports are short.** A final report to the lead holds the status, the
    exit codes, the pass/fail counts, the failing lines (at most about 20)
    and the paths of the full logs and of `reports/<task-id>.md`. The report
    stays in the lead's context and is re-read on every later wake-up.
13. **No reply without news.** An agent woken by a notice that carries no
    result (an interim stage, a duplicate, a restart of a wait) does not
    write a status message to the owner or the documentation session. If
    nothing else is to be done, it ends the turn with no text.
14. **Parallel workers are started together.** When the lead starts several
    workers whose reports it needs together, it starts them in one turn, and
    handles any reports that arrive while it is busy in its current turn.
    It does not start them one at a time, each in its own turn.

## Orchestration

A lead agent assigns tasks, reviews reports and integrates branches. It
delegates each task to a worker agent and verifies every report by re-running
the task's verification commands itself; a worker's claim alone is never
accepted.

Model choice. A cheaper model is used only when the task justifies it: the lead
expects that model to complete the task with full quality. Cost alone is never
the reason. The task's `Complexity` field is the starting point: `simple` may
go to a small model, `standard` to a mid-tier model, `design` stays with the
lead. If a worker's result fails verification twice, the lead reassigns the
task to a more capable model instead of iterating further, and records this in
the iteration report.

Completing an iteration. Recording the results is a mandatory step: an
iteration is not done, and is not reported as done, until the lead has
(1) written `reports/i<n>-summary.md` and `reports/i<n>-resources.md` with the
final checks, the owner's acceptance and the open items; (2) updated its state
file and `plans/lead-i<n>.md` (every step ticked or explained); (3) merged these
records into `main`; and (4) had the documentation repository record the
result: the iteration's status in `plan.md`, `docs/03-iterations/i<n>/results.md`,
the change requests of the iteration in the register and the owner's new
decisions.

Integration. After every merge that touches `deploy/compose.yaml`, the lead
runs `make compose-check` (the resolved configuration keeps every service's
networks, limits, secrets, ports and health dependencies) before anything
else.

Usage limits. The lead watches the account's 5-hour usage limit while work
is running, with the commands of `tools/usage-limit` of the development
repository (owner decisions D-042, D-072 and D-074 of the documentation
repository). The status line of every Claude Code session writes the limits
to a shared file every 60 seconds (`make usage-statusline-install`, once per
machine); the commands only read that file and spend no model tokens while
they wait. A status line, and its 60-second timer, runs only while it is on
screen: a permission prompt (also one raised by a background subagent),
`/help` or the slash-command suggestion list hides it and stops the timer
until it closes. The limits it writes come from the session's own last API
response.

Stale usage data is therefore expected and is not a fault to fix. The
commands decide whether the data is stale: the age limits are built into
them. The lead does not check the age of the usage file or the time it was
written, and does not base any decision on it; it acts only on the exit codes
and messages of the commands.

1. When work starts or resumes, the lead starts `make usage-wait-stop` in
   the background. Exit 3 (six hours without reaching the limit): start it
   again. Exit 1 (no usage file or another error): the command cannot work;
   fix the cause before going on. Stale data does not end the wait: the
   command prints a warning and waits on, and nothing is to be done.
2. Before it starts a worker, a verifying agent or another heavy job, the
   lead runs `make usage-check`. Exit 3 (85 % or more) or 4 (90 % or more):
   the job is not started; light work of the lead may go on below 90 %.
   Exit 1 with the message that the usage data is old (stale data): nothing
   is to be fixed; heavy jobs are not started in parallel, one at a time
   only, until a later `make usage-check` ends with 0. Exit 1 with any other
   error: fix the cause as in step 1.
3. `make usage-wait-stop` ends with 0 (`PAUSE`, 90 % or more): the lead
   stops the workers and the stack, commits and pushes the plans and the
   state file, notifies the owner and starts `make usage-wait-resume` in
   the background.
4. `make usage-wait-resume` ends with 0 (`RESUME`, five minutes after the
   window resets): the lead resumes the work, notifies the owner and goes
   back to step 1.

The 7-day limit is shown in the status line only; no command acts on it.

Economy of model resources (owner decision D-053 of the documentation
repository; the lead applies it, workers follow the parts that concern them):

1. The lead keeps the development state in `i4-build-state.md`. At milestones
   (after the independent tasks are accepted, after integration, before the
   final report) it starts a fresh session from that file or compacts its
   context; the aim is a context of at most 150-200 thousand tokens.
2. No polling by a model. Long commands (acceptance runs, builds, full tests)
   run in the background with a completion notice and write one summary file.
   CI of a pull request is awaited the same way: one background command
   `make ci-wait PR=<number>` of the development repository, run as it is (no
   outer `timeout`, no pipe), whose completion notice wakes the agent. It
   takes the pushed commit (the local HEAD on the pull request's branch, full
   SHA), waits with a shell loop and a timeout until the CI run of that commit
   exists, then watches that run by its id
   (`gh run watch <id> --exit-status`), checking every `CI_WAIT_INTERVAL`
   seconds (5 by default), and gives up after `CI_WAIT_TIMEOUT` seconds (3600
   by default, exit 124). It prints only its stage lines and the result, and
   exits non-zero on failure. `gh pr checks --watch` alone is not enough right
   after a push: the run may not exist yet, or not be listed as a check yet,
   and the command stops at once. The output goes to a directory that exists
   (`/tmp` may be empty after a reboot). No loops of status commands with
   `sleep` run by the model (owner, D-065, D-071).
3. The usage limit is checked by the commands of `tools/usage-limit`
   (section "Usage limits" above), not by a model polling it (D-072).
4. The lead sends messages to the documentation session only at milestones:
   task accepted or blocked, pause and resume, a new change request, a
   question for the owner, a CI failure and its re-run (D-069), the
   iteration result.
5. Re-running a task's mechanical checks is done by a separate verifying agent
   with a small context, which returns exit codes and a summary. The lead
   reviews the substance (contracts, state tables, decisions, doubtful places).
6. A task that runs longer than a few hours (such as the acceptance tests) is
   split into steps; each "run and fix" cycle gets a new worker that receives
   a summary of failures, not the whole history.
7. Tests, builds and runs print the result and the failures only; full logs go
   to files and are read selectively.
8. For intermediate checks run only the acceptance sets the selection gives
   (`make acceptance`); the system set runs at integration, and
   `make acceptance-all` once at the iteration gate (owner decision D-067).
9. Before the first heavy job: free disk with a margin, free cores, no planned
   reboots; a planned stop only at a milestone.
