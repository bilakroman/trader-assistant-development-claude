"""Raw observations that a stage records for a later check to judge."""

from __future__ import annotations

import json
from pathlib import Path

from acceptance.hostfacts import MissingFactError
from acceptance.jsontypes import JsonDocument


class ObservationStore:
    """JSON files in the data directory of the run."""

    def __init__(self, data_dir: Path) -> None:
        """Use data_dir for the files."""
        self._dir = data_dir

    def write(self, name: str, document: JsonDocument) -> None:
        """Store a JSON document."""
        self._dir.mkdir(parents=True, exist_ok=True)
        (self._dir / name).write_text(json.dumps(document, indent=1), encoding="utf-8")

    def read(self, name: str) -> JsonDocument:
        """Load a stored document; absence means the stage did not run."""
        path = self._dir / name
        if not path.exists():
            raise MissingFactError(f"observation '{name}' was not recorded; its stage did not run")
        return json.loads(path.read_text(encoding="utf-8"))
