#!/usr/bin/env bash
# Runs several acceptance sets one after another (`make acceptance`, `make acceptance-all`): the lint of the acceptance
# code once, then run-set.sh for each set (each removes its own project), whatever the previous result. Prints a table
# of results and durations (docs/design-i4.md, "Running and stopping", rule 5) and writes it to
# tests/acceptance/.runs/durations.txt. Exit code non-zero when any set failed. SIGINT or SIGTERM stops after the
# current set (whose runner removes its project itself). The journal of named blocks of the whole run (the build and
# the lint of the acceptance image, one block `set:<name>` per set) is tests/acceptance/.runs/journal-all.csv (JOURNAL.md).
# Usage: run-sets.sh <set>...
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ACCEPTANCE_DIR="${ROOT}/tests/acceptance"
IMAGE="trader-assistant/acceptance:local"
TABLE="${ACCEPTANCE_DIR}/.runs/durations.txt"
JOURNAL="${ACCEPTANCE_DIR}/.runs/journal-all.csv"
STOPPED=""
# shellcheck source=journal.sh
source "${ACCEPTANCE_DIR}/journal.sh"

(($# > 0)) || { echo "usage: run-sets.sh <set>..." >&2; exit 2; }
trap 'STOPPED=SIGINT' INT
trap 'STOPPED=SIGTERM' TERM

mkdir -p "${ACCEPTANCE_DIR}/.runs"
started="${SECONDS}"
rm -f "${JOURNAL}"
journal_init "${JOURNAL}" "$(date -u +%Y%m%dT%H%M%SZ)-all" all "${ACCEPTANCE_DIR}/.runs/journal-all.log"
# block_result CODE: the end result of a block of this script.
block_result() {
  if [[ -n "${STOPPED}" ]]; then
    echo interrupted
  elif (($1 == 0)); then
    echo ok
  else
    echo failed
  fi
}
# AC-I4-02: the images before the first set; each runner compares the images after its run with this list.
docker images --format '{{.Repository}}:{{.Tag}} {{.ID}}' | sort >"${ACCEPTANCE_DIR}/.runs/images-before.txt"
export ACCEPTANCE_IMAGES_BEFORE="${ACCEPTANCE_DIR}/.runs/images-before.txt"
echo "[run-sets] building and linting the acceptance image"
journal_begin image-build
docker build -q -t "${IMAGE}" "${ACCEPTANCE_DIR}" >"${ACCEPTANCE_DIR}/.runs/build.log" 2>&1
code=$?
journal_end image-build "$(block_result "${code}")"
if ((code == 0)); then
  journal_begin acceptance-lint
  docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    -v "${ACCEPTANCE_DIR}:/acceptance:ro" -w /acceptance "${IMAGE}" sh /acceptance/lint.sh \
    >"${ACCEPTANCE_DIR}/.runs/lint.log" 2>&1
  code=$?
  journal_end acceptance-lint "$(block_result "${code}")"
fi
if ((code != 0)); then
  tail -n 30 "${ACCEPTANCE_DIR}/.runs/build.log" "${ACCEPTANCE_DIR}/.runs/lint.log"
  exit 2
fi

failed=0
rows=()
for set_name in "$@"; do
  if [[ -n "${STOPPED}" ]]; then
    rows+=("${set_name}|not run (${STOPPED})|-")
    failed=1
    continue
  fi
  journal_begin "set:${set_name}"
  ACCEPTANCE_LINT_DONE=1 "${ACCEPTANCE_DIR}/run-set.sh" "${set_name}"
  code=$?
  journal_end "set:${set_name}" "$(block_result "${code}")"
  summary="${ACCEPTANCE_DIR}/.runs/${set_name}/summary.txt"
  duration="$(sed -n 's/^duration: \([^(]*\) (.*/\1/p' "${summary}" 2>/dev/null)"
  result="$(sed -n 's/^result: //p' "${summary}" 2>/dev/null)"
  rows+=("${set_name}|${result:-FAIL (exit ${code})}|${duration:-n/a}")
  ((code == 0)) || failed=1
done

total=$((SECONDS - started))
{
  printf '%-22s %-40s %s\n' "set" "result" "duration"
  for row in "${rows[@]}"; do
    IFS='|' read -r name result duration <<<"${row}"
    printf '%-22s %-40s %s\n' "${name}" "${result}" "${duration}"
  done
  printf 'total: %d min %d s\n' $((total / 60)) $((total % 60))
} | tee "${TABLE}"
exit "${failed}"
