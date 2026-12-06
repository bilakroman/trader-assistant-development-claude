#!/bin/sh
# The first step of `make dev-up`: gateway and web run the build of the working copy (`dist/`, mounted with
# create_host_path: false), so that build is made before Compose starts them. Usage: prebuild.sh <started service>...
# (the services that `up` will start, dependencies included). Input: as node.sh and web.sh.
set -eu

here="$(dirname "$0")"
for service in "$@"; do
  case "$service" in
    gateway) "$here/node.sh" gateway ;;
    web) "$here/web.sh" web ;;
  esac
done
