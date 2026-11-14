#!/usr/bin/env bash
# Creates the topics of contracts/streams.md. Idempotent: existing topics are kept.
# One JVM start per topic keeps the 0.5 CPU init container fast.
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
done

echo "topics ready"
