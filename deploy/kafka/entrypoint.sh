#!/bin/bash
# Starts the broker. On the first start the data directory is formatted with the SCRAM credential of the
# super user `admin`, so that the broker can answer authenticated requests before kafka-init runs.
set -euo pipefail

KAFKA_BIN=/opt/kafka/bin
CONFIG=/tmp/server.properties
DATA_DIR=/var/lib/kafka/data
ADMIN_CLIENT_CONFIG=/tmp/admin-client.properties
CLUSTER_ID="${CLUSTER_ID:?CLUSTER_ID must be set}"

umask 077
cp /config/server.properties "${CONFIG}"
admin_password="$(cat /run/secrets/kafka_admin_password)"

if [[ ! -f "${DATA_DIR}/meta.properties" ]]; then
  echo "formatting ${DATA_DIR}"
  "${KAFKA_BIN}/kafka-storage.sh" format --ignore-formatted --cluster-id "${CLUSTER_ID}" --config "${CONFIG}" \
    --add-scram "SCRAM-SHA-512=[name=admin,password=${admin_password}]"
fi

cat >"${ADMIN_CLIENT_CONFIG}" <<PROPERTIES
security.protocol=SASL_PLAINTEXT
sasl.mechanism=SCRAM-SHA-512
sasl.jaas.config=org.apache.kafka.common.security.scram.ScramLoginModule required username="admin" password="${admin_password}";
PROPERTIES

exec "${KAFKA_BIN}/kafka-server-start.sh" "${CONFIG}"
