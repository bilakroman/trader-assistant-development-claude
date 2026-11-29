#!/bin/sh
# `make ci-wait`: waits for the CI of a pull request in one command and prints only the result (D-065, D-071).
# Right after a push the run of the new head may not exist yet, and `gh pr checks --watch` would then find no checks
# and stop at once. So the script first waits until a run of the pull request's head commit (full SHA) exists, then
# watches that run. Both waits are shell loops with an exit condition; the agent that starts the script in the
# background makes no calls while it runs. No retry (D-069): a failed gh call stops the script with its error.
# Usage: ci-wait.sh [PR]   (default: the pull request of the current branch). On the pull request's branch it waits
# for the local HEAD, elsewhere for the head GitHub reports.
# Environment: CI_WAIT_INTERVAL (5, seconds between checks), CI_WAIT_START_TIMEOUT (600, seconds for the run to appear)
# Exit code: 0 all checks passed; 1 a check failed or no run appeared; 2 bad input; other: the gh error.
set -eu

interval="${CI_WAIT_INTERVAL:-5}"
start_timeout="${CI_WAIT_START_TIMEOUT:-600}"
for value in "${interval}" "${start_timeout}"; do
  case "${value}" in
    '' | *[!0-9]* | 0)
      echo "ci-wait: CI_WAIT_INTERVAL and CI_WAIT_START_TIMEOUT must be positive whole numbers of seconds" >&2
      exit 2
      ;;
  esac
done

pr="${1:-}"
if [ -z "${pr}" ]; then
  pr="$(gh pr view --json number --jq .number)"
fi
# Right after a push GitHub may still report the previous head of the pull request; on the pull request's own branch
# the local HEAD is the commit just pushed, so it is the one to wait for.
head_branch="$(gh pr view "${pr}" --json headRefName --jq .headRefName)"
if [ "$(git rev-parse --abbrev-ref HEAD 2> /dev/null || true)" = "${head_branch}" ]; then
  sha="$(git rev-parse HEAD)"
else
  sha="$(gh pr view "${pr}" --json headRefOid --jq .headRefOid)"
fi
echo "ci-wait: pull request ${pr}, commit ${sha}, checking every ${interval} s"

waited=0
while :; do
  run_id="$(gh run list --commit "${sha}" --limit 1 --json databaseId --jq '.[0].databaseId // empty')"
  if [ -n "${run_id}" ]; then
    break
  fi
  if [ "${waited}" -ge "${start_timeout}" ]; then
    echo "ci-wait: no CI run of ${sha} after ${start_timeout} s (is the commit pushed?)" >&2
    exit 1
  fi
  sleep "${interval}"
  waited=$((waited + interval))
done

echo "ci-wait: run ${run_id} found after ${waited} s, waiting for it to finish"

# The run is watched by its id: right after it is created, `gh pr checks` may not list it yet ("no checks reported").
# The watch redraws its view on stdout; only the result is printed, below.
status=0
gh run watch "${run_id}" --exit-status --interval "${interval}" > /dev/null || status=$?
gh run view "${run_id}" --json conclusion,url --jq '"ci-wait: run \(.conclusion): \(.url)"'
if [ "${status}" -eq 0 ]; then
  echo "ci-wait: pull request ${pr} passed"
  exit 0
fi
gh run view "${run_id}" --json jobs --jq '.jobs[] | select(.conclusion == "failure")
  | "ci-wait: failed job \(.name): \([.steps[] | select(.conclusion == "failure") | .name] | join(", "))"'
echo "ci-wait: pull request ${pr} failed (exit ${status})"
exit "${status}"
