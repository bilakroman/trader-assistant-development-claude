#!/usr/bin/env bash
# The single place that decides whether a dev command may act (docs/design-i6.md, TD-6 (a) items 1 and 5; NC-I6-03).
# Usage: dev-guard.sh PROJECT SECRETS_DIR [REQUESTED_PROJECT...]
# Accepts only the dev project ta-dev. Refuses (exit 1) the production project, every test project name, any other
# name (also a project requested on the command line, given as REQUESTED_PROJECT), and every secrets directory but
# secrets/deploy/dev of the main working copy (so never the production or a test one).
set -euo pipefail

readonly DEV_PROJECT="ta-dev"
readonly PRODUCTION_PROJECT="trader-assistant"
readonly TEST_PROJECT_PATTERN='^ta-test(-[a-z0-9]+)*$'

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

refuse() {
  echo "dev command refused: $*" >&2
  exit 1
}

check_project() {
  local project="$1"
  [[ "${project}" != "${PRODUCTION_PROJECT}" ]] || refuse "project '${project}' is the production project"
  [[ ! "${project}" =~ ${TEST_PROJECT_PATTERN} ]] || refuse "project '${project}' is a test project"
  [[ "${project}" == "${DEV_PROJECT}" ]] || refuse "project '${project}' is not the dev project '${DEV_PROJECT}'"
}

[[ $# -ge 2 && -n "$1" && -n "$2" ]] || refuse "usage: dev-guard.sh PROJECT SECRETS_DIR [REQUESTED_PROJECT...]"
project="$1"
secrets_dir="$2"
shift 2
check_project "${project}"
for requested in "$@"; do
  check_project "${requested}"
done

secrets_root="$("${here}/secrets-root.sh")" || refuse "cannot find the secrets directory"
expected="$(realpath -m "${secrets_root}")/deploy/dev"
[[ "$(realpath -m "${secrets_dir}")" == "${expected}" ]] ||
  refuse "secrets directory '${secrets_dir}' is not the dev secrets directory ${expected}"
