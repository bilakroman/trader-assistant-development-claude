#!/bin/sh
set -eu
for tool in check-boundaries measure compose-check ci-cache; do
  echo "-- $tool"
  (cd "$tool" && python -m pytest -q)
done
