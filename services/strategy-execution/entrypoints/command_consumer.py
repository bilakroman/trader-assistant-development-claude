"""Consumes `strategy-execution.commands` and delegates every command to its use case."""

from __future__ import annotations

import logging

from adapters.amqp_clients import AmqpCommandChannel, Delivery
from adapters.run_command_decoder import MalformedCommandError, RunCommandDecoder
from application.command_metrics import CommandMetrics
from application.commands import CommandResult, CommandType, StartRunCommand, StopRunCommand
from application.readiness import ReadinessCheck
from application.start_run import StartRun
from application.stop_run import StopRun

COMMAND_QUEUE = "strategy-execution.commands"
RETRY_DELAY_S = 1.0
MAX_ATTEMPTS = 5


class CommandConsumer(ReadinessCheck):
    """Thin translation layer: decode, delegate, acknowledge only after the command was processed."""

    def __init__(
        self,
        channel: AmqpCommandChannel,
        decoder: RunCommandDecoder,
        start_run: StartRun,
        stop_run: StopRun,
        metrics: CommandMetrics,
        logger: logging.Logger,
    ) -> None:
        """Receive the channel and the collaborators."""
        self._channel = channel
        self._decoder = decoder
        self._start_run = start_run
        self._stop_run = stop_run
        self._metrics = metrics
        self._logger = logger
        self._subscribed = False
        self._failures: dict[str, int] = {}

    def start(self) -> None:
        """Begin consuming."""
        self._channel.subscribe(COMMAND_QUEUE, self._on_delivery)
        self._subscribed = True

    def stop(self) -> None:
        """Receive no further commands."""
        self._subscribed = False
        self._channel.unsubscribe()

    def serve(self, time_limit_s: float) -> None:
        """Handle the deliveries that arrive within the time limit."""
        self._channel.process_events(time_limit_s)

    def is_ready(self) -> bool:
        """Ready while subscribed on an open connection."""
        return self._subscribed and self._channel.is_open

    def _on_delivery(self, delivery: Delivery) -> None:
        try:
            command = self._decoder.decode(delivery.body)
        except MalformedCommandError as error:
            self._logger.error("invalid command rejected: %s", error, extra={"command_id": error.command_id})
            self._metrics.command_handled(CommandType.UNKNOWN, CommandResult.INVALID)
            self._channel.reject(delivery.tag, requeue=False)
            return
        self._logger.info(
            "command received",
            extra={
                "command_id": str(command.command_id),
                "run_id": str(command.run_id),
                "command_type": self._type_of(command).value,
            },
        )
        try:
            self._dispatch(command)
        except Exception:
            self._retry_later(delivery, str(command.command_id))
            return
        self._failures.pop(str(command.command_id), None)
        self._channel.acknowledge(delivery.tag)

    @staticmethod
    def _type_of(command: StartRunCommand | StopRunCommand) -> CommandType:
        return CommandType.RUN_START if isinstance(command, StartRunCommand) else CommandType.RUN_STOP

    def _dispatch(self, command: StartRunCommand | StopRunCommand) -> None:
        if isinstance(command, StartRunCommand):
            self._start_run.execute(command)
        else:
            self._stop_run.execute(command)

    def _retry_later(self, delivery: Delivery, command_id: str) -> None:
        attempts = self._failures.get(command_id, 0) + 1
        self._failures[command_id] = attempts
        self._metrics.command_handled(CommandType.UNKNOWN, CommandResult.FAILED)
        if attempts >= MAX_ATTEMPTS:
            self._logger.error(
                "command failed %d times, dead-lettered",
                attempts,
                exc_info=True,
                extra={"command_id": command_id},
            )
            self._channel.reject(delivery.tag, requeue=False)
            return
        self._logger.error("command failed, retrying later", exc_info=True, extra={"command_id": command_id})
        self._channel.reject_later(delivery.tag, RETRY_DELAY_S)
