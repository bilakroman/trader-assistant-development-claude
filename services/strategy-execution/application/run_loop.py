"""The run loop: closed candles in, published events out."""

from __future__ import annotations

import logging

from application.candle_source import CandleSource
from application.event_metrics import EventMetrics
from application.event_publisher import EventPublisher
from application.signals import ReadinessSignal, StopSignal
from domain.run import Run
from domain.strategy import Strategy

POLL_TIMEOUT_S = 1.0


class RunLoop:
    """Feeds closed candles to the strategy, assigns identifiers and publishes the events."""

    def __init__(
        self,
        run: Run,
        strategy: Strategy,
        source: CandleSource,
        publisher: EventPublisher,
        metrics: EventMetrics,
        readiness: ReadinessSignal,
        stop: StopSignal,
        logger: logging.Logger,
    ) -> None:
        """Receive all collaborators."""
        self._run = run
        self._strategy = strategy
        self._source = source
        self._publisher = publisher
        self._metrics = metrics
        self._readiness = readiness
        self._stop = stop
        self._logger = logger
        self._announced = False

    def execute(self) -> None:
        """Process candles until a stop is requested; always release the ports."""
        try:
            while not self._stop.is_set():
                candle = self._source.poll(POLL_TIMEOUT_S)
                self._announce_readiness()
                if candle is None:
                    continue
                for draft in self._strategy.on_candle(candle):
                    event = self._run.assign(draft)
                    self._publisher.publish(event)
                    self._metrics.event_published()
                    self._logger.info(
                        "event published",
                        extra={"run_id": str(event.run_id), "sequence": event.sequence},
                    )
                self._source.acknowledge()
        finally:
            self._source.close()
            self._publisher.close()

    def _announce_readiness(self) -> None:
        if self._announced or not self._source.has_partition_assignment():
            return
        self._announced = True
        self._readiness.mark_ready()
