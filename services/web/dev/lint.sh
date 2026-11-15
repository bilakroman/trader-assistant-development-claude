#!/bin/sh
set -eu
npx --no-install tsc --noEmit
npx --no-install eslint .
npx --no-install prettier --check .
