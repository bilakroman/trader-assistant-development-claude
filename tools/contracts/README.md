# contracts

The image of `make contracts`, which runs `contracts/validate.py` (schemas and examples of the contract set).
`requirements.in` is the source of the hash-locked `requirements.txt`
(`pip-compile --generate-hashes`).

Use `make contracts` after the contract set changed (`AGENTS.md`, "Checks of code, contracts and host load", item 4).

## Result

One line per checked schema or example (`...: ok` or the errors) and the last line `failures: <n>` on stdout; no file,
the contract directory is mounted read-only. Exit 0 when `failures: 0`, else 1 (`make` exits 2, `Error 1`).

## Background

Not needed: it is short.
