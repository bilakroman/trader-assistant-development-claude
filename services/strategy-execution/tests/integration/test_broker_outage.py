"""NC-I2-07 at service level: the executor survives a RabbitMQ outage and reports `running` afterwards.

The outage itself is made by the host (a test container has no Docker access), so the test runs in two phases
driven by `make outage-strategy-execution`: `prepare` sends `run.start`; the host stops RabbitMQ, waits 5 s and
starts it again; `verify` checks the outcome. Without `OUTAGE_PHASE` the tests are skipped.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

import pika
import pytest

from tests.integration.broker_access import (
    RABBITMQ_HOST,
    STATUS_EXCHANGE,
    STATUS_ROUTING_KEY,
    VIRTUAL_HOST,
    CommandSender,
    ExecutorEndpoint,
    secret,
)
from tests.integration.test_command_runs import STATUS_TIMEOUT_S, command, start_command

pytestmark = pytest.mark.integration

PHASE = os.environ.get("OUTAGE_PHASE", "")
STATE_FILE = Path(os.environ.get("OUTAGE_DIR", "/outage")) / "state.json"
OUTAGE_QUEUE = "it.outage.status"
BROKER_TIMEOUT_S = 120.0
START_TIME_METRIC = "process_start_time_seconds"


class OutageBroker:
    """The admin view of RabbitMQ with a durable status copy queue that survives the outage."""

    def __init__(self) -> None:
        deadline = time.monotonic() + BROKER_TIMEOUT_S
        while True:
            try:
                self.connection = pika.BlockingConnection(
                    pika.ConnectionParameters(
                        host=RABBITMQ_HOST,
                        virtual_host=VIRTUAL_HOST,
                        credentials=pika.PlainCredentials("admin", secret("rabbitmq_admin_password")),
                    )
                )
                break
            except pika.exceptions.AMQPError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(2.0)
        self.channel = self.connection.channel()

    def declare_status_copy(self) -> None:
        self.channel.queue_declare(OUTAGE_QUEUE, durable=True)
        self.channel.queue_bind(OUTAGE_QUEUE, STATUS_EXCHANGE, STATUS_ROUTING_KEY)

    def read_until_running(self, run_id: str) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        deadline = time.monotonic() + STATUS_TIMEOUT_S
        while time.monotonic() < deadline:
            method, _properties, body = self.channel.basic_get(OUTAGE_QUEUE, auto_ack=True)
            if method is None:
                time.sleep(0.5)
                continue
            message: dict[str, Any] = json.loads(body)
            collected.append(message)
            if message.get("run_id") == run_id and message.get("state") == "running":
                return collected
        raise AssertionError(f"no running status for {run_id}; saw {collected}")

    def delete_status_copy(self) -> None:
        self.channel.queue_delete(OUTAGE_QUEUE)
        self.connection.close()


@pytest.mark.skipif(PHASE != "prepare", reason="phase 1 of make outage-strategy-execution")
def test_prepare_sends_run_start_and_records_the_executor_process() -> None:
    endpoint = ExecutorEndpoint()
    endpoint.wait_ready()
    broker = OutageBroker()
    broker.declare_status_copy()
    run_id = uuid.uuid4()
    sender = CommandSender()
    sender.send(json.dumps(start_command(run_id)).encode())
    sender.close()
    broker.connection.close()
    STATE_FILE.write_text(
        json.dumps({"run_id": str(run_id), "started": endpoint.metric(START_TIME_METRIC)}), encoding="utf-8"
    )


@pytest.mark.skipif(PHASE != "verify", reason="phase 2 of make outage-strategy-execution")
def test_after_the_outage_the_same_executor_process_reports_the_run_running() -> None:
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    endpoint = ExecutorEndpoint()
    broker = OutageBroker()
    try:
        endpoint.wait_ready()
        statuses = broker.read_until_running(state["run_id"])
        assert [m for m in statuses if m["type"] == "executor.started"] == []
        assert endpoint.metric(START_TIME_METRIC) == state["started"], "the executor process restarted"
        assert endpoint.get("/health/live")[0] == 200
        assert endpoint.metric("runs_active") == 1.0
    finally:
        stopper = CommandSender()
        stopper.send(json.dumps(command("run.stop", uuid.UUID(state["run_id"]))).encode())
        stopper.close()
        broker.delete_status_copy()
