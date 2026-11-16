#!/bin/sh
# Builds the ACL file in tmpfs from the secret files and starts Redis: the default user is disabled,
# `admin` has all rights, `gateway` only the session keys. No persistence (sessions are lost on restart by design).
set -eu

SECRETS_DIR=/run/secrets
ACL_FILE=/tmp/users.acl
SESSION_KEY_PATTERN='session:*'

digest() {
  printf '%s' "$(cat "${SECRETS_DIR}/$1")" | sha256sum | cut -d' ' -f1
}

umask 077
cat >"${ACL_FILE}" <<ACL
user default off
user admin on #$(digest redis_admin_password) ~* &* +@all
user gateway on #$(digest redis_gateway_password) ~${SESSION_KEY_PATTERN} +@read +@write +@connection -@dangerous
ACL

exec redis-server --aclfile "${ACL_FILE}" --maxmemory 32mb --maxmemory-policy noeviction \
  --save "" --appendonly no --bind 0.0.0.0 --protected-mode no
