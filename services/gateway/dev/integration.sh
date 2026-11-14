#!/bin/sh
# Needs KAFKA_BOOTSTRAP and the compose network (make integration-gateway).
set -eu
npx --no-install jest --config jest.integration.config.mjs
