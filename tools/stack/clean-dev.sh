#!/usr/bin/env bash
# Removes the dev project ta-dev: its containers, networks and volumes (found by the Compose project label) and its
# secrets directory (docs/design-i6.md, TD-6 (a) item 5). Lists what it would remove; removes only with CONFIRM=1,
# otherwise exits 1. Each object is checked again by its label right before it is removed: never another project.
# Usage: CONFIRM=1 clean-dev.sh PROJECT SECRETS_DIR [REQUESTED_PROJECT...]
set -uo pipefail

readonly PROJECT_LABEL="com.docker.compose.project"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

"${here}/dev-guard.sh" "$@" || exit 1
project="$1"
secrets_dir="$2"
filter="label=${PROJECT_LABEL}=${project}"

# $1: name of the array to fill; the rest: the docker command that lists one name per line.
collect() {
  local -n into="$1"
  local listing
  shift
  listing="$(docker "$@")" || { echo "dev-clean: cannot list: docker $*" >&2; exit 1; }
  into=()
  [[ -z "${listing}" ]] || mapfile -t into <<<"${listing}"
}

collect containers ps -a --filter "${filter}" --format '{{.Names}}'
collect networks network ls --filter "${filter}" --format '{{.Name}}'
collect volumes volume ls --filter "${filter}" --format '{{.Name}}'

echo "dev-clean of project ${project}:"
echo "  containers: ${containers[*]:-none}"
echo "  networks:   ${networks[*]:-none}"
echo "  volumes:    ${volumes[*]:-none}"
if [[ -d "${secrets_dir}" ]]; then echo "  secrets:    ${secrets_dir}"; else echo "  secrets:    none"; fi

if [[ "${CONFIRM:-}" != "1" ]]; then
  echo "nothing removed: run 'make dev-clean CONFIRM=1' to remove the objects listed above" >&2
  exit 1
fi

status=0
# $1: kind (container|network|volume), $2: the inspect template of the project label, $3: name.
remove() {
  local kind="$1" template="$2" name="$3" owner
  owner="$(docker "${kind}" inspect -f "${template}" "${name}" 2>/dev/null)"
  if [[ "${owner}" != "${project}" ]]; then
    echo "kept ${kind} ${name}: its project label is '${owner}', not '${project}'" >&2
    status=1
    return
  fi
  case "${kind}" in
    container) docker container rm -f -v "${name}" >/dev/null || status=1 ;;
    *) docker "${kind}" rm "${name}" >/dev/null || status=1 ;;
  esac
}

for name in "${containers[@]}"; do remove container "{{index .Config.Labels \"${PROJECT_LABEL}\"}}" "${name}"; done
for name in "${networks[@]}"; do remove network "{{index .Labels \"${PROJECT_LABEL}\"}}" "${name}"; done
for name in "${volumes[@]}"; do remove volume "{{index .Labels \"${PROJECT_LABEL}\"}}" "${name}"; done
rm -rf -- "${secrets_dir:?}" || status=1
echo "dev-clean: removed what is listed above (exit ${status})"
exit "${status}"
