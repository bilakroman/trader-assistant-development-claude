#!/bin/sh
set -eu
unformatted="$(gofmt -l .)"
if [ -n "${unformatted}" ]; then
  echo "gofmt: these files need formatting:" >&2
  echo "${unformatted}" >&2
  exit 1
fi
go vet -tags integration ./...
golangci-lint run ./...
