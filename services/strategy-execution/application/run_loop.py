"""The run loop: subscribe and buffer, warm up, apply, then candles in and published events out."""

from __future__ import annotations

import logging
from collections.abc import Callable

from application.candle_metrics import TimeframeRole
from application.candle_source import CandleSource
from application.errors import DataRewoundError, RunConfigurationError
from application.event_publisher import EventPublisher
from application.live_supervisor import LiveSupervisor
from application.run_metrics import RunMetrics
from application.signals import ReadinessSignal, StopSignal
from application.warm_up import WarmUp
from domain.candle import Candle
from domain.candle_windows import CandleWindows
from domain.errors import StreamRewoundError
from domain.event_draft import EventDraft
from domain.live_supervision import LiveSupervision
from domain.run import Run
from domain.strategy import Strategy
from domain.strategy_context import StrategyContext
from domain.stream_progress import StreamProgress

POLL_TIMEOUT_S = 1.0


class RunLoop:
    """Feeds the candles the strategy declared to it, assigns identifiers and publishes the events."""

    def __init__(
        self,
        run: Run,
        strategy: Strategy,
        source: CandleSource,
        warm_up: WarmUp,
        publisher: EventPublisher,
        metrics: RunMetrics,
        readiness: ReadinessSignal,
        stop: StopSignal,
        logger: logging.Logger,
        supervisor: LiveSupervisor | None = None,
    ) -> None:
        """Receive all collaborators; `supervisor` serves a strategy with a live supervision (else unused)."""
        self._run = run
        self._strategy = strategy
        self._source = source
        self._warm_up = warm_up
        self._publisher = publisher
        self._metrics = metrics
        self._readiness = readiness
        self._stop = stop
        self._logger = logger
        self._windows = CandleWindows(strategy.history)
        self._context = StrategyContext(self._windows)
        self._progress = StreamProgress()
        self._supervisor = supervisor
        self._supervision: LiveSupervision | None = strategy.live_supervision()
        if self._supervision is not None and supervisor is None:
            raise RunConfigurationError(f"{strategy.id} needs a live supervisor")

    def execute(self) -> None:
        """Start up, then process candles until a stop is requested; always release the ports."""
        try:
            if self._start_up():
                self._process_live()
        finally:
            self._source.close()
            self._publisher.close()

    def _start_up(self) -> bool:
        """Subscribe and buffer, warm up, publish its drafts, apply the buffer; False on an early stop."""
        buffered = self._subscribe_and_buffer()
        if buffered is None:
            return False
        outcome = self._warm_up.fill(self._strategy, self._windows, self._progress)
        self._logger.info(
            "warm-up done",
            extra={
                "run_id": str(self._run.run_id),
                "candles": outcome.candles,
                "events": len(outcome.drafts),
            },
        )
        for draft in outcome.drafts:
            self._publish(draft)
        for candle in buffered:
            self._apply(candle, self._progress.admit_buffered)
        self._source.acknowledge()
        self._readiness.mark_ready()
        return True

    def _subscribe_and_buffer(self) -> list[Candle] | None:
        buffered: list[Candle] = []
        while not self._source.has_partition_assignment():
            if self._stop.is_set():
                return None
            candle = self._source.poll(POLL_TIMEOUT_S)
            if candle is not None:
                buffered.append(candle)
        return buffered

    def _process_live(self) -> None:
        while not self._stop.is_set():
            candle = self._source.poll(POLL_TIMEOUT_S)
            if candle is None:
                self._idle()
                continue
            self._apply(candle, self._progress.admit)
            self._source.acknowledge()

    def _apply(self, candle: Candle, admit: Callable[[Candle], bool]) -> None:
        try:
            if not admit(candle):
                return
        except StreamRewoundError as error:
            self._logger.error("stream rewound: %s", error, extra={"run_id": str(self._run.run_id)})
            raise DataRewoundError(str(error)) from error
        if candle.is_closed:
            self._windows.add(candle)
            self._metrics.candle_processed(self._role(candle))
        if not self._strategy.receives(candle):
            return
        for draft in self._strategy.on_candle(candle, self._context):
            self._publish(draft)
        if self._supervision is not None and self._supervisor is not None:
            for draft in self._supervisor.after_candle(self._supervision):
                self._publish(draft)
            self._report_versions(self._supervision)

    def _idle(self) -> None:
        if self._supervision is None or self._supervisor is None:
            return
        for draft in self._supervisor.on_idle(self._supervision):
            self._publish(draft)
        self._report_versions(self._supervision)

    def _report_versions(self, supervision: LiveSupervision) -> None:
        for incident in supervision.version_incidents():
            self._metrics.version_incident(incident.kind, incident.timeframe)
            self._logger.info(
                "version incident",
                extra={
                    "run_id": str(self._run.run_id),
                    "kind": incident.kind.value,
                    "timeframe": incident.timeframe.value,
                    "minute": incident.minute.isoformat(),
                },
            )

    def _role(self, candle: Candle) -> TimeframeRole:
        return TimeframeRole.MAIN if candle.timeframe == self._strategy.timeframe else TimeframeRole.EXTRA

    def _publish(self, draft: EventDraft) -> None:
        event = self._run.assign(draft)
        self._publisher.publish(event)
        self._metrics.event_published()
        self._logger.info("event published", extra={"run_id": str(event.run_id), "sequence": event.sequence})
