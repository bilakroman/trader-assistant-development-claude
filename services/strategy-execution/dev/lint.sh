#!/bin/sh
set -eu
ruff format --check .
ruff check .
mypy --strict .
