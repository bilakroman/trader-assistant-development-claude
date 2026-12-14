"""JSON answers of external commands, read strictly: a missing field is an error, never 'not yet'."""

from __future__ import annotations

import json

from waitfor.model import WaitError


class JsonObject:
    """A JSON object whose fields must exist with the expected type; anything else is an error."""

    def __init__(self, value: object, where: str) -> None:
        """Wrap `value`, named `where` in errors."""
        if not isinstance(value, dict):
            raise WaitError(f"{where}: expected a JSON object")
        self._value: dict[str, object] = value
        self._where = where

    def text(self, key: str) -> str:
        """Return the string field `key`."""
        value = self._field(key)
        if not isinstance(value, str):
            raise WaitError(f"{self._where}: field {key!r} is not a string")
        return value

    def optional_text(self, key: str) -> str | None:
        """Return the string-or-null field `key` (it must be present)."""
        value = self._field(key)
        if value is not None and not isinstance(value, str):
            raise WaitError(f"{self._where}: field {key!r} is not a string or null")
        return value

    def integer(self, key: str) -> int:
        """Return the integer field `key`."""
        value = self._field(key)
        if not isinstance(value, int) or isinstance(value, bool):
            raise WaitError(f"{self._where}: field {key!r} is not an integer")
        return value

    def child(self, key: str) -> JsonObject:
        """Return the object field `key`."""
        return JsonObject(self._field(key), f"{self._where}.{key}")

    def objects(self, key: str) -> list[JsonObject]:
        """Return the list-of-objects field `key`."""
        value = self._field(key)
        if not isinstance(value, list):
            raise WaitError(f"{self._where}: field {key!r} is not a list")
        return [JsonObject(item, f"{self._where}.{key}[{index}]") for index, item in enumerate(value)]

    def _field(self, key: str) -> object:
        if key not in self._value:
            raise WaitError(f"{self._where}: the answer has no field {key!r}")
        return self._value[key]

    @classmethod
    def parse(cls, text: str, where: str) -> JsonObject:
        """Parse `text`; raise WaitError when it is not a JSON object."""
        try:
            value = json.loads(text)
        except json.JSONDecodeError as error:
            raise WaitError(f"{where}: unreadable answer ({error.msg})") from error
        return cls(value, where)
