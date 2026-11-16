#!/bin/sh
# An authenticated metadata request against the internal listener; the client JVM gets a small heap
# so the check does not push the container over its memory limit.
KAFKA_HEAP_OPTS='-Xmx48m -Xms16m' exec /opt/kafka/bin/kafka-broker-api-versions.sh \
  --bootstrap-server localhost:9092 --command-config /tmp/admin-client.properties >/dev/null 2>&1
