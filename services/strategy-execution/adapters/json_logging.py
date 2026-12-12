"""JSON-line logging on stdout (AGENTS.md, "Logging")."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime

LEVELS = {"debug": logging.DEBUG, "info": logging.INFO, "warn": logging.WARNING, "error": logging.ERROR}
EXTRA_FIELDS = (
    "correlation_id",
    "command_id",
    "run_id",
    "command_type",
    "state",
    "reason",
    "sequence",
    "exit_code",
    "topic",
    "partition",
    "offset",
    "candles",
    "events",
    "requested_at",
    "range_from",
    "range_to",
    "instrument",
    "timeframe",
    "warm_up",
    "kind",
    "minute",
    "result",
    "error",
)


class JsonLineFormatter(logging.Formatter):
    """Renders a record as one JSON object: timestamp, level, service, message and known extras."""

    def __init__(self, service: str) -> None:
        """Remember the service name written into every line."""
        super().__init__()
        self._service = service

    def format(self, record: logging.LogRecord) -> str:
        """Return the JSON line."""
        line: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "service": self._service,
            "message": record.getMessage(),
        }
        for field in EXTRA_FIELDS:
            if hasattr(record, field):
                line[field] = getattr(record, field)
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line)


class JsonLogging:
    """Configures the root logger to write JSON lines to stdout."""

    def __init__(self, service: str, level_name: str) -> None:
        """Receive the service name and the configured level (`debug`, `info`, `warn`, `error`)."""
        self._service = service
        self._level = LEVELS[level_name]

    def configure(self) -> None:
        """Install the handler on the root logger."""
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonLineFormatter(self._service))
        root = logging.getLogger()
        root.handlers[:] = [handler]
        root.setLevel(self._level)
        # pika logs every connection step at info level; only problems are worth a line.
        logging.getLogger("pika").setLevel(max(self._level, logging.WARNING))
