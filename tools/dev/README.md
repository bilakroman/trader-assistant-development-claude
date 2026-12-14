# dev

The toolchain image of the tools (`Dockerfile`) and the scripts that run inside it: `lint.sh` (ruff format and
lint, `mypy --strict`) and `test.sh` (`pytest -q`) over `check-boundaries`, `measure`, `compose-check`, `ci-cache`,
`agent-status`, `usage-limit`, `load-monitor`, `run-times`, `elements`, `wait`, `stack`, `owner-message` and `agent-log`. `secrets` is not in this
list.

Use `make lint-tools` and `make test-tools` after a change under `tools/`. Each target builds the image (cached),
then runs the script with `tools/` mounted at `/work`.

## Result

The output of the tools on stdout, one `-- <tool>` line before each; no report file. The first failing tool ends the
run; `make` exits 2 (`Error <n>`). Exit 0 means every tool passed. The service targets (`make lint-<service>`,
`make test-<service>`) work the same way with `services/<service>/dev/{lint,test}.sh`; a unit without the script
prints `== <unit>: nothing to do (<script>)`.

## Background

Yes, for long suites.
