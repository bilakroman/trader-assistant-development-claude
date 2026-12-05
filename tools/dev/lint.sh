#!/bin/sh
set -eu
for tool in check-boundaries measure compose-check ci-cache agent-status usage-limit load-monitor elements wait; do
  echo "-- $tool"
  (cd "$tool" && ruff format --check . && ruff check . && mypy --strict .)
done
