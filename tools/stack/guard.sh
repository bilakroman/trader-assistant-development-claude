#!/usr/bin/env bash
# The single place that decides whether a test run may start a stack (docs/design-i3.md, "Test stacks are separate from
# the working stack", rule 2). Usage: guard.sh PROJECT SECRETS_DIR
# Refuses (exit 1) when the project is not a test project (`ta-test`, `ta-test-<n>` or a set's `ta-test-<set>` such as
# `ta-test-strategy-outcomes`; in particular the working project trader-assistant and the dev project ta-dev) or when the secrets directory is,
# or lies inside, deploy/secrets.
set -euo pipefail

readonly WORKING_PROJECT="trader-assistant"
readonly DEV_PROJECT="ta-dev"
readonly TEST_PROJECT_PATTERN='^ta-test(-[a-z0-9]+)*$'

project="${1:-}"
secrets_dir="${2:-}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

refuse() {
  echo "test run refused: $*" >&2
  exit 1
}

[[ -n "${project}" && -n "${secrets_dir}" ]] || refuse "usage: guard.sh PROJECT SECRETS_DIR"
[[ "${project}" != "${WORKING_PROJECT}" ]] || refuse "project '${project}' is the working project"
[[ "${project}" != "${DEV_PROJECT}" ]] || refuse "project '${project}' is the developer's dev project (make dev-*)"
[[ "${project}" =~ ${TEST_PROJECT_PATTERN} ]] || refuse "project '${project}' must be 'ta-test' or 'ta-test-<name>'"

working_secrets="$(realpath -m "${root}/deploy/secrets")"
chosen_secrets="$(realpath -m "${secrets_dir}")"
case "${chosen_secrets}/" in
  "${working_secrets}/"*) refuse "secrets directory '${secrets_dir}' is deploy/secrets of the working stack" ;;
esac
