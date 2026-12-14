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
3. `/docs/design-i9.md` - what iteration 9 changes; `/docs/market-structure.md`
   - the requirements of the market structure module (this iteration adds
   "Marker appearance"). Where `design-i9.md` differs from `/docs/design-i8.md`
   .. `/docs/design-i3.md` or `/docs/design.md`, it wins; the earlier files still
   hold for everything it does not change.
4. `/docs/acceptance-i9.md` - how iteration 9 is accepted; `/docs/acceptance.md`,
   `/docs/acceptance-i3.md` .. `/docs/acceptance-i8.md` keep the checks of
   iterations 1 .. 8, which run in the acceptance sets or are checks of tools
   (`/tests/acceptance/CATALOG.md` says where).
5. This file.

If two sources disagree, or a source is silent on something you need, do not
guess: file a change request (below).

## Hard rules

1. **Stay inside your task.** Change only the paths of your brief's "Write
   set" (the lead sets it when it plans, owner decision D-090: the task files
   describe the result and the constraints that matter, not paths). A change
   that the result needs but the write set does not cover is not made: ask the
   lead, who widens the set or files a change request. Do not refactor, rename
   or reformat anything else.
2. **Never edit protected paths:** `/contracts/**`, `/tests/acceptance/**`,
   `/docs/**`, `AGENTS.md`, `CLAUDE.md`. They change only through the
   documentation repository, except a path that the brief names in its "Write
   set" because the task's result needs it (for example `AGENTS.md` for a rule
   of a tool, or the shared acceptance code for a runner): then only that path,
   only for that brief.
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
   service reads it at start. Every real password, token and key used in the
   work on the project lives in the one directory `secrets/` in the root of the
   project, which is git-ignored (owner decision D-101):
   `secrets/deploy/<environment>/` (`prod`, `dev`, `test`, others as they appear) holds
   the secrets of an environment, and one directory beside `deploy` holds the
   secrets needed for the work on the project (`docs/design-i8.md`,
   "Secrets"). Only the `*.example` templates are committed, in
   `deploy/secrets/`. Never print, log or copy the content of a secret into a
   report, a brief or a message. Tests generate their own throwaway secrets, in
   `secrets/deploy/test/<project>/`, and remove them with their stack.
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
    may re-run. The lead records every failure and every re-run (run id,
    failed step, cause, action taken) in the findings file and the push log
    (owner decisions D-069, D-092 item 5); the documentation session reads
    them from `main`. Never delete CI caches without the owner's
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
7. Before reporting completion, run every command of the task's or brief's
   "Verification" section and make them pass, and the checks of "Checks of
   code, contracts and host load" below for the units you changed. Run the
   acceptance sets only where the task or the brief names them; do not run a
   set it does not name, and do not skip one it names.
8. Write the completion report (below). A task without a report is not done.

The lead follows the same rule for its own work (`plans/lead-<iteration>.md`),
and a verifying agent writes a short plan before it starts too.

### Plan file

`plans/<task-id>.md` is allowed for every brief in addition to its write set.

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

## Tools: read the list first

Before you choose a tool, and before you write your own construction (a loop, a
script, a chain of commands), read the common list of tools of the repository
(`tools/README.md`; owner decision D-096): for
each tool it says when to use it, how, and in what form it gives its result. A
task that adds or changes a tool updates its description and the list in the
same task.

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

## Checks of code, contracts and host load

Owner decisions D-082, D-083 and D-084 of the documentation repository.

1. **Checks by service.** An agent that changed the code of a service runs,
   before the report and before each commit, `make lint-<service>` and
   `make test-<service>` of that service (every service it changed), and
   `make boundaries-<service>`. It does not run the general `make lint` and
   `make test`. A change of `tools` is checked by `make lint-tools` and
   `make test-tools`. If a command for the service or the mode does not exist
   yet, the general one is used: a missing tool never stops the work. A
   verifying agent repeats the same commands for the task's service.
