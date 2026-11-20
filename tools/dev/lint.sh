#!/bin/sh
set -eu
for tool in check-boundaries measure compose-check; do
  echo "-- $tool"
  (cd "$tool" && ruff format --check . && ruff check . && mypy --strict .)
done
