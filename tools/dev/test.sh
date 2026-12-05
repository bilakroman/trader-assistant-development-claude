#!/bin/sh
set -eu
for tool in check-boundaries measure compose-check ci-cache agent-status usage-limit elements; do
  echo "-- $tool"
  (cd "$tool" && python -m pytest -q)
done