2. **Nothing on dev at integration and at the iteration gate.** The lead
   does not run `make lint`, `make test`, `make audit`, the general
   `make compose-check` or `make contracts` there: the service checks passed
   in the work on the service and the code has not changed since; the audit
   runs in CI, and the rules of `compose-check` belong to the acceptance of
   each service.
3. **Global settings.** `contracts/**` and `deploy/**` are not changed during
   an iteration without the owner's agreement; when they are, the lead runs the
   checks of every unit. In iteration 9 the owner agreed, with this package, to
   the contract set 1.6.0; `deploy/` does not change; anything else is a change
   request. Development tools and intermediate code (`tools`,
   `Makefile`, the shared acceptance code and the like) are not global
   settings: only their own checks run (`lint-tools`, `test-tools`, the style
   check of the acceptance code, D-076); `Makefile` has no checks of its own,
   its targets are checked in the work on them; no full run.
4. **Contracts.** They are formed and checked in the documentation repository
   before an iteration starts. A change in the middle of an iteration goes
   through the documentation repository and the owner; after the copy the lead
   runs `make contracts` before work goes on. CI keeps the contract check on
   pull requests.
5. **Memory limits.** An agent that changed the memory limit of a container
   checks the total limit against the table of containers and the memory
   budget in `design.md`, and tells the owner if the total exceeds the budget.
6. **Host load (D-082).** The one-minute load average is at most 5. Above 5
   is allowed up to 10 minutes in a row, above 7 up to 5 minutes in a row; for
   longer the lead lowers the load by pausing what gives the greatest effect
   (for example the second or third heaviest agent, keeping the first and the
   lighter ones); the lead decides, by the load of the agents' processes and
   containers when the monitor gives it, otherwise by the complexity and
   duration of the agents' tasks. Memory is a limit: critical when it is fully
   used for more than 5 minutes in a row. Peaks and averages are data for the
   reports, not deviations. An agent reacts only to the critical signal of the
   monitor (`make load-wait-critical`). Image builds go one at a time (D-082
   item 5) until the measurements of the time blocks (D-081) are used to
   decide otherwise.

## Logs, waiting, trackers and messages

Owner decision D-095 of the documentation repository.

1. **Decision log.** Every agent keeps its own log of decisions: time,
   decision, reason, so that the order of events can be followed. The lead
   collects the logs into one set and hands it over with the results of the
   iteration. Before work starts the lead proposes the directory of the logs to
   the owner for approval, and names it in the message that reports the
   iteration complete. Once the log tool of T-I9-01 is accepted, an entry of a
   decision log or of the incident log is written only by it, at the moment of
   the decision: the command sets the time.
2. **Waiting.** Until T-I9-02 is accepted, the CI of a pull request is awaited
   by `make ci-wait PR=<number>`, after it by `wait-for ci-run` alone.
   Use the existing tools (`wait-for`,
   `usage-wait-*`, `load-wait-critical`, a background command with a notice).
   An own construction (a loop, `sleep`) is allowed only if the tool does not
   give the needed result or needs excessive processing. Before choosing, judge
   what the tool returns and whether the needed data can be taken from it. Write
   into the decision log: (a) a tool judged unfit, what was needed and why the
   tool alone did not fit; (b) a tool used whose result did not give what was
   expected, so the data were collected by an own script: the same description.
3. **Incident log.** The lead keeps a separate log of incidents and abnormal
   situations, with the cause and the consequences of each; it is part of the
   results of the iteration.
4. **Trackers at the start.** When work starts the lead checks that the usage
   limit tracker and the load tracker run, and starts a missing one before the
   first task. A failure to start is an incident and the owner is told.
5. **One addressee.** The brief of every worker and verifying agent names the
   lead as the only addressee of its messages (a required field). No agent
   writes to another session, the documentation session among them.

## Telling the owner

Owner decisions D-102 of the documentation repository. The lead sends the
message, by `make owner-message`.

