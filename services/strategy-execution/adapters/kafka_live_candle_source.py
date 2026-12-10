"""Kafka adapter of the `CandleSource` port, starting at the latest offset."""

from __future__ import annotations

import logging

from confluent_kafka import TopicPartition

from adapters.candle_message_decoder import CandleMessageDecoder, MalformedMessageError
from adapters.kafka_clients import KafkaConsumerClient, KafkaRecord
from application.candle_source import CandleSource
from application.errors import CandleSourceError
from domain.candle import Candle
from domain.candle_delivery import CandleDelivery

WATERMARK_TIMEOUT_S = 10.0


class KafkaLiveCandleSource(CandleSource):
    """Passes the candles of the run's keys; drops other keys and malformed messages.

    `candle.updated` versions are passed only to a strategy that declared `CandleDelivery.EVERY_VERSION`,
    in the order of the topic; otherwise they are dropped. Duplicates and rewinds are judged by the run,
    which knows the warm-up. Commits after processing.
    """

    def __init__(
        self,
        consumer: KafkaConsumerClient,
        topic: str,
        instrument: str,
        timeframes: frozenset[str],
        delivery: CandleDelivery,
        decoder: CandleMessageDecoder,
        logger: logging.Logger,
    ) -> None:
        """Subscribe to the topic; positions are set to the end of the log when assigned."""
        self._consumer = consumer
        self._topic = topic
        self._instrument = instrument
        self._timeframes = timeframes
        self._delivery = delivery
        self._decoder = decoder
        self._logger = logger
        self._assigned = False
        self._pending: KafkaRecord | None = None
        consumer.subscribe([topic], on_assign=self._on_assign)

    def poll(self, timeout_s: float) -> Candle | None:
        """Return the next admitted candle version, or None."""
        record = self._consumer.poll(timeout_s)
        if record is None:
            return None
        if record.error() is not None:
            self._handle_error(record)
            return None
        candle = self._decode(record)
        if candle is None or not self._is_wanted(candle):
            self._commit(record)
            return None
        self._pending = record
        return candle

    def acknowledge(self) -> None:
        """Commit the offset of the candle returned last."""
        if self._pending is not None:
            self._commit(self._pending)
            self._pending = None

    def has_partition_assignment(self) -> bool:
        """Tell whether the partition is assigned and positioned at the end of the log."""
        return self._assigned

    def close(self) -> None:
        """Leave the consumer group."""
        self._consumer.close()

    def _on_assign(self, _consumer: object, partitions: list[TopicPartition]) -> None:
        # An explicit position avoids a race between the lazy "latest" reset and the first candles.
        for partition in partitions:
            offsets = self._consumer.get_watermark_offsets(partition, timeout=WATERMARK_TIMEOUT_S)
            if offsets is not None:
                partition.offset = offsets[1]
        self._consumer.assign(partitions)
        self._assigned = True

    def _is_wanted(self, candle: Candle) -> bool:
        if not candle.is_closed and not self._delivery.passes_versions():
            return False
        return candle.instrument == self._instrument and candle.timeframe in self._timeframes

    def _decode(self, record: KafkaRecord) -> Candle | None:
        value = record.value()
        raw = value.encode("utf-8") if isinstance(value, str) else value
        try:
            return self._decoder.decode(raw or b"")
        except MalformedMessageError as error:
            self._logger.error(
                "malformed candle message skipped: %s",
                error,
                extra={"topic": record.topic(), "partition": record.partition(), "offset": record.offset()},
            )
            return None

    def _handle_error(self, record: KafkaRecord) -> None:
        error = record.error()
        if error is not None and error.fatal():
            raise CandleSourceError(str(error))
        self._logger.warning("consumer error: %s", error)

    def _commit(self, record: KafkaRecord) -> None:
        topic, partition, offset = record.topic(), record.partition(), record.offset()
        if topic is None or partition is None or offset is None:
            return
        self._consumer.commit(offsets=[TopicPartition(topic, partition, offset + 1)], asynchronous=False)
