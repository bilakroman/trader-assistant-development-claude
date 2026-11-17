"""Readiness condition: the Kafka broker answers an authenticated metadata request."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Protocol

from confluent_kafka import KafkaException

from application.clock import Clock
from application.readiness import ReadinessCheck

METADATA_TIMEOUT_S = 3.0
RESULT_VALIDITY = timedelta(seconds=5)


class KafkaMetadataClient(Protocol):
    """The admin call the probe uses."""

    def list_topics(self, *, timeout: float) -> object:
        """Fetch cluster metadata."""
        ...


class KafkaReachabilityProbe(ReadinessCheck):
    """Asks the broker for metadata, at most once per validity period."""

    def __init__(self, client: KafkaMetadataClient, clock: Clock) -> None:
        """Receive the client and the clock."""
        self._client = client
        self._clock = clock
        self._lock = threading.Lock()
        self._checked_at: datetime | None = None
        self._reachable = False

    def is_ready(self) -> bool:
        """Tell whether the broker answered recently."""
        with self._lock:
            now = self._clock.now()
            if self._checked_at is None or now - self._checked_at >= RESULT_VALIDITY:
                self._reachable = self._ask()
                self._checked_at = now
            return self._reachable

    def _ask(self) -> bool:
        try:
            self._client.list_topics(timeout=METADATA_TIMEOUT_S)
        except KafkaException:
            return False
        return True
