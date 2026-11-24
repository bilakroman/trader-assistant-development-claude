#!/usr/bin/env bash
# Entry point of the acceptance suites, called by `make acceptance` (fast set, the default) and by
# `make acceptance-regression` (argument `regression`, or ACCEPTANCE_RUN=regression in the environment). Both run in the ta-test project (docs/design-i3.md).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
case "${1:-${ACCEPTANCE_RUN:-fast}}" in
  fast) exec "${HERE}/run-fast.sh" ;;
  regression) exec "${HERE}/run-regression.sh" ;;
  *) echo "usage: run.sh [fast|regression]" >&2; exit 2 ;;
esac
