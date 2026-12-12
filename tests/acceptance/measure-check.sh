#!/usr/bin/env bash
# AC-I2-15 at the iteration gate (`make acceptance-measure`): "`make measure` after 10 minutes with an active run: every
# container has the limits of design.md; none exceeds its memory limit; the table is saved".
#
# The stack of PROJECT is only read: the latest run (GET inside strategy-management, the internal API), `make measure`
# (docker stats) and `docker inspect`. The facts are then judged by tests/acceptance/gate/test_measure.py in the
# acceptance image without network (acceptance/measurecheck.py). Start a run at least 10 minutes before.
# Environment (set by `make acceptance-measure`): PROJECT, COMPOSE (the Compose command line of the Makefile).
# Output: tests/acceptance/.runs/measure/measure.md (the table to save in reports/i<n>-resources.md) and facts/.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT="${ROOT}/tests/acceptance/.runs/measure"
FACTS="${OUT}/facts"
ACCEPTANCE_IMAGE="trader-assistant/acceptance:local"
LATEST_RUN_URL="http://127.0.0.1:8080/api/v1/runs/latest"
EXIT_USAGE=2

: "${PROJECT:?PROJECT must name the Compose project}"
: "${COMPOSE:?COMPOSE must hold the Compose command line}"
cd "${ROOT}" || exit "${EXIT_USAGE}"
rm -rf "${OUT}"
mkdir -p "${FACTS}"

management="$(${COMPOSE} ps -q strategy-management)"
if [[ -z "${management}" ]]; then
  echo "strategy-management of ${PROJECT} is not running" >&2
  exit "${EXIT_USAGE}"
fi
if ! docker exec "${management}" wget -q -O - "${LATEST_RUN_URL}" >"${FACTS}/run-latest.json"; then
  echo "cannot read the latest run of ${PROJECT}" >&2
  exit "${EXIT_USAGE}"
fi
date +%s%3N >"${FACTS}/measure-started-epoch-ms.txt"
make -C "${ROOT}" --no-print-directory measure "PROJECT=${PROJECT}" >"${FACTS}/measure.md" 2>"${FACTS}/measure.err"
echo "$?" >"${FACTS}/measure.exit"
mapfile -t containers < <(${COMPOSE} ps -a -q)
docker inspect --format '{{json .}}' "${containers[@]}" >"${FACTS}/inspect.json"
cp "${FACTS}/measure.md" "${OUT}/measure.md"
cat "${OUT}/measure.md"

# The container gets an empty directory in place of the secrets/ of the working copy (NC-I8-02).
mask=()
[[ ! -d "${ROOT}/secrets" ]] || mask=(--tmpfs /repo/secrets)
docker run --rm --network none --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
  -e "MEASURE_FACTS_DIR=/repo/tests/acceptance/.runs/measure/facts" -v "${ROOT}:/repo:ro" "${mask[@]}" -w /repo/tests/acceptance \
  "${ACCEPTANCE_IMAGE}" python -m pytest -p no:cacheprovider --confcutdir=gate -o addopts= -q gate
code=$?
echo "AC-I2-15: $([[ ${code} -eq 0 ]] && echo PASS || echo FAIL); table: ${OUT}/measure.md"
exit "${code}"
