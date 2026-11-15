#!/bin/sh
# Unit tests only; they must not need a broker. Exit code 5 means "no tests collected yet".
set -u
python -m pytest -q -m "not integration"
code=$?
if [ "$code" -eq 5 ]; then echo "no unit tests yet"; exit 0; fi
exit "$code"
