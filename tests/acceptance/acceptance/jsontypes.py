"""Type aliases for decoded JSON documents."""

from typing import Any

JsonObject = dict[str, Any]

# A decoded JSON document of unknown shape: the checks index into it.
JsonDocument = Any
