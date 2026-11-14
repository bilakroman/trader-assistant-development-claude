#!/bin/sh
set -eu
for tool in check-boundaries measure; do
  echo "-- $tool"
  (cd "$tool" && ruff format --check . && ruff check . && mypy --strict .)
done
