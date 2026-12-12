#!/usr/bin/env bash
# Negative access checks of iteration 2 against the running stack: what an account must NOT be able to do.
# Run `make up` first. Passwords are read from SECRETS_DIR (default: secrets/deploy/prod) and travel only through
# environment variables of docker exec / mounted files, never through an argument list.
set -uo pipefail

PROJECT="${PROJECT:-trader-assistant}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SECRETS_DIR="$(realpath -m "${SECRETS_DIR:-$("${ROOT}/tools/stack/secrets-root.sh")/deploy/prod}")"
NETWORK="${PROJECT}_backend"
KAFKA_IMAGE="${KAFKA_IMAGE:-apache/kafka:4.0.0}"
CLIENT_TIMEOUT_S=60
EVENTS_TOPIC=strategy.events.v1
failures=0

container() { docker ps --filter "label=com.docker.compose.project=${PROJECT}" --filter "label=com.docker.compose.service=$1" --format '{{.Names}}' | head -n1; }

report() { # $1 name, $2 0 when the check holds
  if [[ "$2" -eq 0 ]]; then echo "PASS  $1"; else echo "FAIL  $1"; failures=$((failures + 1)); fi
}

# Runs a Kafka CLI in a throwaway container with one account; $1 account (secret suffix), $2 account name, rest: command.
kafka_client() {
  local secret="$1" account="$2"; shift 2
  docker run --rm -i --network "${NETWORK}" --user 1000:1000 -e KAFKA_HEAP_OPTS='-Xms16m -Xmx64m' \
    -e KAFKA_ACCOUNT="${account}" -v "${SECRETS_DIR}/kafka_${secret}_password:/secret:ro" \
    --entrypoint /bin/bash "${KAFKA_IMAGE}" -c '
      printf "security.protocol=SASL_PLAINTEXT\nsasl.mechanism=SCRAM-SHA-512\nrequest.timeout.ms=8000\ndelivery.timeout.ms=15000\nmax.block.ms=15000\nsasl.jaas.config=org.apache.kafka.common.security.scram.ScramLoginModule required username=\"%s\" password=\"%s\";\n" "${KAFKA_ACCOUNT}" "$(cat /secret)" >/tmp/client.properties
      exec timeout '"${CLIENT_TIMEOUT_S}"' "$@"' _ "$@"
}

check_database_isolation() {
  local postgres own other output
  postgres="$(container postgres)"
  for pair in "market_data:strategy_outcomes" "strategy_outcomes:market_data" "strategy_management:market_data"; do
    own="${pair%%:*}"; other="${pair##*:}"
    PGPASSWORD="$(cat "${SECRETS_DIR}/db_${own}_password")" docker exec -e PGPASSWORD "${postgres}" \
      psql -h 127.0.0.1 -U "${own}" -d "${own}" -tAc 'select 1' >/dev/null 2>&1
    report "account ${own} can open its own database" $?
    output="$(PGPASSWORD="$(cat "${SECRETS_DIR}/db_${own}_password")" docker exec -e PGPASSWORD "${postgres}" \
      psql -h 127.0.0.1 -U "${own}" -d "${other}" -tAc 'select 1' 2>&1)"
    [[ "${output}" == *"permission denied"* ]]
    report "account ${own} cannot connect to database ${other}" $?
  done
  PGPASSWORD="wrong-password" docker exec -e PGPASSWORD "${postgres}" psql -h 127.0.0.1 -U admin -d postgres -tAc 'select 1' >/dev/null 2>&1
  [[ $? -ne 0 ]]
  report "admin with a wrong password is refused by postgres" $?
}

