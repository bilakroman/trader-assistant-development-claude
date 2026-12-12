#!/usr/bin/env bash
# Removes every Compose project `ta-test` or `ta-test-<name>` (also the sets' `ta-test-<set>`): containers, networks and
# volumes, found by their Compose project label, and the throwaway secrets of those projects. Never touches any other
# project.
# Usage: clean-test.sh   (the secrets are secrets/deploy/test/<project> of the main working copy)
set -uo pipefail

readonly TEST_PROJECT_PATTERN='^ta-test(-[a-z0-9]+)*$'
readonly PROJECT_LABEL="com.docker.compose.project"

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
secrets_root="$("${here}/secrets-root.sh")" || exit 1

test_projects() {
  {
    docker ps -a --format "{{.Label \"${PROJECT_LABEL}\"}}"
    docker network ls --format "{{.Label \"${PROJECT_LABEL}\"}}"
    docker volume ls --format "{{.Label \"${PROJECT_LABEL}\"}}"
  } | grep -E "${TEST_PROJECT_PATTERN}" | sort -u
}

status=0
for project in $(test_projects); do
  echo "removing project ${project}"
  filter="label=${PROJECT_LABEL}=${project}"
  mapfile -t containers < <(docker ps -a -q --filter "${filter}")
  mapfile -t networks < <(docker network ls -q --filter "${filter}")
  mapfile -t volumes < <(docker volume ls -q --filter "${filter}")
  [[ ${#containers[@]} -eq 0 ]] || docker rm -f -v "${containers[@]}" >/dev/null || status=1
  [[ ${#networks[@]} -eq 0 ]] || docker network rm "${networks[@]}" >/dev/null || status=1
  [[ ${#volumes[@]} -eq 0 ]] || docker volume rm "${volumes[@]}" >/dev/null || status=1
  rm -rf -- "${secrets_root:?}/deploy/test/${project}"
done
exit "${status}"
