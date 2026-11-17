"""Smoke test: the confluent-kafka client talks to the pinned broker (produce, consume, admin)."""

from __future__ import annotations

import os
import time
import uuid

import pytest
from confluent_kafka import Consumer, Producer
from confluent_kafka.admin import AdminClient
from confluent_kafka.cimpl import NewTopic

from tests.integration.broker_access import kafka_config

pytestmark = pytest.mark.integration

POLL_TIMEOUT_S = 30.0
POLL_STEP_S = 1.0
OPERATION_TIMEOUT_S = 30.0


class KafkaRoundTrip:
    """Creates a temporary topic, sends one message through it, reads it back, deletes the topic."""

    def __init__(self, bootstrap: str) -> None:
        """Remember the broker address and pick a unique topic name."""
        self._bootstrap = bootstrap
        self._config = kafka_config("admin", "kafka_admin_password")
        self.topic = f"smoke.python.{uuid.uuid4().hex[:12]}"
        self._admin = AdminClient(self._config)

    def create_topic(self) -> None:
        """Create the topic explicitly: the broker does not auto-create topics."""
        futures = self._admin.create_topics([NewTopic(self.topic, num_partitions=1, replication_factor=1)])
        futures[self.topic].result(OPERATION_TIMEOUT_S)

    def delete_topic(self) -> None:
        """Remove the temporary topic."""
        self._admin.delete_topics([self.topic])[self.topic].result(OPERATION_TIMEOUT_S)

    def produce(self, key: str, value: str) -> None:
        """Send one message with the delivery settings of contracts/streams.md and wait for the ack."""
        producer = Producer(
            {**self._config, "acks": "all", "enable.idempotence": True, "compression.type": "none"}
        )
        producer.produce(self.topic, key=key, value=value)
        remaining = producer.flush(OPERATION_TIMEOUT_S)
        assert remaining == 0, "message was not acknowledged"

    def consume_one(self) -> tuple[str, str]:
        """Read the first message of the topic from the beginning."""
        consumer = Consumer(
            {
                **self._config,
                "group.id": f"smoke-{uuid.uuid4().hex[:12]}",
                "auto.offset.reset": "earliest",
                "enable.auto.commit": False,
            }
        )
        try:
            consumer.subscribe([self.topic])
            deadline = time.monotonic() + POLL_TIMEOUT_S
            while time.monotonic() < deadline:
                message = consumer.poll(POLL_STEP_S)
                if message is None:
                    continue
                assert message.error() is None, str(message.error())
                key, value = message.key(), message.value()
                assert isinstance(key, bytes) and isinstance(value, bytes)
                return key.decode(), value.decode()
        finally:
            consumer.close()
        raise AssertionError("no message received before the timeout")


def test_produce_and_consume_one_message() -> None:
    trip = KafkaRoundTrip(os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092"))
    trip.create_topic()
    try:
        trip.produce("EURUSD:M1", '{"smoke": true}')

        received = trip.consume_one()

        assert received == ("EURUSD:M1", '{"smoke": true}')
    finally:
        trip.delete_topic()
