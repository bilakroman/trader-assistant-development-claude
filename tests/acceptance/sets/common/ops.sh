# Host operations of every set (tests/acceptance/run-set.sh sources this file after the set's own ops.sh).
# collect-service-facts: one fact document per container of the project, facts/service-<service>.json, and the list of
# the set's own services (SET_SERVICES without the stubs) in facts/service-list.txt (AC-I2-14, AC-I6-13).
collect_service_facts() {
  local id service name
  : >"${FACTS}/service-list.txt.new"
  for name in ${SET_SERVICES}; do
    [[ "${name}" == stub-* ]] || echo "${name}" >>"${FACTS}/service-list.txt.new"
  done
  mv "${FACTS}/service-list.txt.new" "${FACTS}/service-list.txt"
  for id in $(docker ps -a -q --filter "label=${PROJECT_LABEL}=${PROJECT}"); do
    service="$(docker inspect -f "{{index .Config.Labels \"${SERVICE_LABEL}\"}}" "${id}")" || return 1
    docker inspect "${id}" >"${FACTS}/service-${service}.inspect.tmp" || return 1
    docker top "${id}" -eo uid,pid,comm >"${FACTS}/service-${service}.top.tmp" 2>/dev/null || : >"${FACTS}/service-${service}.top.tmp"
    docker image inspect "$(docker inspect -f '{{.Image}}' "${id}")" >"${FACTS}/service-${service}.image.tmp" || return 1
    docker history --no-trunc --format '{{.CreatedBy}}' "$(docker inspect -f '{{.Image}}' "${id}")" \
      >"${FACTS}/service-${service}.history.tmp" || return 1
    python3 - "${service}" "${FACTS}" <<'PYTHON' || return 1
import json
import os
import sys

service, facts = sys.argv[1], sys.argv[2]
parts = {}
for part in ("inspect", "top", "image", "history"):
    path = os.path.join(facts, f"service-{service}.{part}.tmp")
    with open(path, encoding="utf-8") as handle:
        parts[part] = handle.read()
    os.remove(path)
document = {
    "service": service,
    "inspect": json.loads(parts["inspect"])[0],
    "top": parts["top"],
    "image": json.loads(parts["image"])[0],
    "history": parts["history"],
}
target = os.path.join(facts, f"service-{service}.json")
with open(target + ".new", "w", encoding="utf-8") as handle:
    json.dump(document, handle)
os.replace(target + ".new", target)
PYTHON
  done
}
SET_OPS[collect-service-facts]="collect_service_facts"
