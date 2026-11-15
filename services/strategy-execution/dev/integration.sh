#!/bin/sh
# Needs KAFKA_BOOTSTRAP and the compose network (make integration-strategy-execution).
set -eu
python -m pytest -q -m integration
