#!/bin/sh
set -eu
for tool in check-boundaries measure; do
  echo "-- $tool"
  (cd "$tool" && python -m pytest -q)
done
