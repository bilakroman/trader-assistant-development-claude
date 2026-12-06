# tools

- `check-boundaries/` - architecture import rules (`make boundaries`).
- `measure/` - per-container memory and CPU table (`make measure`).
- `agent-status/` - read-only status of the Claude Code agents: what runs, what waits, what is stuck
  (`make agent-status`, see its README).
- `ci-wait/` - `make ci-wait PR=<n>`: waits until the CI run of the pull request's head exists, then for its
  checks, and prints the final table and result (check every `CI_WAIT_INTERVAL` seconds, default 5; gives up
  after `CI_WAIT_TIMEOUT` seconds, default 3600, exit 124). Run it as it is: no outer `timeout`, no pipe.
- `elements/` - the one list of project elements (paths, checks, images, sets) and its reader: `make elements-plan
  BASE=<ref>` (see its README).
- `usage-limit/` - the five-hour usage limit of the account: a status line that records it, `make usage-check`,
  `make usage-wait-stop`, `make usage-wait-resume` (see its README; D-072).
- `load-monitor/` - host load of the development machine: `make load-collector-start|stop|status` record it to CSV,
  `make load-wait-critical` ends once on the critical load of D-082 (see its README).
- `run-times/` - time of runs: `make run-times RUN=<id|path|latest|list> [COMPARE="<id> <id>"] [LOAD=1]` shows the blocks with duration and share, the slowest checks, the unaccounted time, a comparison and the host load per block (see its README).
- `wait/` - `make wait-for WAIT="pid N|file P|ci-run ID|container NAME|probe -- CMD"` and `make wait-sweep DIR=<dir>`: one wait, one result line, no-progress detection; the rules for agents are in `wait/AGENT-RULES.md` (see its README).
- `contracts/requirements.txt` - hash-locked dependencies of `make contracts`
  (`requirements.in` is the source; regenerate with `pip-compile --generate-hashes`).
- `requirements-dev.txt` - hash-locked Python tooling (ruff, mypy, pytest) of the dev image.
- `dev/` - toolchain image and the lint / test scripts (see the Makefile header).
