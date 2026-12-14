# CI rules: pushes to base branches and the warm-up of the build cache

Owner decision of 2026-12-05 (task T-I5-06), with D-064, D-069 and `docs/design-i4.md` "CI builds" rule 4. The workflow is
`.github/workflows/ci.yaml`; the planner is `tools/elements` (`README.md`). The rules below are written so that the
documentation repository can copy them as they are.

## Why a push runs at all

A pull request reads the build cache of its own ref and of its base branch. A push to `main` or `integration/**`
therefore runs the job `checks` with the build step only, so that the next pull request finds the toolchain images of the
base branch in the cache. A push runs no check: lint, tests, boundaries, contracts, compose check and audit run on pull
requests only.

## What a push builds

The step `Plan checks` (id `plan`) diffs `github.event.before..github.event.after` and asks the planner:
`tools/elements/elements --push BEFORE AFTER --format github`. The step `Build toolchain images` builds only what it
answers:

| Push | Output `warmup` | Images built |
| --- | --- | --- |
| Documentation, `Makefile`, `reports/`, `plans/`, `tasks/`, any `*.md`, acceptance checks only | `none` | none; the job ends green with the summary line `Push changes need no image; warm-up skipped.` |
| One or more services (code, `Dockerfile`, `dev/Dockerfile`, lock files) | `changed` | `dev-<service>` of each changed service |
| `tools/**` | `changed` | `dev-tools`, plus the tool's own image (`secrets`, `contracts`, `govulncheck`, `pip-audit`) |
| `contracts/**`, `deploy/**`, `.github/**` | `changed` | the images their element lists in `elements.toml` (`.github/**`: every image) |
| A path no element covers (`unmapped path`) | `full` | every image (fail safe) |
| The first push of a new branch (`before` all zeros) | `full` | every image |
| A forced push or an unknown `before` (not an ancestor of `after`) | `full` | every image |
| A run started by hand (`workflow_dispatch`) | `full` | every image |

"Every image" is `make ci-image-names`, the same list the step built on every push before T-I5-06. The images of a push
are the `images` of the elements in `tools/elements/elements.toml`; changing what a path warms is a change of that file.

## The guard

The step `Check the plan` fails the job when an output of `Plan checks` is missing or invalid (NC-I5-04), also on a push:
`warmup` must be `pull-request` on a pull request and `full`, `changed` or `none` otherwise; `full` and `changed` must plan
at least one image, `none` must plan none; a push never plans code checks. No step is skipped silently.

## A full warm-up by hand

```
gh workflow run ci.yaml --ref <branch>
```

builds every toolchain image of `<branch>` into its cache scope, runs no check, and needs no input. Use it when the cache
of a base branch was cleaned or evicted (`make ci-cache-report`), or when a pull request found a cold cache. The run is
awaited like any other (below).

## Rules for agents and the lead

1. **A push to `main` or `integration/**` starts a CI run.** Push to a base branch only what has to be there: the merge of
   a pull request, or the records at the end of a step that belong with the code.
2. **Working records go elsewhere.** State files, plans, briefs, reports and findings written during the work are pushed to
   a branch that does not match `integration/**` (for example `records/<iteration>`) and reach the base branch together
   with the code or at the end of the iteration.
3. **Never push to a base branch while its push run is running.** The new push cancels the running one (`concurrency:
   cancel-in-progress`), and its cache is left half warm. Wait for the run first with the waiting tool (`tools/wait`,
   `ci-run`, by run id or `--commit <sha>`), run as it is, in the background.
4. **Read before pushing again.** A base branch is not pushed twice in a row while the result of the first push run is
   unread: read its result (green, failed, cancelled), handle a failure as any CI failure (AGENTS.md hard rule 12: no
   automatic retry, a re-run by hand only for a cause outside the code), then push.
5. **A pushed base branch is never rewritten.** A forced push warms every image; it is also a history rewrite, which the
   hard rules forbid.
6. **Scratch tests of the workflow** use branches `integration/scratch-<task>-<case>`: they match the push trigger, so
   GitHub runs the workflow file of that branch. They are created from the task branch and are not deleted.
