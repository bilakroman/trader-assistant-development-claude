#!/bin/sh
# Unit tests only; they need neither the database nor the broker.
set -eu
sh dev/prepare.sh
vendor/bin/phpunit --configuration=phpunit.dist.xml --testsuite=unit
