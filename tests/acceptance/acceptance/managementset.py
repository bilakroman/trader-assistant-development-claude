"""The strategy-management set plays the executor around the service (docs/design-i4.md, "Service sets").

- `ExecutorRabbitPlayer`: strategy-execution on RabbitMQ: run commands taken from
  `strategy-execution.commands` and executor statuses published to `run.status`, both with the account of
  strategy-execution and validated against /contracts (commands.md).
- `RunMessageStream`: the `run.state_changed` messages strategy-management publishes on `strategy.runs.v1`,
  validated, per run, with the rules of streams.md ("Rules for strategy.runs.v1").
- `ManagementRuns`: the internal REST API of strategy-management (called directly; only the gateway
  authenticates), every answer validated.
- `RunDriver`: brings the set to a known run state through the REST API and the executor's answers.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
import pika
from pika.adapters.blocking_connection import BlockingChannel
from pika.exceptions import AMQPError

from acceptance.contracts import ContractKind, ContractValidator
from acceptance.jsontypes import JsonObject
from acceptance.kafka import ParsedMessage, TopicTap, ValidatedView
from acceptance.polling import Poller
from acceptance.rabbit import (
    AMQP_PORT,
    AMQP_TIMEOUT_S,
    COMMAND_QUEUE,
    STATUS_EXCHANGE,
    STATUS_KEY,
    VHOST,
    AmqpClient,
)
from acceptance.rest import RUNS_PATH, ApiResponse, GatewayApi

EXECUTOR_ACCOUNT = "strategy-execution"
OCCURRED_AT_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
SCHEMA_VERSION = 1
COMMAND_SOURCE = f"amqp:{COMMAND_QUEUE}"
STATUS_SOURCE = f"amqp-out:{STATUS_EXCHANGE}"
RUN_STATUS = "run.status"
EXECUTOR_STARTED = "executor.started"
RUN_START = "run.start"
RUN_STOP = "run.stop"
RUNNING = "running"
STOPPED = "stopped"
USER_REQUEST = "user_request"
ACTIVE_STATES = ("starting", "running", "stopping")
TERMINAL_STATES = ("stopped", "failed", "completed")
ACCEPTED = 202
POLL_S = 0.2
COMMAND_TIMEOUT_S = 30.0
STATE_TIMEOUT_S = 30.0
LATEST_PATH = f"{RUNS_PATH}/latest"


@dataclass(frozen=True)
class ReceivedCommand:
    """One run command strategy-management sent and when the check took it (monotonic seconds)."""

    body: JsonObject
    received_at: float

    @property
    def type(self) -> str:
        """run.start or run.stop."""
        return str(self.body["type"])

    @property
    def run_id(self) -> str:
        """The run the command is about."""
        return str(self.body["run_id"])

    @property
    def command_id(self) -> str:
        """The identity of the command, quoted by the answering status."""
        return str(self.body["command_id"])


class ExecutorRabbitPlayer:
    """Takes run commands and sends executor statuses as strategy-execution does."""

    def __init__(self, host: str, password: str, validator: ContractValidator) -> None:
        """Connect to the broker at host with the strategy-execution account."""
        self._publisher = AmqpClient(host, EXECUTOR_ACCOUNT, password)
        self._parameters = pika.ConnectionParameters(
            host=host,
            port=AMQP_PORT,
            virtual_host=VHOST,
            credentials=pika.PlainCredentials(EXECUTOR_ACCOUNT, password),
            socket_timeout=AMQP_TIMEOUT_S,
            blocked_connection_timeout=AMQP_TIMEOUT_S,
        )
        self._validator = validator
        self._instance_id = str(uuid.uuid4())
        self._connection: pika.BlockingConnection | None = None
        self._channel: BlockingChannel | None = None
        self._commands: list[ReceivedCommand] = []

    def commands(self) -> list[ReceivedCommand]:
        """Every command received so far, after taking what is waiting in the queue."""
        self._drain()
        return list(self._commands)

    def commands_of(self, run_id: str, since: float = 0.0) -> list[ReceivedCommand]:
        """The commands of run_id received after since (monotonic)."""
        return [c for c in self.commands() if c.run_id == run_id and c.received_at >= since]

    def wait_for_command(
        self, run_id: str, command_type: str, timeout_s: float, since: float = 0.0
    ) -> ReceivedCommand:
        """The first command of command_type for run_id received after since (monotonic)."""
        return Poller(POLL_S).until(
            lambda: next((c for c in self.commands_of(run_id, since) if c.type == command_type), None),
            timeout_s,
            f"a {command_type} command for run {run_id}",
        )

    def report(self, run_id: str, state: str, reason: str = "", command_id: str = "") -> None:
        """Send run.status for run_id (reason and command_id only when given)."""
        fields: JsonObject = {"type": RUN_STATUS, "run_id": run_id, "state": state}
        if reason:
            fields["reason"] = reason
        if command_id:
            fields["command_id"] = command_id
        self._send(fields)

    def announce_started(self) -> None:
        """Send executor.started as a new executor process (a new executor_instance_id) does."""
        self._instance_id = str(uuid.uuid4())
        self._send({"type": EXECUTOR_STARTED})

    def close(self) -> None:
        """Close the command connection."""
        self._disconnect()

    def _send(self, fields: JsonObject) -> None:
        status: JsonObject = {
            "message_id": str(uuid.uuid4()),
            "schema_version": SCHEMA_VERSION,
            "occurred_at": datetime.now(UTC).strftime(OCCURRED_AT_FORMAT),
            "producer": EXECUTOR_ACCOUNT,
            "executor_instance_id": self._instance_id,
            **fields,
        }
        self._validator.validate(ContractKind.RUN_STATUS, status, STATUS_SOURCE)
        self._publisher.publish_raw(STATUS_EXCHANGE, STATUS_KEY, json.dumps(status).encode("utf-8"))

    def _drain(self) -> None:
        """Take every waiting command; a broker that is away is no error: the next call retries."""
        try:
            channel = self._open_channel()
            while True:
                _method, _properties, body = channel.basic_get(queue=COMMAND_QUEUE, auto_ack=True)
                if body is None:
                    return
                self._accept(body)
        except AMQPError:
            self._disconnect()

    def _accept(self, body: bytes) -> None:
        decoded = json.loads(body.decode("utf-8"))
        if not isinstance(decoded, dict):
            raise AssertionError(f"a command is not a JSON object: {body[:100]!r}")
        self._validator.validate(ContractKind.RUN_COMMAND, decoded, COMMAND_SOURCE)
        self._commands.append(ReceivedCommand(decoded, time.monotonic()))

    def _open_channel(self) -> BlockingChannel:
        if self._channel is not None and self._channel.is_open:
            return self._channel
        self._disconnect()
        self._connection = pika.BlockingConnection(self._parameters)
        self._channel = self._connection.channel()
        return self._channel

    def _disconnect(self) -> None:
        connection, self._connection, self._channel = self._connection, None, None
        if connection is not None and connection.is_open:
            try:
                connection.close()
            except AMQPError:
                return


class RunMessageStream:
    """The run.state_changed messages on strategy.runs.v1, validated, by run."""

    def __init__(self, tap: TopicTap, validator: ContractValidator) -> None:
        """Read what tap collects; every message is validated against run-message.schema.json."""
        self._view = ValidatedView(tap, ContractKind.RUN_MESSAGE, validator)

    def of(self, run_id: str) -> list[ParsedMessage]:
        """The messages of run_id in the order they were published (redeliveries included)."""
        return [message for message in self._view.refresh() if message.payload["run_id"] == run_id]

    def changes(self, run_id: str) -> list[JsonObject]:
        """One payload per state_version of run_id, in version order.

        Delivery is at-least-once: a redelivered version must be the same message (same message_id). Every
        message_id is the UUIDv5 of the run and the version, and the versions follow each other by 1 from 1.
        """
        by_version: dict[int, ParsedMessage] = {}
        for message in self.of(run_id):
            version = int(message.payload["state_version"])
            expected_id = str(uuid.uuid5(uuid.UUID(run_id), str(version)))
            found_id = message.body["message_id"]
            assert found_id == expected_id, (
                f"run {run_id} v{version}: message_id {found_id}, not {expected_id}"
            )
            assert message.body["producer"] == "strategy-management", message.body
            by_version.setdefault(version, message)
        versions = sorted(by_version)
        assert versions == list(range(1, len(versions) + 1)), f"run {run_id}: state versions {versions}"
        return [by_version[version].payload for version in versions]

    def states(self, run_id: str) -> list[str]:
        """The states of run_id in version order."""
        return [str(payload["state"]) for payload in self.changes(run_id)]

    def wait_for_state(self, run_id: str, state: str, timeout_s: float) -> JsonObject:
        """The first change of run_id to state."""
        return Poller(POLL_S).until(
            lambda: next((p for p in self.changes(run_id) if p["state"] == state), None),
            timeout_s,
            f"run {run_id} {state} on strategy.runs.v1",
        )


class ManagementRuns:
    """The run endpoints of strategy-management."""

    def __init__(self, api: GatewayApi) -> None:
        """Use api (the base URL of strategy-management, no session)."""
        self._api = api

    def post_start(self, body: JsonObject) -> ApiResponse:
        """POST /api/v1/runs with body as it is (the negative checks send invalid bodies)."""
        return self._api.call("POST", RUNS_PATH, json_body=body)

    def start(self, instrument: str) -> ApiResponse:
        """POST /api/v1/runs for instrument."""
        return self.post_start({"instrument": instrument})

    def stop(self, run_id: str) -> ApiResponse:
        """POST /api/v1/runs/{run_id}/stop."""
        return self._api.call("POST", f"{RUNS_PATH}/{run_id}/stop")

    def get(self, run_id: str) -> JsonObject:
        """GET /api/v1/runs/{run_id}, which must exist."""
        reply = self._api.call("GET", f"{RUNS_PATH}/{run_id}")
        assert reply.status_code == httpx.codes.OK, f"GET run {run_id}: {reply.status_code} {reply.body}"
        return reply.body

    def latest(self) -> JsonObject | None:
        """GET /api/v1/runs/latest: the latest run or None."""
        reply = self._api.call("GET", LATEST_PATH)
        assert reply.status_code == httpx.codes.OK, f"GET latest run: {reply.status_code} {reply.body}"
        run: JsonObject | None = reply.body["run"]
        return run

    def wait_for_state(self, run_id: str, states: tuple[str, ...], timeout_s: float) -> JsonObject:
        """The run as soon as its state is one of states."""
        return Poller(POLL_S).until(
            lambda: run if (run := self.get(run_id))["state"] in states else None,
            timeout_s,
            f"run {run_id} to be {'/'.join(states)}",
        )


class RunDriver:
    """Brings the set to a known run state: the REST API of the service and the answers of the executor."""

    def __init__(self, runs: ManagementRuns, executor: ExecutorRabbitPlayer, instrument: str) -> None:
        """Drive runs of instrument."""
        self._runs = runs
        self._executor = executor
        self._instrument = instrument

    def finish_active(self) -> None:
        """Stop the active run, if any, as a user would; the executor answers `stopped` `user_request`."""
        latest = self._runs.latest()
        if latest is None or latest["state"] not in ACTIVE_STATES:
            return
        run_id = str(latest["run_id"])
        since = time.monotonic()
        reply = self._runs.stop(run_id)
        assert reply.status_code == ACCEPTED, f"stop of {run_id}: {reply.status_code} {reply.body}"
        command = self._executor.wait_for_command(run_id, RUN_STOP, COMMAND_TIMEOUT_S, since)
        self._executor.report(run_id, STOPPED, USER_REQUEST, command.command_id)
        self._runs.wait_for_state(run_id, TERMINAL_STATES, STATE_TIMEOUT_S)

    def running(self) -> JsonObject:
        """A new run that the executor confirmed `running` (an active run is finished first)."""
        self.finish_active()
        since = time.monotonic()
        reply = self._runs.start(self._instrument)
        assert reply.status_code == ACCEPTED, f"start: {reply.status_code} {reply.body}"
        run_id = str(reply.body["run_id"])
        command = self._executor.wait_for_command(run_id, RUN_START, COMMAND_TIMEOUT_S, since)
        self._executor.report(run_id, RUNNING, command_id=command.command_id)
        return self._runs.wait_for_state(run_id, (RUNNING,), STATE_TIMEOUT_S)
