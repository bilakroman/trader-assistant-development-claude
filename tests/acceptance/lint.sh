#!/bin/sh
# Format check, lint and strict type check of the acceptance code. Runs in the acceptance image.
# mypy sees each set directory separately: every set may have its own conftest.py (pytest loads them by path).
set -eu
cd /acceptance
ruff format --check --cache-dir /tmp/ruff .
ruff check --cache-dir /tmp/ruff .
mypy --cache-dir /tmp/mypy acceptance checks conftest.py stubs selftest select.py
mypy --cache-dir /tmp/mypy sets/conftest.py sets/common
for set_dir in sets/*/; do
  [ "${set_dir}" = "sets/common/" ] && continue
  if ls "${set_dir}"*.py >/dev/null 2>&1; then
    mypy --cache-dir /tmp/mypy sets/conftest.py "${set_dir}"
  fi
done
