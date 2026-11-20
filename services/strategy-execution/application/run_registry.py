"""What the executor remembers: its runs and the commands it handled (in memory, for the process lifetime)."""

from __future__ import annotations

import uuid

from domain.run_record import RunRecord


class RunRegistry:
    """Run records by run id and the run each handled command referred to."""

    def __init__(self) -> None:
        """Create an empty registry."""
        self._records: dict[uuid.UUID, RunRecord] = {}
        self._command_runs: dict[uuid.UUID, uuid.UUID] = {}

    def add(self, record: RunRecord) -> None:
        """Remember a run."""
        self._records[record.run_id] = record

    def remember_command(self, command_id: uuid.UUID, run_id: uuid.UUID) -> None:
        """Remember that the command was handled."""
        self._command_runs[command_id] = run_id

    def was_handled(self, command_id: uuid.UUID) -> bool:
        """Tell whether the command was handled before."""
        return command_id in self._command_runs

    def find(self, run_id: uuid.UUID) -> RunRecord | None:
        """Return the record of the run, if the executor holds it."""
        return self._records.get(run_id)

    def live_records(self) -> list[RunRecord]:
        """Return the records of runs whose process is expected to exist."""
        return [record for record in list(self._records.values()) if record.is_live]

    def live_count(self) -> int:
        """Count the live runs."""
        return len(self.live_records())
