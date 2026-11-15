#!/bin/sh
# Format check, lint and strict type check of the acceptance tests. Runs in the acceptance image.
set -eu
cd /acceptance
ruff format --check --cache-dir /tmp/ruff .
ruff check --cache-dir /tmp/ruff .
mypy --cache-dir /tmp/mypy acceptance checks conftest.py
