#!/bin/sh
set -eu
for tool in check-boundaries measure compose-check ci-cache; do
  echo "-- $tool"
  (cd "$tool" && ruff format --check . && ruff check . && mypy --strict .)
done
