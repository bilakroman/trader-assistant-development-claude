"""Thin wrappers that present confluent-kafka clients through the structural views of `kafka_clients`."""

from __future__ import annotations

from collections.abc import Callable

from confluent_kafka import Consumer, Producer, TopicPartition

from adapters.kafka_clients import KafkaConsumerClient, KafkaProducerClient, KafkaRecord


class ConfluentConsumerClient(KafkaConsumerClient):
    """A confluent-kafka `Consumer` as a `KafkaConsumerClient`."""

    def __init__(self, consumer: Consumer) -> None:
        """Wrap the consumer."""
        self._consumer = consumer

    def subscribe(self, topics: list[str], on_assign: Callable[..., None]) -> None:
        """Join the group."""
        self._consumer.subscribe(topics, on_assign=on_assign)

    def assign(self, partitions: list[TopicPartition]) -> None:
        """Set the partitions and their start offsets."""
        self._consumer.assign(partitions)

    def get_watermark_offsets(self, partition: TopicPartition, timeout: float) -> tuple[int, int] | None:
        """Return (low, high) offsets."""
        return self._consumer.get_watermark_offsets(partition, timeout=timeout)

    def poll(self, timeout: float) -> KafkaRecord | None:
        """Wait for the next record."""
        return self._consumer.poll(timeout)

    def commit(self, *, offsets: list[TopicPartition], asynchronous: bool) -> object:
        """Commit offsets synchronously or not."""
        if asynchronous:
            return self._consumer.commit(offsets=offsets, asynchronous=True)
        return self._consumer.commit(offsets=offsets, asynchronous=False)

    def close(self) -> None:
        """Leave the group."""
        self._consumer.close()


class ConfluentProducerClient(KafkaProducerClient):
    """A confluent-kafka `Producer` as a `KafkaProducerClient`."""

    def __init__(self, producer: Producer) -> None:
        """Wrap the producer."""
        self._producer = producer

    def produce(self, topic: str, value: bytes, key: bytes, on_delivery: Callable[..., None]) -> None:
        """Queue a message."""
        self._producer.produce(topic, value=value, key=key, on_delivery=on_delivery)

    def flush(self, timeout: float) -> int:
        """Wait for delivery; return the number of undelivered messages."""
        return self._producer.flush(timeout)