check_kafka() {
  local output
  output="$(echo probe | kafka_client market_data market-data /opt/kafka/bin/kafka-console-producer.sh \
    --bootstrap-server kafka:9092 --topic "${EVENTS_TOPIC}" --producer.config /tmp/client.properties 2>&1)"
  [[ "${output}" == *"TopicAuthorizationException"* || "${output}" == *"not authorized"* || "${output}" == *"Not authorized"* ]]
  report "market-data cannot produce to ${EVENTS_TOPIC}" $?

  output="$(kafka_client strategy_outcomes strategy-outcomes /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 --command-config /tmp/client.properties --create --topic forbidden.topic 2>&1)"
  [[ "${output}" == *"TopicAuthorizationException"* || "${output}" == *"Authorization failed"* || "${output}" == *"not authorized"* ]]
  report "an application account cannot create topics" $?

  output="$(kafka_client strategy_outcomes wrong-user /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:9092 --command-config /tmp/client.properties --list 2>&1)"
  [[ "${output}" == *"Authentication failed"* || "${output}" == *"AuthenticationException"* ]]
  report "a wrong SCRAM user is refused" $?

  output="$(docker run --rm --network "${NETWORK}" --user 1000:1000 -e KAFKA_HEAP_OPTS='-Xms16m -Xmx64m' --entrypoint /bin/bash "${KAFKA_IMAGE}" -c \
    'printf "request.timeout.ms=8000\ndefault.api.timeout.ms=15000\n" >/tmp/c.properties; timeout 60 /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --command-config /tmp/c.properties --list' 2>&1)"
  [[ $? -ne 0 || "${output}" != *"${EVENTS_TOPIC}"* ]]
  report "an unauthenticated Kafka client is refused" $?
}

check_rabbitmq() {
  local rabbitmq users
  rabbitmq="$(container rabbitmq)"
  users="$(docker exec "${rabbitmq}" rabbitmqctl -q list_users 2>&1)"
  [[ "${users}" != *guest* && "${users}" == *admin* ]]
  report "RabbitMQ has no guest account" $?
  docker exec "${rabbitmq}" rabbitmqctl -q authenticate_user guest guest >/dev/null 2>&1
  [[ $? -ne 0 ]]
  report "guest cannot log in to RabbitMQ" $?
}

check_redis() {
  local redis output
  redis="$(container redis)"
  output="$(docker exec "${redis}" redis-cli ping 2>&1)"
  [[ "${output}" == *NOAUTH* || "${output}" == *"Authentication required"* ]]
  report "an unauthenticated Redis client is refused" $?
  output="$(REDISCLI_AUTH="$(cat "${SECRETS_DIR}/redis_gateway_password")" docker exec -e REDISCLI_AUTH "${redis}" \
    redis-cli --user gateway set other:key 1 2>&1)"
  [[ "${output}" == *NOPERM* ]]
  report "the gateway account cannot touch keys outside session:*" $?
}

POSTGRES_IMAGE="${POSTGRES_IMAGE:-postgres:17.11-alpine}"
REDIS_IMAGE="${REDIS_IMAGE:-redis:7.4.12-alpine}"
CURL_IMAGE="${CURL_IMAGE:-curlimages/curl:8.11.1}"

# Runs a client container in the host network namespace: it reaches exactly what a program on the laptop reaches.
host_client() { docker run --rm -i --network host --user 1000:1000 "$@"; }

# HTTP status of GET $1 with the account `admin` and the password file $2 (no password when $2 is empty).
http_status() {
  local url="$1" password_file="$2"
  if [[ -n "${password_file}" ]]; then
    printf 'user = "admin:%s"\n' "$(cat "${SECRETS_DIR}/${password_file}")" | host_client "${CURL_IMAGE}" -s -o /dev/null -w '%{http_code}' -K - "${url}"
  else
    host_client "${CURL_IMAGE}" -s -o /dev/null -w '%{http_code}' "${url}"
  fi
}

