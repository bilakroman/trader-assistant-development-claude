#!/bin/sh
set -eu
for tool in check-boundaries measure compose-check ci-cache agent-status usage-limit load-monitor; do
  echo "-- $tool"
  (cd "$tool" && python -m pytest -q)
done