Send a message when both hold: the work is stopped or cannot go further without
the owner; the agent cannot go on by itself (the owner takes the decision, or
the agent cannot remove the cause).

| Label | When |
| --- | --- |
| `[Решение]` | A question that the owner decides by the rules of the project: consent for Opus, a contradiction in the sources, work beyond the task, the word «вливай» |
| `[Прерывание]` | The work stopped and will not resume without the owner: the trackers failed to start, a CI failure that cannot be removed, a lost access |
| `[Пауза]` | The pause threshold of the 5-hour limit is reached (90 %); the message gives the time when work goes on (five minutes after the window resets) |

Do not send one for: a normal wait for CI or load, a question the agent settles
from the documents itself, an interim result. Waiting for the reset after a
`[Пауза]` needs no further message. One message per situation, again only if the
situation changes. Form: the label and one or two lines in Russian (what happened
and what is needed from the owner; for `[Пауза]`, what happened and when work
goes on), without context or links. If sending fails: an entry in the incident
log and a message in the session.

## Briefs for workers

The lead's way of giving work to a worker or a verifying agent. The aim is
that the agent has what it needs for good work and nothing that makes its
context grow (owner request for iteration 5).

1. **One brief, one concern.** A brief goes to one agent, is saved as
   `plans/briefs/<task-id>-<n>.md` and is the first thing the agent reads
   after the sections of this file that the brief names. The agent's plan
   file (`plans/<task-id>-<n>.md`) starts from it.
2. **Template.**

   ```
   # Brief <task-id>-<n>: <title>
   Agent: <role, model>   Branch: <branch>   Base: <branch>
   Depends on: <brief ids or none>   Runs in parallel with: <brief ids or none>

   ## Why
   2-5 lines: the debt or requirement in the lead's words, with its source
   (task file section, decision id).

   Messages: only to the lead <name>.

   ## Read
   The exact files and sections or line ranges, in reading order, and the
   sections of AGENTS.md that apply (for example: Hard rules, Working method,
   Checks of code, Completion report, Code standards for one language).
   Nothing else. Facts the lead already extracted (what a file does today,
   which target calls what) are written into the brief so the agent does not
   have to read five files to learn them.

   ## Change
   Numbered. Each item: the path, and what changes in it, in the words of the
   requirement. Quote a requirement where its exact wording matters.

   ## Do not touch
   Paths and behaviours, including the ones that look related and belong to a
   parallel brief or to another debt.

   ## Result
   What exists and what the commands print when the work is done.

   ## Verify
   The exact commands in order, the line or exit code that means success, the
   log path of each long command, which are heavy, which the verifying agent
   repeats.

   ## Report back
   One message to the lead (AGENTS.md, "Context economy", item 12) and the
   report file path.
   ```
3. **Completeness first, then economy.** A brief contains everything the
   worker needs to do the work well; there is no limit on its length, on the
   number of files it names or on the number of deliverables, and nothing
   needed is cut to fit one. What keeps the context small is the choice of
   content: the worker reads documents and code by section or line range, the
   brief carries the facts the lead already extracted, and it gives the
   deliverables of the task file that the worker needs, not the whole file.
   The worker's own limit is the one of "Context economy", item 5: it hands
   back at about 200 thousand tokens. When the lead sees that the work will
   not fit in one agent's context, it splits the work along a natural border
   (a service, a deliverable, a step) into briefs with their own write sets;
   it does not shorten the information.
4. **Reference, do not copy.** The brief points to a decision or a design
   section by id and heading; it copies text only where the wording is the
   requirement. The worker reads documents by section.
5. **Write sets.** A brief lists the paths its worker may change; the lead
   sets them from the code, and checks that each requirement of the task can be
   met inside them (for example that a new tool is added to the scripts that
   list the tools, and that every new check id gets its row in
   `tests/acceptance/CATALOG.md`, D-089 and D-090). Two briefs that run at the
   same time have write sets that do not overlap; shared files (`Makefile`,
   `.github/workflows/ci.yaml`, the acceptance runner) are changed by one brief
   at a time, and their pull requests are merged one at a time.
   A brief starts with the line `Read first: tools/wait/AGENT-RULES.md`
   (see "Rules of the tools" below).
