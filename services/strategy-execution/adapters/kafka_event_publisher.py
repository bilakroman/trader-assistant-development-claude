"""Kafka adapter of the `EventPublisher` port."""

from __future__ import annotations

from adapters.event_message_encoder import StrategyEventEncoder
from adapters.kafka_clients import KafkaProducerClient
from application.clock import Clock
from application.errors import EventPublishError
from application.event_publisher import EventPublisher
from domain.run import StrategyEvent


class KafkaEventPublisher(EventPublisher):
    """Publishes with key = run_id and waits for the broker acknowledgement of every event.

    The producer is configured by the caller with `acks=all` and idempotence.
    """

    def __init__(
        self,
        producer: KafkaProducerClient,
        topic: str,
        encoder: StrategyEventEncoder,
        clock: Clock,
        delivery_timeout_s: float,
    ) -> None:
        """Receive the producer and its collaborators."""
        self._producer = producer
        self._topic = topic
        self._encoder = encoder
        self._clock = clock
        self._delivery_timeout_s = delivery_timeout_s
        self._failure: str | None = None

    def publish(self, event: StrategyEvent) -> None:
        """Send the event and wait for its acknowledgement."""
        self._failure = None
        self._producer.produce(
            self._topic,
            value=self._encoder.encode(event, self._clock.now()),
            key=str(event.run_id).encode("utf-8"),
            on_delivery=self._on_delivery,
        )
        undelivered = self._producer.flush(self._delivery_timeout_s)
        if self._failure is not None:
            raise EventPublishError(self._failure)
        if undelivered:
            raise EventPublishError("event was not acknowledged before the timeout")

    def close(self) -> None:
        """Flush what is still queued."""
        self._producer.flush(self._delivery_timeout_s)

    def _on_delivery(self, error: object, _message: object) -> None:
        if error is not None:
            self._failure = str(error)
