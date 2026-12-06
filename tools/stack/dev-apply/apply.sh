#!/bin/sh
# `make dev-apply SERVICE=<service>`: runs the apply script of the service's group (the language decides how a change
# reaches the running container; see deploy/dev/<service>.md). Usage: apply.sh <service>
# Input: DEV_COMPOSE and DEV_SRC_<SERVICE>, set by the make target.
set -eu

service="${1:?usage: apply.sh <service> (make dev-apply SERVICE=<service>)}"
here="$(dirname "$0")"

case "$service" in
  strategy-management | strategy-management-worker | strategy-outcomes | strategy-outcomes-worker) group=php ;;
  market-data) group=go ;;
  strategy-execution) group=python ;;
  gateway) group=node ;;
  web) group=web ;;
  *)
    echo "dev-apply: '$service' is not a service with an apply (strategy-management[-worker]," \
      "strategy-outcomes[-worker], market-data, strategy-execution, gateway, web)" >&2
    exit 2
    ;;
esac
exec "$here/$group.sh" "$service"
