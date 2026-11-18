#!/bin/sh
# Needs KAFKA_BOOTSTRAP and the compose network (make integration-strategy-execution).
set -eu
if [ -n "${OUTAGE_PHASE:-}" ]; then
  exec python -m pytest -q -m integration tests/integration/test_broker_outage.py
fi
python -m pytest -q -m integration
