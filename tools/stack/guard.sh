#!/usr/bin/env bash
# The single place that decides whether a test run may start a stack (docs/design-i3.md, "Test stacks are separate from
# the working stack", rule 2). Usage: guard.sh PROJECT SECRETS_DIR
# Refuses (exit 1) when the project is not a test project (`ta-test`, `ta-test-<n>` or a set's `ta-test-<set>` such as
# `ta-test-strategy-outcomes`; in particular the working project trader-assistant and the dev project ta-dev) or when the secrets directory is not
# secrets/deploy/test/<project> of the main working copy, the only one of that project.
set -euo pipefail

readonly WORKING_PROJECT="trader-assistant"
readonly DEV_PROJECT="ta-dev"
readonly TEST_PROJECT_PATTERN='^ta-test(-[a-z0-9]+)*$'

project="${1:-}"
secrets_dir="${2:-}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

refuse() {
  echo "test run refused: $*" >&2
  exit 1
}

[[ -n "${project}" && -n "${secrets_dir}" ]] || refuse "usage: guard.sh PROJECT SECRETS_DIR"
[[ "${project}" != "${WORKING_PROJECT}" ]] || refuse "project '${project}' is the working project"
[[ "${project}" != "${DEV_PROJECT}" ]] || refuse "project '${project}' is the developer's dev project (make dev-*)"
[[ "${project}" =~ ${TEST_PROJECT_PATTERN} ]] || refuse "project '${project}' must be 'ta-test' or 'ta-test-<name>'"

secrets_root="$("${here}/secrets-root.sh")" || refuse "cannot find the secrets directory"
expected="$(realpath -m "${secrets_root}")/deploy/test/${project}"
[[ "$(realpath -m "${secrets_dir}")" == "${expected}" ]] ||
  refuse "secrets directory '${secrets_dir}' is not ${expected}, the only one of project ${project}"
