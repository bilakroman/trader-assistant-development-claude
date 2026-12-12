# elements

The one list of project elements and its reader (TD-5, owner decision D-083). The list says, for every path of the
repository, which checks, toolchain images and acceptance sets a change of it needs. CI and the acceptance selection read
this list; there is no second one.

- `elements.toml` - the list. Header: the **first** element whose pattern matches a path wins; the order of the elements is
  the precedence. A path no element covers is the `unknown` element (every unit's checks, every image, every set, reason
  `unmapped path`); the reader applies it, the file does not list it.
- `plan_elements/` - the reader (Python 3.12 standard library only): `ElementListLoader` (TOML, validated), `ElementList`
  (assignment of a path), `Plan` (totals and reasons), renderers, `GitPaths` / `StreamPaths`, `Application` (CLI).
- `elements` - the wrapper: `tools/elements/elements [--base REF] [--changed-from FILE|-] [--list FILE] [--format text|json|github]`.

## Use

```
make elements-plan BASE=origin/main        # prints the plan of the working copy against BASE; runs nothing
printf 'Makefile\n' | tools/elements/elements --changed-from - --format json
tools/elements/elements --base origin/main --format github     # key=value lines for $GITHUB_OUTPUT
```

Changed paths: `--changed-from FILE` (or `-` for stdin), one per line; without it, `git diff --name-only BASE...HEAD`,
uncommitted changes and untracked files of the working copy (as `ACCEPTANCE_CHANGES` in the `Makefile`).

Outputs: `text` (each path with its element, then the checks, images and sets with the reason of each), `json` (one
document: `paths`, `checks`, `images`, `sets` with reasons, `unmapped`, `nothing`), `github` (`checks=`, `images=`,
`sets=`, `unmapped=`, `nothing=`; names separated by spaces). Exit code 0; 2 when the list or the changed paths cannot be read.

## Push mode

`tools/elements/elements --push BEFORE AFTER --format github` plans the warm-up of a push to a base branch (T-I5-06): the
toolchain images of the elements the push changed, no check and no set. Output, in every format, `key=value` lines:
`warmup=` (`full`, `changed` or `none`), `images=`, `reason=`, `paths=` (number of changed paths). `full` (every image of
`[vocabulary] images`) when `BEFORE` is all zeros (a new branch), when `BEFORE` is not an ancestor of `AFTER` (a forced
push, an unknown commit) or when a changed path is unmapped; `none` when no changed path needs an image. The CI rules that
use it are in `CI-RULES.md`.

## Patterns and names

`**` any directories (also none), `*` anything except `/`, `{set}` one path segment that is the name of an acceptance set
(`{set}` in `sets` and `reason` repeats it). Checks are the names of the Make targets (`lint-<unit>`, `test-<unit>`,
`boundaries-<service>`) and `contracts`, `compose-check`, `acceptance-selftest`, `acceptance-lint`. Shortcuts:
`unit-checks`, `unit-images`, `all`. Every name is validated against the `[vocabulary]` table.

## Tests

`make lint-tools` and `make test-tools`. The test with a real temporary git repository is skipped where `git` is not
installed (the toolchain image has none); it runs on the host with `python3 -m pytest` in this directory.

## Result and background use

Text on stdout only; nothing is run or written. Exit 0, or 2 when the list or the changed paths cannot be read
(`make` then exits 2). It is short: no background needed.
