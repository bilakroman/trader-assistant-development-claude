#!/bin/sh
# Unit tests only (integration tests carry a build tag); no broker needed.
set -eu
go test -race ./...
