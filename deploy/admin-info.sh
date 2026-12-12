#!/usr/bin/env bash
# Prints the administrator endpoints of docs/design.md ("Administrator access to infrastructure").
# Never prints a password: only the path of the file that holds it.
set -euo pipefail

SECRETS_DIR="${SECRETS_DIR:-$("$(dirname "${BASH_SOURCE[0]}")/../tools/stack/secrets-root.sh")/deploy/prod}"
FORMAT='%-12s %-34s %-8s %s\n'

printf "${FORMAT}" COMPONENT ENDPOINT USER PASSWORD_FILE
row() { printf "${FORMAT}" "$1" "$2" "$3" "${SECRETS_DIR}/$4"; }

row Grafana "http://127.0.0.1:3000" admin grafana_admin_password
row RabbitMQ "http://127.0.0.1:15672" admin rabbitmq_admin_password
row Prometheus "http://127.0.0.1:9090" admin prometheus_admin_password
row "Kafka UI" "http://127.0.0.1:8081 (profile)" admin kafka_ui_admin_password
row PostgreSQL "127.0.0.1:5432" admin postgres_admin_password
row Redis "127.0.0.1:6379" admin redis_admin_password
row Kafka "127.0.0.1:9094 SASL SCRAM-512" admin kafka_admin_password
echo
echo "Kafka UI is started by 'make admin-tools-up' and stopped by 'make admin-tools-down'."
