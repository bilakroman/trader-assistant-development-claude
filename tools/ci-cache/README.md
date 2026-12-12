# ci-cache

Reads the repository's GitHub Actions caches through `gh` on the host. The report and the selection run in a
container without network or token (`python -m ci_cache`).

| Command | When | What it does |
| --- | --- | --- |
| `make ci-cache-report` | to see how full the cache is | prints the usage, the sizes by ref and by scope, the ten largest entries; `CI_CACHE_FORMAT=github` for the CI summary |
| `make ci-cache-clean` | before asking the owner to free cache | lists the entries of closed pull requests, unused `CI_CACHE_MAX_AGE_DAYS` (3) days, or of `SCOPE=<scope>`; **deletes nothing** and ends with the line `Dry run: nothing deleted...` |
| `make ci-cache-clean CONFIRM=1` | only with the owner's consent (`AGENTS.md`, hard rule 12) | deletes exactly the listed entries, one `deleted <id> <key>` line each |

## Result

Text on stdout; no file is written (temporary answers are removed). Exit 0; a failed `gh` or `docker` call ends the
command with its code (`make` exits 2, `Error <n>`). No retry. `CONFIRM=1` changes the state on GitHub and cannot
be undone.

## Background

Not needed: both are short.
