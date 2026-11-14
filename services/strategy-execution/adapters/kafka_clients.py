"""Minimal structural views of the confluent-kafka clients, so adapters can be tested with fakes."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from confluent_kafka import KafkaError, TopicPartition


class KafkaRecord(Protocol):
    """A consumed record."""

    def topic(self) -> str | None:
        """Topic name."""
        ...

    def partition(self) -> int | None:
        """Partition number."""
        ...

    def offset(self) -> int | None:
        """Offset in the partition."""
        ...

    def value(self) -> bytes | str | None:
        """Payload."""
        ...

    def error(self) -> KafkaError | None:
        """Error attached to the record, if any."""
        ...


class KafkaConsumerClient(Protocol):
    """The consumer calls the candle source uses."""

    def subscribe(self, topics: list[str], on_assign: Callable[..., None]) -> None:
        """Join the group."""
        ...

    def assign(self, partitions: list[TopicPartition]) -> None:
        """Set the partitions and their start offsets."""
        ...

    def get_watermark_offsets(self, partition: TopicPartition, timeout: float) -> tuple[int, int] | None:
        """Return (low, high) offsets."""
        ...

    def poll(self, timeout: float) -> KafkaRecord | None:
        """Wait for the next record."""
        ...

    def commit(self, *, offsets: list[TopicPartition], asynchronous: bool) -> object:
        """Commit offsets."""
        ...

    def close(self) -> None:
        """Leave the group."""
        ...


class KafkaProducerClient(Protocol):
    """The producer calls the event publisher uses."""

    def produce(self, topic: str, value: bytes, key: bytes, on_delivery: Callable[..., None]) -> None:
        """Queue a message."""
        ...

    def flush(self, timeout: float) -> int:
        """Wait for delivery; return the number of undelivered messages."""
        ...
