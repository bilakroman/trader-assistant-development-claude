"""Access to the compose RabbitMQ and Kafka with the real service accounts (secrets in /run/secrets)."""

from __future__ import annotations

import http.client
import json
import os
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import pika
from confluent_kafka import Consumer, TopicPartition

SECRETS_DIR = Path(os.environ.get("SECRETS_DIR", "/run/secrets"))
KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092")
RABBITMQ_HOST = os.environ.get("RABBITMQ_HOST", "rabbitmq")
SERVICE_HOST = os.environ.get("STRATEGY_EXECUTION_HOST", "strategy-execution")
VIRTUAL_HOST = "trader"
COMMANDS_EXCHANGE = "run.commands"
COMMANDS_ROUTING_KEY = "strategy-execution"
STATUS_EXCHANGE = "run.status"
STATUS_ROUTING_KEY = "strategy-management"
DEAD_LETTER_QUEUE = "run.dead-letter"
CANDLES_TOPIC = "market.candles.v1"
EVENTS_TOPIC = "strategy.events.v1"
READY_TIMEOUT_S = 90.0


def secret(name: str) -> str:
    """Read one secret file."""
    return (SECRETS_DIR / name).read_text(encoding="utf-8").strip()


def kafka_config(user: str, password_file: str) -> dict[str, str | int | float | bool]:
    """librdkafka properties of a service account."""
    return {
        "bootstrap.servers": KAFKA_BOOTSTRAP,
        "security.protocol": "SASL_PLAINTEXT",
        "sasl.mechanism": "SCRAM-SHA-512",
        "sasl.username": user,
        "sasl.password": secret(password_file),
    }


class ExecutorEndpoint:
    """The health and metrics endpoints of the running executor."""

    def get(self, path: str) -> tuple[int, str]:
        """Return (status, body); status 0 when the service cannot be reached."""
        try:
            connection = http.client.HTTPConnection(SERVICE_HOST, 8080, timeout=3)
            connection.request("GET", path)
            response = connection.getresponse()
            return response.status, response.read().decode()
        except OSError:
            return 0, ""

    def wait_ready(self) -> None:
        """Wait until `/health/ready` answers 200."""
        deadline = time.monotonic() + READY_TIMEOUT_S
        while time.monotonic() < deadline:
            if self.get("/health/ready")[0] == 200:
                return
            time.sleep(1.0)
        raise AssertionError("strategy-execution did not become ready")

    def metric(self, name: str) -> float:
        """Return the value of the first sample whose line starts with `name`."""
        for line in self.get("/metrics")[1].splitlines():
            if line.startswith(name):
                return float(line.rsplit(" ", 1)[1])
        raise AssertionError(f"metric {name} not found")


class StatusSpy:
    """Receives a copy of every `run.status` message on its own exclusive queue."""

    def __init__(self) -> None:
        self._connection = pika.BlockingConnection(
            self._parameters("admin", secret("rabbitmq_admin_password"))
        )
        self._channel = self._connection.channel()
        self._queue = self._channel.queue_declare("", exclusive=True, auto_delete=True).method.queue
        self._channel.queue_bind(self._queue, STATUS_EXCHANGE, STATUS_ROUTING_KEY)

    def next(self, timeout_s: float) -> dict[str, Any] | None:
        """Return the next status message, or None after the timeout."""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            method, _properties, body = self._channel.basic_get(self._queue, auto_ack=True)
            if method is not None:
                message: dict[str, Any] = json.loads(body)
                return message
            time.sleep(0.2)
        return None

    def wait_for(self, run_id: uuid.UUID, state: str, timeout_s: float) -> list[dict[str, Any]]:
        """Collect status messages until one reports `state` for the run; return all collected."""
        collected: list[dict[str, Any]] = []
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            message = self.next(1.0)
            if message is None:
                continue
            collected.append(message)
            if message.get("run_id") == str(run_id) and message.get("state") == state:
                return collected
        raise AssertionError(f"no {state} status for {run_id}; saw {collected}")

    def drain(self, quiet_s: float) -> list[dict[str, Any]]:
        """Return the messages that arrive until the queue was quiet for `quiet_s`."""
        collected: list[dict[str, Any]] = []
        while (message := self.next(quiet_s)) is not None:
            collected.append(message)
        return collected

    def dead_letter(self, marker: str, timeout_s: float) -> bool:
        """Tell whether a message containing `marker` reaches the dead-letter queue within the timeout."""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            method, _properties, body = self._channel.basic_get(DEAD_LETTER_QUEUE, auto_ack=False)
            if method is None:
                time.sleep(0.5)
                continue
            self._channel.basic_ack(method.delivery_tag)
            if marker.encode() in body:
                return True
        return False

    def close(self) -> None:
        """Close the connection."""
        self._connection.close()

    @staticmethod
    def _parameters(user: str, password: str) -> pika.ConnectionParameters:
        return pika.ConnectionParameters(
            host=RABBITMQ_HOST,
            virtual_host=VIRTUAL_HOST,
            credentials=pika.PlainCredentials(user, password),
        )


class CommandSender:
    """Publishes commands as `strategy-management`, with publisher confirms."""

    def __init__(self) -> None:
        parameters = StatusSpy._parameters(
            "strategy-management", secret("rabbitmq_strategy_management_password")
        )
        self._connection = pika.BlockingConnection(parameters)
        self._channel = self._connection.channel()
        self._channel.confirm_delivery()

    def send(self, body: bytes) -> None:
        """Publish a persistent JSON message to `run.commands`."""
        properties = pika.BasicProperties(content_type="application/json", delivery_mode=2)
        self._channel.basic_publish(COMMANDS_EXCHANGE, COMMANDS_ROUTING_KEY, body, properties, mandatory=True)

    def close(self) -> None:
        """Close the connection."""
        self._connection.close()


class TopicReader:
    """Reads a topic from its current end as the `gateway` account, which may read candles and events."""

    def __init__(self, topic: str) -> None:
        self._consumer = Consumer(
            {
                **kafka_config("gateway", "kafka_gateway_password"),
                "group.id": f"gateway-it-{uuid.uuid4().hex[:12]}",
                "enable.auto.commit": False,
            }
        )
        partition = TopicPartition(topic, 0)
        _, high = self._consumer.get_watermark_offsets(partition, timeout=15.0)
        partition.offset = high
        self._consumer.assign([partition])
        self.messages: list[dict[str, Any]] = []

    def read(self, timeout_s: float) -> None:
        """Append what arrives within the timeout to `messages`."""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            record = self._consumer.poll(0.5)
            if record is None or record.error() is not None:
                continue
            value = record.value()
            assert isinstance(value, bytes)
            self.messages.append(json.loads(value))

    def close(self) -> None:
        """Leave the broker."""
        self._consumer.close()


def parse_time(value: str) -> datetime:
    """Parse a contract timestamp."""
    return datetime.fromisoformat(value)