check_admin_access() {
  local output
  output="$(PGPASSWORD="$(cat "${SECRETS_DIR}/postgres_admin_password")" host_client -e PGPASSWORD "${POSTGRES_IMAGE}" \
    psql -h 127.0.0.1 -U admin -d postgres -tAc 'select datname from pg_database' 2>&1)"
  [[ "${output}" == *market_data* && "${output}" == *strategy_outcomes* ]]
  report "admin lists the databases through 127.0.0.1:5432" $?
  output="$(host_client -e PGPASSWORD= "${POSTGRES_IMAGE}" psql -w -h 127.0.0.1 -U admin -d postgres -tAc 'select 1' 2>&1)"
  [[ "${output}" == *"password"* ]]
  report "PostgreSQL on 127.0.0.1 refuses admin without the password" $?

  output="$(REDISCLI_AUTH="$(cat "${SECRETS_DIR}/redis_admin_password")" host_client -e REDISCLI_AUTH "${REDIS_IMAGE}" \
    redis-cli -h 127.0.0.1 --user admin ping 2>&1)"
  [[ "${output}" == *PONG* ]]
  report "redis-cli answers for admin on 127.0.0.1:6379" $?
  output="$(host_client "${REDIS_IMAGE}" redis-cli -h 127.0.0.1 --user admin --pass wrong ping 2>&1)"
  [[ "${output}" != *PONG* ]]
  report "Redis on 127.0.0.1 refuses admin without the password" $?

  [[ "$(http_status http://127.0.0.1:15672/api/overview rabbitmq_admin_password)" == 200 ]]
  report "the RabbitMQ management API opens for admin" $?
  [[ "$(http_status http://127.0.0.1:15672/api/overview '')" == 401 ]]
  report "the RabbitMQ management API refuses a request without the password" $?

  output="$(host_client --entrypoint /bin/bash -e KAFKA_HEAP_OPTS='-Xms16m -Xmx64m' -v "${SECRETS_DIR}/kafka_admin_password:/secret:ro" "${KAFKA_IMAGE}" -c '
    printf "security.protocol=SASL_PLAINTEXT\nsasl.mechanism=SCRAM-SHA-512\nrequest.timeout.ms=8000\ndefault.api.timeout.ms=15000\nsasl.jaas.config=org.apache.kafka.common.security.scram.ScramLoginModule required username=\"admin\" password=\"%s\";\n" "$(cat /secret)" >/tmp/c.properties
    timeout 60 /opt/kafka/bin/kafka-topics.sh --bootstrap-server 127.0.0.1:9094 --command-config /tmp/c.properties --list' 2>&1)"
  [[ "${output}" == *"${EVENTS_TOPIC}"* ]]
  report "a SCRAM client lists the topics through 127.0.0.1:9094" $?
  output="$(host_client --entrypoint /bin/bash -e KAFKA_HEAP_OPTS='-Xms16m -Xmx64m' "${KAFKA_IMAGE}" -c '
    printf "request.timeout.ms=8000\ndefault.api.timeout.ms=15000\n" >/tmp/c.properties
    timeout 60 /opt/kafka/bin/kafka-topics.sh --bootstrap-server 127.0.0.1:9094 --command-config /tmp/c.properties --list' 2>&1)"
  [[ "${output}" != *"${EVENTS_TOPIC}"* ]]
  report "Kafka on 127.0.0.1:9094 refuses a client without credentials" $?
}

# Kafka UI is an optional profile: checked only while it runs. Its login form posts to /login and answers
# with a redirect: to / when the password is right, to /login?error when it is not.
kafka_ui_login_location() {
  local password="$1"
  printf 'data-urlencode = "username=admin"\ndata-urlencode = "password=%s"\n' "${password}" \
    | host_client "${CURL_IMAGE}" -s -i -K - http://127.0.0.1:8081/login | tr -d '\r' | awk 'tolower($1) == "location:" {print $2}'
}

check_kafka_ui() {
  [[ -n "$(container kafka-ui)" ]] || { echo "SKIP  Kafka UI is not running (make admin-tools-up)"; return; }
  [[ "$(host_client "${CURL_IMAGE}" -s -o /dev/null -w '%{redirect_url}' http://127.0.0.1:8081/api/clusters)" == */login ]]
  report "Kafka UI sends a request without a login to the login page" $?
  [[ "$(kafka_ui_login_location "$(cat "${SECRETS_DIR}/kafka_ui_admin_password")")" == "/" ]]
  report "Kafka UI logs admin in with the password" $?
  [[ "$(kafka_ui_login_location wrong-password)" == */login?error ]]
  report "Kafka UI refuses admin with a wrong password" $?
}

check_database_isolation
check_admin_access
check_kafka_ui
check_kafka
check_rabbitmq
check_redis

if [[ "${failures}" -ne 0 ]]; then echo "infra-check: ${failures} check(s) failed" >&2; exit 1; fi
echo "infra-check: all checks passed"
