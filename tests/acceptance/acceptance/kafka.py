"""Kafka access of the acceptance client: observing topics and publishing test messages."""

from __future__ import annotations

import json
import threading
import time
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Any

from confluent_kafka import OFFSET_BEGINNING, Consumer, KafkaError, Message, Producer, TopicPartition

from acceptance.account import SecretFiles
from acceptance.contracts import ContractKind, ContractValidator, ContractViolationError
from acceptance.jsontypes import JsonObject

METADATA_TIMEOUT_S = 10.0
POLL_TIMEOUT_S = 0.2
JOIN_TIMEOUT_S = 5.0
FLUSH_TIMEOUT_S = 10.0


@dataclass(frozen=True)
class KafkaCredentials:
    """A SCRAM account of the test stack."""

    username: str
    password: str

    @classmethod
    def of_account(cls, username: str, secret_file: str) -> KafkaCredentials:
        """The account `username` whose password is in the secret file of the test stack."""
        return cls(username, SecretFiles.from_environment().read(secret_file))

    @classmethod
    def admin(cls) -> KafkaCredentials:
        """The administrator account, used by the harness to observe topics."""
        return cls.of_account("admin", "kafka_admin_password")

    def client_config(self) -> dict[str, str]:
        """librdkafka settings for SASL_PLAINTEXT with SCRAM-SHA-512."""
        return {
            "security.protocol": "SASL_PLAINTEXT",
            "sasl.mechanism": "SCRAM-SHA-512",
            "sasl.username": self.username,
            "sasl.password": self.password,
        }


@dataclass(frozen=True)
class KafkaRecord:
    """A consumed message with its position."""

    topic: str
    partition: int
    offset: int
    key: str | None
    value: bytes
    received_at: float = 0.0


@dataclass(frozen=True)
class ParsedMessage:
    """A consumed message that is valid JSON and valid against its schema."""

    record: KafkaRecord
    body: JsonObject

    @property
    def payload(self) -> JsonObject:
        """The payload object of the message."""
        payload: JsonObject = self.body["payload"]
        return payload


@dataclass(frozen=True)
class PublishedMessage:
    """Result of publishing a message."""

    topic: str
    offset: int


class TopicTap:
    """Collects the messages of a topic in a background thread, from a deterministic start position."""

    def __init__(
        self,
        bootstrap: str,
        topic: str,
        *,
        from_beginning: bool,
        credentials: KafkaCredentials | None = None,
    ) -> None:
        """Observe topic; from_beginning reads the retained history, otherwise only new messages."""
        self._credentials = credentials or KafkaCredentials.admin()
        self._bootstrap = bootstrap
        self._topic = topic
        self._from_beginning = from_beginning
        self._records: list[KafkaRecord] = []
        self._errors: list[str] = []
        self._backlog = 0
        self._lock = threading.Lock()
        self._stopped = threading.Event()
        self._thread: threading.Thread | None = None
        self._consumer: Consumer | None = None

    def start(self) -> None:
        """Assign explicit offsets, so that no message after this call is missed, and start reading."""
        consumer = Consumer(
            {
                "bootstrap.servers": self._bootstrap,
                "group.id": f"acceptance-{uuid.uuid4()}",
                "enable.auto.commit": False,
                "auto.offset.reset": "earliest",
                **self._credentials.client_config(),
            }
        )
        partitions = sorted(
            consumer.list_topics(self._topic, timeout=METADATA_TIMEOUT_S).topics[self._topic].partitions
        )
        assignments = []
        self._backlog = 0
        for partition in partitions:
            low, high = consumer.get_watermark_offsets(
                TopicPartition(self._topic, partition), timeout=METADATA_TIMEOUT_S
            )
            self._backlog += high - low if self._from_beginning else 0
            assignments.append(
                TopicPartition(self._topic, partition, OFFSET_BEGINNING if self._from_beginning else high)
            )
        consumer.assign(assignments)
        self._consumer = consumer
        self._thread = threading.Thread(target=self._read_loop, name=f"tap-{self._topic}", daemon=True)
        self._thread.start()

    @property
    def backlog(self) -> int:
        """Messages that were in the topic when reading from the beginning started."""
        return self._backlog

    def stop(self) -> None:
        """Stop reading and release the consumer."""
        self._stopped.set()
        if self._thread is not None:
            self._thread.join(JOIN_TIMEOUT_S)
        if self._consumer is not None:
            self._consumer.close()
            self._consumer = None

    def records(self) -> list[KafkaRecord]:
        """Snapshot of everything consumed so far."""
        with self._lock:
            return list(self._records)

    def errors(self) -> list[str]:
        """Consumer errors seen so far."""
        with self._lock:
            return list(self._errors)

    def _read_loop(self) -> None:
        consumer = self._consumer
        if consumer is None:
            return
        while not self._stopped.is_set():
            message = consumer.poll(POLL_TIMEOUT_S)
            if message is None:
                continue
            error = message.error()
            if error is not None:
                if error.code() != KafkaError._PARTITION_EOF:
                    with self._lock:
                        self._errors.append(str(error))
                continue
            with self._lock:
                self._records.append(self._to_record(message))

    @staticmethod
    def _to_record(message: Message) -> KafkaRecord:
        raw_key = message.key()
        raw_value = message.value()
        key = raw_key.decode("utf-8") if isinstance(raw_key, bytes) else None
        value = raw_value if isinstance(raw_value, bytes) else b""
        return KafkaRecord(
            message.topic() or "",
            message.partition() or 0,
            message.offset() or 0,
            key,
            value,
            time.monotonic(),
        )


