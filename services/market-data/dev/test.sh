#!/bin/sh
# Unit tests only (integration tests carry a build tag); no broker needed.
# `go test` fails when no package matches, which is the case until T-I1-02 adds code.
set -eu
if [ -z "$(go list ./... 2>/dev/null)" ]; then
  echo "no Go packages yet: nothing to do"
  exit 0
fi
go test -race ./...
