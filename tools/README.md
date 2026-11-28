# tools

- `check-boundaries/` - architecture import rules (`make boundaries`).
- `measure/` - per-container memory and CPU table (`make measure`).
- `agent-status/` - read-only status of the Claude Code agents: what runs, what waits, what is stuck
  (`make agent-status`, see its README).
- `ci-wait/` - `make ci-wait PR=<n>`: waits until the CI run of the pull request's head exists, then for its
  checks, and prints the final table and result (check every `CI_WAIT_INTERVAL` seconds, default 5).
- `contracts/requirements.txt` - hash-locked dependencies of `make contracts`
  (`requirements.in` is the source; regenerate with `pip-compile --generate-hashes`).
- `requirements-dev.txt` - hash-locked Python tooling (ruff, mypy, pytest) of the dev image.
- `dev/` - toolchain image and the lint / test scripts (see the Makefile header).
