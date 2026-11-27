#!/bin/sh
# `make ci-cache-report` and `make ci-cache-clean` (design-i4 "CI builds", rule 7). Reads the repository's GitHub Actions
# caches through `gh` on the host; the report and the selection run in a container without network or token
# (python -m ci_cache). `clean` lists the entries to delete and deletes nothing; with CONFIRM=1 it deletes exactly the
# entries it listed. No retry (D-069): a failed call stops the command with its error.
# Usage: ci-cache.sh report|clean
# Environment: CI_CACHE_IMAGE (required, a Python image), CI_CACHE_FORMAT (text|github), CI_CACHE_MAX_AGE_DAYS (3),
# SCOPE (one cache scope), CONFIRM (1 deletes).
set -eu

command="${1:?usage: ci-cache.sh report|clean}"
: "${CI_CACHE_IMAGE:?CI_CACHE_IMAGE must name the Python image}"
tool_dir="$(cd "$(dirname "$0")" && pwd)"
repo='repos/{owner}/{repo}'
answers="$(mktemp -d)"
cleanup() {
  rm -f "${answers}/usage.json" "${answers}/caches.jsonl" "${answers}/closed-pulls.jsonl" "${answers}/selected.tsv"
  rmdir "${answers}"
}
trap cleanup EXIT

run_tool() {
  docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    -v "${tool_dir}:/app:ro" -v "${answers}:/answers" -w /app "${CI_CACHE_IMAGE}" python -m ci_cache "$@"
}

gh api "${repo}/actions/cache/usage" > "${answers}/usage.json"
gh api --paginate "${repo}/actions/caches?per_page=100" --jq '.actions_caches[]' > "${answers}/caches.jsonl"

case "${command}" in
  report)
    run_tool report --answers /answers --format "${CI_CACHE_FORMAT:-text}"
    ;;
  clean)
    gh api --paginate "${repo}/pulls?state=closed&per_page=100" --jq '.[] | {number, state}' \
      > "${answers}/closed-pulls.jsonl"
    # shellcheck disable=SC2086
    run_tool clean --answers /answers --max-age-days "${CI_CACHE_MAX_AGE_DAYS:-3}" ${SCOPE:+--scope "${SCOPE}"} \
      --selected-file /answers/selected.tsv
    if [ "${CONFIRM:-}" != 1 ]; then
      echo "Dry run: nothing deleted. CONFIRM=1 deletes exactly the entries listed above."
      exit 0
    fi
    tab="$(printf '\t')"
    while IFS="${tab}" read -r id key; do
      gh api --method DELETE "${repo}/actions/caches/${id}" > /dev/null
      echo "deleted ${id} ${key}"
    done < "${answers}/selected.tsv"
    ;;
  *)
    echo "usage: ci-cache.sh report|clean" >&2
    exit 2
    ;;
esac
