#!/bin/sh
set -eu
sh dev/prepare.sh
echo "-- php-cs-fixer"
vendor/bin/php-cs-fixer fix --dry-run --diff --config=.php-cs-fixer.dist.php
echo "-- phpstan"
vendor/bin/phpstan analyse --no-progress --memory-limit=512M --configuration=phpstan.dist.neon
echo "-- domain isolation"
sh dev/check-domain.sh
