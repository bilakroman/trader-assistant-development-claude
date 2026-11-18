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
3. `/docs/design.md` - structure of the repository and of each service.
4. `/docs/acceptance.md` - how the iteration is accepted.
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
    after its CI run has finished green.

## Working method

1. Read the task file completely, then the contracts and design sections it
   references.
2. Write or extend tests first where the task gives explicit expected
   behaviour; otherwise alongside the code.
3. Keep changes small. One task is one branch named `task/<task-id>` and one
   pull request.
4. Before reporting completion, run every command of the task's "Verification"
   section and make them pass.
5. Write the completion report (below). A task without a report is not done.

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

- The target laptop has two or three cores. Run at most two heavy jobs at once
  (image builds, test suites, the full stack); stop the stack before running
  `make lint` on all services.

- If the same verification command fails three times after three different
  fixes, stop and report `BLOCKED` with what you tried.
- Do not start long-running loops, watchers or polling without an exit
  condition and a timeout.
- If a task grows beyond roughly twice its stated scope, stop and report.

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

Integration. After every merge that touches `deploy/compose.yaml`, the lead
runs `make compose-check` (the resolved configuration keeps every service's
networks, limits, secrets, ports and health dependencies) before anything
else.

Usage limits. The lead checks the account's 5-hour usage limit while work is
running. At 90 % or more it commits and pushes the current state, stops
workers and the stack, notifies the owner, and resumes after the limit resets
(owner decision D-042 of the documentation repository).