class ValidatedView:
    """Incrementally parses and validates what a tap has collected."""

    def __init__(
        self,
        tap: TopicTap,
        kind: ContractKind,
        validator: ContractValidator,
        *,
        known_invalid_offsets: Collection[int] = (),
    ) -> None:
        """Validate records of tap as kind; known_invalid_offsets were published invalid on purpose."""
        self._tap = tap
        self._kind = kind
        self._validator = validator
        self._skip = frozenset(known_invalid_offsets)
        self._parsed: list[ParsedMessage] = []
        self._cursor = 0

    def refresh(self) -> list[ParsedMessage]:
        """Validate the records that arrived since the last call; return all parsed messages."""
        records = self._tap.records()
        for record in records[self._cursor :]:
            if record.offset in self._skip:
                continue
            self._parsed.append(ParsedMessage(record, self._decode(record)))
        self._cursor = len(records)
        return list(self._parsed)

    def _decode(self, record: KafkaRecord) -> JsonObject:
        source = f"kafka:{record.topic}"
        try:
            body: JsonObject = json.loads(record.value.decode("utf-8"))
        except ValueError as error:
            raise ContractViolationError(
                f"{source} offset {record.offset}: not UTF-8 JSON ({error})"
            ) from error
        self._validator.validate(self._kind, body, source)
        return body


class KafkaPublisher:
    """Publishes test messages."""

    def __init__(self, bootstrap: str, credentials: KafkaCredentials | None = None) -> None:
        """Connect lazily to bootstrap with the given account (default: administrator)."""
        account = credentials or KafkaCredentials.admin()
        self._producer = Producer({"bootstrap.servers": bootstrap, "acks": "all", **account.client_config()})

    def publish(self, topic: str, key: str, value: bytes) -> PublishedMessage:
        """Publish one message and return its offset; a refusal by the broker raises AssertionError."""
        outcome: dict[str, Any] = {}

        def on_delivery(error: object, message: Message) -> None:
            outcome["error"] = error
            outcome["offset"] = message.offset()

        self._producer.produce(topic, value=value, key=key.encode("utf-8"), on_delivery=on_delivery)
        self._producer.flush(FLUSH_TIMEOUT_S)
        if outcome.get("error") is not None or outcome.get("offset") is None:
            raise AssertionError(f"publishing to {topic} failed: {outcome}")
        return PublishedMessage(topic, int(outcome["offset"]))

    def publish_all(self, topic: str, items: Sequence[tuple[str, bytes]]) -> None:
        """Publish (key, value) messages in order and wait for all; a refusal raises AssertionError."""
        failures: list[str] = []

        def on_delivery(error: object, message: Message) -> None:
            if error is not None:
                failures.append(str(error))

        for key, value in items:
            while True:
                try:
                    self._producer.produce(
                        topic, value=value, key=key.encode("utf-8"), on_delivery=on_delivery
                    )
                    break
                except BufferError:
                    self._producer.poll(POLL_TIMEOUT_S)
            self._producer.poll(0)
        remaining = self._producer.flush(FLUSH_TIMEOUT_S)
        if failures or remaining:
            raise AssertionError(
                f"publishing to {topic} failed: {failures[:3]} ({remaining} messages not delivered)"
            )


class TopicWatermark:
    """The end offsets of a topic, to prove that nothing was published between two moments."""

    def __init__(self, bootstrap: str, topic: str, credentials: KafkaCredentials | None = None) -> None:
        """Read the offsets of topic from bootstrap with the given account (default: administrator)."""
        self._credentials = credentials or KafkaCredentials.admin()
        self._bootstrap = bootstrap
        self._topic = topic

    def end(self) -> int:
        """The sum of the high watermarks of the partitions."""
        consumer = Consumer(
            {
                "bootstrap.servers": self._bootstrap,
                "group.id": f"acceptance-{uuid.uuid4()}",
                **self._credentials.client_config(),
            }
        )
        try:
            partitions = (
                consumer.list_topics(self._topic, timeout=METADATA_TIMEOUT_S).topics[self._topic].partitions
            )
            return sum(
                consumer.get_watermark_offsets(
                    TopicPartition(self._topic, partition), timeout=METADATA_TIMEOUT_S
                )[1]
                for partition in partitions
            )
        finally:
            consumer.close()
