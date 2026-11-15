#!/bin/sh
# Unit tests only; no broker needed. No tests yet is not an error.
set -eu
npx --no-install jest --config jest.config.mjs --passWithNoTests
