#!/bin/sh
# Builds the configuration directory in tmpfs: rabbitmq.conf plus the initial `admin` account whose password
# is read from its secret file (RABBITMQ_DEFAULT_PASS_FILE is deprecated). The account is created at the
# first start of an empty data volume; `guest` is therefore never created.
set -eu

CONF_DIR=/tmp/rabbitmq-conf

umask 077
mkdir -p "${CONF_DIR}"
cp /etc/rabbitmq/rabbitmq.conf "${CONF_DIR}/10-broker.conf"
cat >"${CONF_DIR}/20-admin.conf" <<CONF
default_user = admin
default_pass = $(cat /run/secrets/rabbitmq_admin_password)
CONF

export RABBITMQ_CONFIG_FILES="${CONF_DIR}"
exec docker-entrypoint.sh rabbitmq-server
