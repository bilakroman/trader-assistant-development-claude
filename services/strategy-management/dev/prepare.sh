#!/bin/sh
# Makes /work/vendor match composer.lock without network: the locked packages are baked into the image.
set -eu
cd /work
current="$(sha256sum composer.lock)"
if [ ! -f vendor/.lock.sha ] || [ "$(cat vendor/.lock.sha)" != "$current" ]; then
  rm -rf vendor
  tar -C /opt/app -cf - vendor | tar -xf - --no-same-owner
  composer dump-autoload --no-interaction --quiet
  printf '%s\n' "$current" > vendor/.lock.sha
fi
