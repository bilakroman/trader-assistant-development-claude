#!/usr/bin/env bash
# Runs several acceptance sets one after another (`make acceptance`, `make acceptance-all`): the lint of the acceptance
# code once, then run-set.sh for each set (each removes its own project), whatever the previous result. Prints a table
# of results and durations (docs/design-i4.md, "Running and stopping", rule 5) and writes it to
# tests/acceptance/.runs/durations.txt. Exit code non-zero when any set failed. SIGINT or SIGTERM stops after the
# current set (whose runner removes its project itself).
# Usage: run-sets.sh <set>...
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ACCEPTANCE_DIR="${ROOT}/tests/acceptance"
IMAGE="trader-assistant/acceptance:local"
TABLE="${ACCEPTANCE_DIR}/.runs/durations.txt"
STOPPED=""

(($# > 0)) || { echo "usage: run-sets.sh <set>..." >&2; exit 2; }
trap 'STOPPED=SIGINT' INT
trap 'STOPPED=SIGTERM' TERM

mkdir -p "${ACCEPTANCE_DIR}/.runs"
started="${SECONDS}"
# AC-I4-02: the images before the first set; each runner compares the images after its run with this list.
docker images --format '{{.Repository}}:{{.Tag}} {{.ID}}' | sort >"${ACCEPTANCE_DIR}/.runs/images-before.txt"
export ACCEPTANCE_IMAGES_BEFORE="${ACCEPTANCE_DIR}/.runs/images-before.txt"
echo "[run-sets] building and linting the acceptance image"
if ! docker build -q -t "${IMAGE}" "${ACCEPTANCE_DIR}" >"${ACCEPTANCE_DIR}/.runs/build.log" 2>&1 ||
  ! docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    -v "${ACCEPTANCE_DIR}:/acceptance:ro" -w /acceptance "${IMAGE}" sh /acceptance/lint.sh \
    >"${ACCEPTANCE_DIR}/.runs/lint.log" 2>&1; then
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
  ACCEPTANCE_LINT_DONE=1 "${ACCEPTANCE_DIR}/run-set.sh" "${set_name}"
  code=$?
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
