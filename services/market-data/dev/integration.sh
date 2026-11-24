#!/bin/sh
# Needs KAFKA_BOOTSTRAP and the compose network (make integration-market-data). Arguments go to `go test`.
set -eu
go test -race -tags integration -count=1 "$@" ./integration/...
