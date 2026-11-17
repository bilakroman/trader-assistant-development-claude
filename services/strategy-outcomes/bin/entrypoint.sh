#!/bin/sh
# Applies the migrations, then starts the HTTP server or the worker. Several instances may start at once:
# the migrator serialises them with a database lock.
set -eu
php /app/bin/console app:migrate
case "${1:-http}" in
  http) exec frankenphp run --config /etc/frankenphp/Caddyfile --adapter caddyfile ;;
  worker) exec php /app/bin/console app:worker ;;
  *) echo "unknown command: $1 (expected http or worker)" >&2; exit 64 ;;
esac
