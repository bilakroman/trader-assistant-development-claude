#!/bin/sh
# Needs the compose network and the secret files at /run/secrets (make integration-strategy-management).
set -eu
sh dev/prepare.sh
vendor/bin/phpunit --configuration=phpunit.dist.xml --testsuite=integration
