#!/usr/bin/env python3
"""Validates the contract set itself.

Checks:
- every schema in schemas/ is a valid JSON Schema (draft 2020-12);
- every OpenAPI document in openapi/ is valid;
- every file in examples/ validates against its schema, and every file whose
  name starts with "invalid." is rejected by its schema.

The schema for an example is taken from the file name:
  [invalid.]<schema-name>.<case>.json  ->  schemas/<schema-name>.schema.json

Requirements: jsonschema>=4.18, pyyaml, openapi-spec-validator.
Run from this directory:  python3 validate.py
Without local Python packages:
  docker run --rm -v "$PWD":/c -w /c python:3.12-slim sh -c \
    "pip install -q jsonschema pyyaml openapi-spec-validator && python validate.py"
"""
import json
import pathlib
import sys

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate as validate_openapi
from referencing import Registry, Resource

ROOT = pathlib.Path(__file__).parent
SCHEMAS = ROOT / "schemas"
EXAMPLES = ROOT / "examples"
OPENAPI = ROOT / "openapi"


def load_registry():
    resources = []
    schemas = {}
    for path in sorted(SCHEMAS.glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        schemas[path.name.removesuffix(".schema.json")] = schema
        resources.append((schema["$id"], Resource.from_contents(schema)))
    return Registry().with_resources(resources), schemas


def main():
    failures = 0
    registry, schemas = load_registry()
    print(f"schemas: {len(schemas)} valid")

    for path in sorted(OPENAPI.glob("*.yaml")):
        validate_openapi(yaml.safe_load(path.read_text(encoding="utf-8")))
        print(f"openapi: {path.name} valid")

    for path in sorted(EXAMPLES.glob("*.json")):
        name = path.name
        expect_valid = not name.startswith("invalid.")
        schema_name = name.removeprefix("invalid.").split(".")[0]
        validator = Draft202012Validator(
            schemas[schema_name], registry=registry, format_checker=FormatChecker()
        )
        errors = list(validator.iter_errors(json.loads(path.read_text(encoding="utf-8"))))
        ok = (not errors) if expect_valid else bool(errors)
        print(f"example: {name}: {'ok' if ok else 'FAIL'}")
        if not ok:
            failures += 1
            for error in errors:
                print(f"    {error.message}")

    print(f"failures: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
