"""The REST contract of a role: operations of its OpenAPI document, request and answer validation.

The schemas of the OpenAPI documents are JSON Schema 2020-12 (OpenAPI 3.1). Every schema is evaluated with the
document registered as a resource, so `#/components/...` references resolve inside the document; the
authoritative JSON schemas of /contracts/schemas are registered too (the stubs also validate WebSocket
frames).
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from acceptance.jsontypes import JsonObject

DOCUMENT_BASE = "urn:trader-assistant:openapi:"
LOCAL_REFERENCE = "#/"
MAX_REPORTED_ERRORS = 3
JSON_CONTENT = "application/json"
PROBLEM_CONTENT = "application/problem+json"
INTEGER_TEXT = re.compile(r"-?[0-9]+\Z")
HTTP_METHODS = ("get", "post", "put", "patch", "delete")


class SchemaSet:
    """Validators for schemas that may reference /contracts/schemas and one OpenAPI document."""

    def __init__(self, schemas_dir: Path, document_id: str, document: JsonObject) -> None:
        """Register every contract schema and the document (as a 2020-12 resource under document_id)."""
        resources: list[tuple[str, Resource[Any]]] = []
        for path in sorted(schemas_dir.glob("*.schema.json")):
            schema = json.loads(path.read_text(encoding="utf-8"))
            resources.append((schema["$id"], Resource.from_contents(schema)))
        resources.append((document_id, DRAFT202012.create_resource(document)))
        self._registry: Registry[Any] = Registry().with_resources(resources)
        self._document_id = document_id

    def validator(self, schema: JsonObject) -> Draft202012Validator:
        """A validator of a schema taken from the document (its local references are made absolute)."""
        absolute: JsonObject = {"allOf": [self._absolute(copy.deepcopy(schema))]}
        return Draft202012Validator(absolute, registry=self._registry, format_checker=FormatChecker())

    def errors(self, schema: JsonObject, instance: object) -> list[str]:
        """The first violations of instance against schema, as readable lines."""
        found = sorted(
            self.validator(schema).iter_errors(instance),
            key=lambda error: [str(part) for part in error.absolute_path],
        )
        return [
            f"{'/'.join(str(part) for part in error.absolute_path) or '(root)'}: {error.message}"
            for error in found[:MAX_REPORTED_ERRORS]
        ]

    def _absolute(self, node: object) -> object:
        if isinstance(node, dict):
            return {
                key: (
                    self._document_id + value
                    if key == "$ref" and isinstance(value, str) and value.startswith(LOCAL_REFERENCE)
                    else self._absolute(value)
                )
                for key, value in node.items()
            }
        if isinstance(node, list):
            return [self._absolute(item) for item in node]
        return node


@dataclass(frozen=True)
class Parameter:
    """A path or query parameter of an operation."""

    name: str
    location: str
    required: bool
    schema: JsonObject

    def coerce(self, text: str) -> object:
        """The value of a query or path text as the schema expects it (integers are converted)."""
        if self.schema.get("type") == "integer" and INTEGER_TEXT.match(text):
            return int(text)
        return text


@dataclass(frozen=True)
class Operation:
    """One method on one path template of the document."""

    operation_id: str
    method: str
    template: str
    pattern: re.Pattern[str]
    parameters: tuple[Parameter, ...]
    body_schema: JsonObject | None
    answers: Mapping[str, Mapping[str, JsonObject | None]]

    def path_values(self, path: str) -> dict[str, str] | None:
        """The path parameters when path matches the template, else None."""
        match = self.pattern.match(path)
        return None if match is None else match.groupdict()

    def declares(self, status: int) -> bool:
        """Whether the operation lists the status (or `default`) among its answers."""
        return str(status) in self.answers or "default" in self.answers


@dataclass(frozen=True)
class RequestFacts:
    """What the stub received, in the form the validation needs."""

    method: str
    path: str
    query: Mapping[str, Sequence[str]]
    body: bytes
    content_type: str


class ContractDocument:
    """The OpenAPI document of one role and the validation of requests and answers against it."""

    def __init__(self, openapi_file: Path, schemas_dir: Path) -> None:
        """Load the document and index its operations."""
        self._document: JsonObject = yaml.safe_load(openapi_file.read_text(encoding="utf-8"))
        self._schemas = SchemaSet(schemas_dir, DOCUMENT_BASE + openapi_file.stem, self._document)
        self._operations = self._index()

    @property
    def schemas(self) -> SchemaSet:
        """The schema set of the document (also used for frames and stub data)."""
        return self._schemas

    def component_schema(self, name: str) -> JsonObject:
        """A schema of components/schemas."""
        schema: JsonObject = self._document["components"]["schemas"][name]
        return schema

    def find(self, method: str, path: str) -> tuple[Operation, dict[str, str]] | None:
        """The operation and its path values for a request; None when the contract has no such operation."""
        for operation in self._operations:
            if operation.method != method.lower():
                continue
            values = operation.path_values(path)
            if values is not None:
                return operation, values
        return None

    def request_violations(
        self, operation: Operation, values: Mapping[str, str], facts: RequestFacts
    ) -> list[str]:
        """Everything in the request that the contract does not allow."""
        problems: list[str] = []
        known_query = {p.name for p in operation.parameters if p.location == "query"}
        for name in facts.query:
            if name not in known_query:
                problems.append(f"query parameter {name} is not in the contract")
        for parameter in operation.parameters:
            raw = self._raw_value(parameter, values, facts.query)
            if raw is None:
                if parameter.required:
                    problems.append(f"{parameter.location} parameter {parameter.name} is required")
                continue
            problems.extend(
                f"{parameter.location} parameter {parameter.name}: {error}"
                for error in self._schemas.errors(parameter.schema, parameter.coerce(raw))
            )
        problems.extend(self._body_violations(operation, facts))
        return problems

    def answer_violations(
        self, operation: Operation, status: int, content_type: str, body: object
    ) -> list[str]:
        """Everything in an answer of the stub that the contract does not allow (a defect of the stub)."""
        if not operation.declares(status):
            return [f"status {status} is not declared for {operation.operation_id}"]
        contents = operation.answers.get(str(status), operation.answers.get("default", {}))
        if not contents:
            return [] if body is None else [f"status {status} of {operation.operation_id} has no body"]
        if content_type not in contents:
            return [f"content type {content_type} is not declared for {operation.operation_id} {status}"]
        schema = contents[content_type]
        return [] if schema is None else self._schemas.errors(schema, body)

    def _body_violations(self, operation: Operation, facts: RequestFacts) -> list[str]:
        if operation.body_schema is None:
            return [] if not facts.body.strip() else ["the operation takes no request body"]
        if not facts.content_type.startswith(JSON_CONTENT):
            return [f"request body must be {JSON_CONTENT}, got '{facts.content_type}'"]
        try:
            document = json.loads(facts.body.decode("utf-8"))
        except ValueError as error:
            return [f"request body is not JSON: {error}"]
        return [f"request body: {error}" for error in self._schemas.errors(operation.body_schema, document)]

    @staticmethod
    def _raw_value(
        parameter: Parameter, values: Mapping[str, str], query: Mapping[str, Sequence[str]]
    ) -> str | None:
        if parameter.location == "path":
            return values.get(parameter.name)
        found = query.get(parameter.name)
        return found[-1] if found else None

    def _index(self) -> list[Operation]:
        operations: list[Operation] = []
        for template, item in self._document.get("paths", {}).items():
            pattern = re.compile(re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/]+)", re.escape(template)) + r"\Z")
            for method in HTTP_METHODS:
                if method in item:
                    operations.append(self._operation(template, pattern, method, item[method]))
        return operations

    def _operation(self, template: str, pattern: re.Pattern[str], method: str, raw: JsonObject) -> Operation:
        parameters = []
        for entry in raw.get("parameters", ()):
            resolved = self._resolve(entry)
            if resolved["in"] in ("path", "query"):
                parameters.append(
                    Parameter(
                        resolved["name"], resolved["in"], bool(resolved.get("required")), resolved["schema"]
                    )
                )
        body_schema = None
        if "requestBody" in raw:
            body_schema = self._resolve(raw["requestBody"])["content"][JSON_CONTENT]["schema"]
        answers: dict[str, dict[str, JsonObject | None]] = {}
        for status, answer in raw.get("responses", {}).items():
            content = self._resolve(answer).get("content", {})
            answers[str(status)] = {kind: spec.get("schema") for kind, spec in content.items()}
        return Operation(
            raw["operationId"], method, template, pattern, tuple(parameters), body_schema, answers
        )

    def _resolve(self, node: JsonObject) -> JsonObject:
        reference = node.get("$ref")
        if not isinstance(reference, str):
            return node
        target: Any = self._document
        for part in reference.removeprefix(LOCAL_REFERENCE).split("/"):
            target = target[part.replace("~1", "/").replace("~0", "~")]
        resolved: JsonObject = target
        return resolved
