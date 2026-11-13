#!/usr/bin/env bash
# Creates the topics of contracts/streams.md. Idempotent: existing topics are kept,
# their retention is converged to the value below.
set -euo pipefail

BOOTSTRAP="${KAFKA_BOOTSTRAP:-kafka:9092}"
KAFKA_BIN="${KAFKA_BIN:-/opt/kafka/bin}"
REPLICATION_FACTOR=1
ONE_HOUR_MS=3600000

# name:partitions:retention_ms - keep in sync with contracts/streams.md
TOPICS=(
  "market.candles.v1:1:${ONE_HOUR_MS}"
  "strategy.events.v1:1:${ONE_HOUR_MS}"
)

for spec in "${TOPICS[@]}"; do
  IFS=: read -r name partitions retention_ms <<<"${spec}"
  echo "ensuring topic ${name} (partitions=${partitions}, retention.ms=${retention_ms})"
  "${KAFKA_BIN}/kafka-topics.sh" --bootstrap-server "${BOOTSTRAP}" --create --if-not-exists \
    --topic "${name}" --partitions "${partitions}" --replication-factor "${REPLICATION_FACTOR}" \
    --config "retention.ms=${retention_ms}"
  "${KAFKA_BIN}/kafka-configs.sh" --bootstrap-server "${BOOTSTRAP}" --alter \
    --entity-type topics --entity-name "${name}" --add-config "retention.ms=${retention_ms}"
done

echo "topics ready:"
"${KAFKA_BIN}/kafka-topics.sh" --bootstrap-server "${BOOTSTRAP}" --describe
