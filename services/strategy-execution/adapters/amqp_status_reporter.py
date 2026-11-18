"""Publishes `run.status` and `executor.started` to the exchange `run.status` (contracts/commands.md)."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable

from adapters.amqp_clients import AmqpPublisher
from application.clock import Clock
from application.status_reporter import StatusReporter
from domain.run_status import RunStatusReport

STATUS_EXCHANGE = "run.status"
STATUS_ROUTING_KEY = "strategy-management"
PRODUCER = "strategy-execution"
SCHEMA_VERSION = 1


class AmqpStatusReporter(StatusReporter):
    """Encodes status messages as the schema object and sends them with publisher confirms."""

    def __init__(
        self,
        publisher: AmqpPublisher,
        executor_instance_id: uuid.UUID,
        clock: Clock,
        logger: logging.Logger,
        new_message_id: Callable[[], uuid.UUID] = uuid.uuid4,
    ) -> None:
        """Receive the publisher, the identity of this executor process, the clock, logger and id source."""
        self._publisher = publisher
        self._executor_instance_id = executor_instance_id
        self._clock = clock
        self._logger = logger
        self._new_message_id = new_message_id

    def report(self, status: RunStatusReport) -> None:
        """Send a `run.status` message."""
        message = self._envelope("run.status")
        message["run_id"] = str(status.run_id)
        message["state"] = status.state.value
        if status.reason is not None:
            message["reason"] = status.reason.value
        if status.command_id is not None:
            message["command_id"] = str(status.command_id)
        if status.detail is not None:
            message["detail"] = status.detail
        self._send(message)
        self._logger.info(
            "run status sent",
            extra={
                "run_id": str(status.run_id),
                "state": status.state.value,
                "reason": None if status.reason is None else status.reason.value,
            },
        )

    def announce_started(self) -> None:
        """Send `executor.started`."""
        self._send(self._envelope("executor.started"))

    def _envelope(self, message_type: str) -> dict[str, object]:
        occurred_at = self._clock.now().isoformat(timespec="milliseconds").replace("+00:00", "Z")
        return {
            "message_id": str(self._new_message_id()),
            "type": message_type,
            "schema_version": SCHEMA_VERSION,
            "occurred_at": occurred_at,
            "producer": PRODUCER,
            "executor_instance_id": str(self._executor_instance_id),
        }

    def _send(self, message: dict[str, object]) -> None:
        self._publisher.publish(STATUS_EXCHANGE, STATUS_ROUTING_KEY, json.dumps(message).encode("utf-8"))
