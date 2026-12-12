#!/usr/bin/env bash
# Prints the directory of every secret of the project: `secrets/` of the main working copy (docs/design-i8.md,
# "Secrets"), found from any working copy, so that no working copy needs its own copy of a secret file.
# Usage: secrets-root.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# A git hook or a caller's shell must not redirect the search to another repository.
common="$(env -u GIT_DIR -u GIT_COMMON_DIR -u GIT_WORK_TREE git -C "${here}" rev-parse --path-format=absolute --git-common-dir)"
printf '%s/secrets\n' "$(dirname "${common}")"