6. **Verifying agent.** Its brief is shorter: the task's verification
   commands that it repeats, the log paths, the success lines, nothing about
   how the work was done.
7. **What the lead keeps for itself.** The decisions the sources do not make,
   changes of order, any change request, the review of the substance of a
   result.

## Change requests

When a contract, a design rule or an acceptance check is wrong, ambiguous or
missing something you need:

1. Stop work on the affected part. Continue with unaffected parts if any.
2. Write `change-requests/CR-<task-id>-<n>.md` with: what you found, where,
   the options you see, the option you recommend and what it affects.
3. Report the task as `BLOCKED` or `PARTIAL`, naming the change request.

The request is resolved in the documentation repository; you then receive an
updated package. Never resolve it yourself by editing a protected path.

Before you write in a change request, a report, a brief or a finding that
something is done, open, required or decided, follow
`/docs/verification-rules.md` (owner decision D-093): read the main source of
the topic, give each conclusion its basis, and say "not found" instead of
"not decided".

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
or skipped, with the output. Statements of what is done, open or required
follow `/docs/verification-rules.md` (D-093).

## Rules of the tools

The rules of two tools of the development repository are kept in their own
files and are not copied here (owner decision D-089). Read the file when its
condition holds; the file is the rule, this list is only the pointer.

| Read | When |
| --- | --- |
| `tools/wait/AGENT-RULES.md` (W-1 .. W-9) | Before any wait: for CI, a process, a container, a file, a probe. A brief of a worker starts with a link to it |
| `tools/elements/CI-RULES.md` | Before a push to `main` or to `integration/**`, and before writing working files (plans, reports, state files, logs) to a branch |

Consequences that the lead and the workers apply:

1. **Background commands do not outlive the report.** A worker ends its
   background commands before it reports and runs `make wait-sweep`. The lead
   runs `make wait-sweep` after each report as a step of accepting it.
   Leftovers, and any result `stuck`, `timeout` or `error` of a wait, are a
   finding with its cause (item 4).
2. **Working records go to `records/<iteration>`.** T-I9-00 creates the branch
   `records/i9`. Plans, state files, reports, findings and push logs are
   written there, not to `integration/i9` or `main` (a push of them would run
   CI for nothing). The records are merged into `main` after the owner accepts
   the iteration. Nothing is pushed to a base branch while its own push run of
   CI is going (`wait-for ci-run`). Once, by hand, before the acceptance, the
   cache of every image is warmed by one full run.
3. **The lead keeps a push log** `reports/i9-pushes.md`: time, branch, commit,
   reason, the CI run, what it built, the result. The iteration report
   judges the effect of the rule from it.
4. **A findings file from the first day:** `reports/i9-findings.md`, one row per
   case with the columns: case, where found, what happened, decision, for the
   documentation repository, **consequences** (time lost or other). The
   iteration report is built from three files: summary, resources, findings.
   A case where a real run found a defect that the self-tests missed carries
   its own mark in the findings and gets its own section of the summary for
   the owner (D-092 item 6).
5. **`make` reports a failed recipe with exit code 2.** The real code of the
   command (3, 4, 1 and so on) is in the line `Error N` and in the message;
   read them before judging the result.
6. **The load collector starts in T-I9-00**, at the start of the iteration
   (`make load-collector-start`), and the monitor with it ("Host load" below).
   The default tag names no iteration; the lead's plan sets the tag of the
   iteration (D-092 item 2).
7. **Catalogue rows first.** The first task of an iteration adds the rows of
   `tests/acceptance/CATALOG.md` for every new id of the iteration's acceptance;
   each later brief refines the rows of its own ids (D-092 item 1).
