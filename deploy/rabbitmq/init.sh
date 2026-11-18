#!/bin/sh
# Applies the topology of contracts/commands.md through the management API. Idempotent.
# Passwords are read from files and sent in request bodies; curl's own credentials come from a
# config file in tmpfs, so no password appears in an argument list.
set -eu

API="${RABBITMQ_API:-http://rabbitmq:15672/api}"
VHOST=trader
SECRETS_DIR=/run/secrets
CURL_CONFIG=/tmp/curl.conf
ADMIN_TAG=administrator
# The topology of commands.md: configure, write and read patterns per account.
NONE_PATTERN=''

umask 077
printf 'user = "admin:%s"\n' "$(cat "${SECRETS_DIR}/rabbitmq_admin_password")" >"${CURL_CONFIG}"

call() {
  method="$1"; path="$2"; body="${3:-}"; ok_codes="${4:-201 204}"
  if [ -n "${body}" ]; then
    code=$(curl -s -o /dev/null -w '%{http_code}' -K "${CURL_CONFIG}" -X "${method}" \
      -H 'content-type: application/json' --data "${body}" "${API}${path}")
  else
    code=$(curl -s -o /dev/null -w '%{http_code}' -K "${CURL_CONFIG}" -X "${method}" "${API}${path}")
  fi
  case " ${ok_codes} " in
    *" ${code} "*) ;;
    *) echo "rabbitmq-init: ${method} ${path} returned ${code}" >&2; exit 1 ;;
  esac
}

put_user() {
  name="$1"; tags="$2"; secret="$3"
  call PUT "/users/${name}" "{\"password\":\"$(cat "${SECRETS_DIR}/${secret}")\",\"tags\":\"${tags}\"}"
}

put_permissions() {
  name="$1"; configure="$2"; write="$3"; read_pattern="$4"
  call PUT "/permissions/${VHOST}/${name}" \
    "{\"configure\":\"${configure}\",\"write\":\"${write}\",\"read\":\"${read_pattern}\"}"
}

echo "creating virtual host ${VHOST}"
call PUT "/vhosts/${VHOST}"

echo "creating accounts and permissions"
put_user strategy-management '' rabbitmq_strategy_management_password
put_permissions strategy-management "${NONE_PATTERN}" '^run\\.commands$' '^strategy-management\\.status$'
put_user strategy-execution '' rabbitmq_strategy_execution_password
put_permissions strategy-execution "${NONE_PATTERN}" '^run\\.status$' '^strategy-execution\\.commands$'
put_permissions admin '.*' '.*' '.*'

echo "declaring exchanges, queues and bindings"
call POST "/definitions/${VHOST}" "$(cat /definitions.json)"

echo "removing guest"
call DELETE /users/guest '' '204 404'

echo "rabbitmq topology ready"
