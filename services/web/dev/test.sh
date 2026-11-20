#!/bin/sh
# Unit and component tests; no network needed. The contract schemas are read from /contracts.
set -eu
npx --no-install vitest run --no-file-parallelism