8. **The dev stack is shared** (D-092 item 4). Its commands keep a registry of
   the users (agent, service, time). A service container belongs to one agent
   at a time (D-083): never take, restart or apply to a service another agent
   holds; the shared infrastructure and observability are reused, not started
   again; the entries of agents that are no longer running are removed by the
   check of the tool; the last agent that leaves runs `dev-down`. Disk
   accounting stays as it is: `df -h .` before a heavy job (D-092 item 7).

## Limits on effort

- Heavy jobs (image builds, the full stack, test suites, acceptance sets) run
  one at a time: image builds are never started in parallel while their memory
  cost is unknown (D-082). The host load rule is in "Host load" below. The
  general lock "heavy jobs one at a time" and the 10-minute limit of a stack
  under the lock of earlier iterations no longer apply (D-082 item 7).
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
   targets of the development repository (`wait-for`,
   `make usage-wait-stop`, `make usage-wait-resume`,
   `make load-wait-critical`) carry their own timeout and print only their
   result: they run as they are, without an outer `timeout` and without a pipe
   (D-072). Before any wait, read `tools/wait/AGENT-RULES.md` ("Rules of the
   tools" below).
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
   lead runs it instead of messaging the worker. `make agent-status` (an
   overview for the owner) and `wait-for sweep` (a search for leftover
   processes) are different tools and are not mixed: `agent-status` does not
   call `sweep` (D-089 item 8).
7. **Briefs point to the rules, they do not copy them.** A brief names the
   sections of this file the worker must read ("Briefs for workers" below)
   and quotes by number only the rule the work is most likely to break.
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

Model choice. At most one agent on Opus works at a time: the lead, if it runs
on Opus; workers and verifying agents run on Sonnet or a smaller model (owner
decision D-095). The lead starts an agent on Opus only for a task with a large
context and a hard analysis, and only with the owner's consent, each time,
naming the task and the reason. A cheaper model than Sonnet is used only when
the task justifies it: the lead expects that model to complete the task with
full quality. The task's `Complexity` field is the starting point: `simple` may
go to a small model, `standard` to a mid-tier model, `design` stays with the
lead. If a worker's result fails verification twice, the lead does not
iterate further with the same brief: it splits or rewrites the brief, or asks
the owner for an agent on Opus, and records this in the iteration report.

Order of the work. The lead starts workers in waves by the steps of its plan,
and each worker commits after each step. A worker that finds something unclear
asks early, before it builds on a guess. Development starts in a new session of
the lead after T-I9-00.

Completing an iteration. Recording the results is a mandatory step: an
iteration is not done, and is not reported as done, until the lead has
(1) written `reports/i<n>-summary.md`, `reports/i<n>-resources.md` and
`reports/i<n>-findings.md` with the final checks, the owner's acceptance and the
open items, and collected the transcripts available of the sessions and agents
of the iteration into `transcripts/i<n>` in the root of the project, which git
ignores (never committed; the report gives the path and what is missing; owner
decision D-106); (2) updated its state
file and `plans/lead-i<n>.md` (every step ticked or explained); (3) merged these
records into `main`; and (4) had the documentation repository record the
result: the iteration's status in `plan.md`, `docs/03-iterations/i<n>/results.md`,
the change requests of the iteration in the register and the owner's new
decisions (the documentation session does (4) from `main`). A record that goes into the pull request of
the iteration is written so that it does not depend on the result of that pull
request (its merge and CI run): it is not completed afterwards; the
documentation session checks the result. Before the records
are merged, the lead cleans up the temporary data of the iteration: temporary
directories, the working copies and the local branches of the tasks,
background processes, the containers and volumes of its own projects; images
and build cache only where they cannot be reused, with a list to the owner by
the rule of Docker cleanup. What stays: the branches on GitHub, the permanent
dev images, the history of runs, the CSV files of the collector (D-092 item 5).

Integration. After every merge that touches `deploy/compose.yaml`, the lead
runs `make compose-check` (the resolved configuration keeps every service's
networks, limits, secrets, ports and health dependencies) before anything
else.

Planning. Before it delegates anything the lead plans (`design-i9.md`,
"Planning duty of the lead"): `plans/lead-i<n>.md` with the plan of each work
item, the order and the parallel sets, and `plans/briefs/` with one brief per
agent ("Briefs for workers"). The paths and the files of every brief are the
lead's decision (D-090). A worker is never started from a task file alone.

Host load. The lead (1) starts the collector when the iteration starts, in
T-I9-00 (`make load-collector-start`; a second start does
nothing) and tells the owner if `make load-collector-status` shows a cleanup
request for old files; it never deletes them; (2) starts `make
load-wait-critical` in the background, as it does `make usage-wait-stop`: run
as it is, no outer `timeout`, no pipe. Exit 3 (six hours without a critical
signal): start it again. Exit 4 (the collector stopped): start the collector,
then the monitor. Exit 1: fix the cause. Exit 0 (critical): the message names
the rule and the heaviest agent processes and containers; the lead pauses what
gives the greatest effect (rule 6 of "Checks of code, contracts and host
load"), notes the pause in its state file, starts the monitor again and
resumes the paused work when the load is back to normal. The lead reads the
CSV file only to write the reports.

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

1. The lead keeps the development state in `i9-build-state.md`. At milestones
   (after the independent tasks are accepted, after integration, before the
   final report) it starts a fresh session from that file or compacts its
   context; the aim is a context of at most 150-200 thousand tokens.
2. No polling by a model. Long commands (acceptance runs, builds, full tests)
   run in the background with a completion notice and write one summary file.
   CI of a pull request is awaited the same way: one background command
   (`wait-for ci-run`, as `tools/wait/AGENT-RULES.md`
   says), run as it is (no outer `timeout`, no pipe), whose completion notice
   wakes the agent. No loops of status commands with `sleep` run by the model
   (owner, D-065, D-071).
3. The usage limit is checked by the commands of `tools/usage-limit`
   (section "Usage limits" above), not by a model polling it (D-072).
4. The lead sends messages to the documentation session only at milestones:
   task accepted or blocked, pause and resume, a new change request, a
   question for the owner (in this iteration also the expected markups of the
   synthetic sets for the owner's approval, and the live check), the
   iteration result. The lead writes the reports and the findings; recording
   the results in the documentation repository (results, plan, change
   requests) is a step of the documentation session, which it does from
   `main` without a separate notice (D-092 item 5). CI failures and re-runs go
   to the findings and the push log, not to messages.
4a. Before it ends a session at a milestone, the lead brings its state file to
   the current step (where the records are, what runs in the background, the
   next step), pushes it to `records/<iteration>` and gives the owner a ready
   phrase to start the next session (D-092 item 3). Leads are not started
   automatically.
5. Re-running a task's mechanical checks is done by a separate verifying agent
   with a small context, which returns exit codes and a summary. The lead
   reviews the substance (contracts, state tables, decisions, doubtful places).
6. A task that runs longer than a few hours (such as the acceptance tests) is
   split into steps; each "run and fix" cycle gets a new worker that receives
   a summary of failures, not the whole history.
7. Tests, builds and runs print the result and the failures only; full logs go
   to files and are read selectively.
8. This iteration accepts **only the affected services**: the dev acceptance
   (`make acceptance-dev SERVICE=<service>`) of `market-data`,
   `strategy-execution`, `gateway` and `web`, each when the work on it is
   finished and once more on the integrated code, and ends with the live check of
   the owner. No system set, no `make
   acceptance-all`, no prod acceptance, no run of the sets of
   `strategy-management` or `strategy-outcomes` (owner decisions D-080, D-094).
9. Before the first heavy job: free disk with a margin, free cores, no planned
   reboots; a planned stop only at a milestone.
