#!/bin/sh
# Domain code is technology-free; application code does not import adapters, entrypoints or technology libraries.
# tools/check-boundaries understands Go, Python and TypeScript only, so the PHP rules are checked here.
set -eu
bad="$(grep -rnE '^use ' src/Domain | grep -vE 'use (StrategyManagement\\Domain\\[A-Za-z]+|[A-Za-z]+);' || true)"
if [ -n "$bad" ]; then
  echo "domain imports outside its own namespace and PHP's core:" >&2
  echo "$bad" >&2
  exit 1
fi
echo "domain isolation: ok"
bad="$(grep -rnE '^use StrategyManagement\\(Adapters|Entrypoints)\\' src/Domain src/Application || true)"
if [ -n "$bad" ]; then
  echo "domain or application imports an outer layer:" >&2
  echo "$bad" >&2
  exit 1
fi
bad="$(grep -rnE '^use (Doctrine|Symfony|Monolog|Prometheus|RdKafka|AMQP)\\' src/Domain src/Application || true)"
if [ -n "$bad" ]; then
  echo "domain or application imports a framework or client library:" >&2
  echo "$bad" >&2
  exit 1
fi
echo "layer rules: ok"
