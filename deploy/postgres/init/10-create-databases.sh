#!/bin/sh
# Creates one database and one login role per service. Runs once, when the data directory is empty.
# Passwords come from the secret files; they reach psql as a variable read from a file, never as an argument.
set -eu

SECRETS_DIR=/run/secrets

# role:database:secret file
SERVICES="
market_data:market_data:db_market_data_password
strategy_management:strategy_management:db_strategy_management_password
strategy_outcomes:strategy_outcomes:db_strategy_outcomes_password
"

for entry in ${SERVICES}; do
  role="${entry%%:*}"
  rest="${entry#*:}"
  database="${rest%%:*}"
  secret="${rest#*:}"
  echo "creating database ${database} for role ${role}"
  psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER}" --dbname postgres \
    -v role="${role}" -v database="${database}" <<SQL
\set password \`cat ${SECRETS_DIR}/${secret}\`
CREATE ROLE :"role" LOGIN PASSWORD :'password';
CREATE DATABASE :"database" OWNER :"role";
REVOKE CONNECT ON DATABASE :"database" FROM PUBLIC;
SQL
done
