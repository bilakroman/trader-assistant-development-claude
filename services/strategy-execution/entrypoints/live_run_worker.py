"""Wiring of one run process: Kafka consumer and producer, strategy, run loop."""

from __future__ import annotations

import logging

from confluent_kafka import Consumer, Producer

from adapters.candle_list_reader import CandleListReader
from adapters.candle_message_decoder import CandleMessageDecoder
from adapters.confluent_clients import ConfluentConsumerClient, ConfluentProducerClient
from adapters.event_message_encoder import StrategyEventEncoder
from adapters.imported_candle_range_client import ImportedCandleRangeClient
from adapters.json_logging import JsonLogging
from adapters.kafka_event_publisher import KafkaEventPublisher
from adapters.kafka_live_candle_source import KafkaLiveCandleSource
from adapters.logged_candle_range_history import LoggedCandleRangeHistory
from adapters.market_data_analysis_start import MarketDataAnalysisStart
from adapters.market_data_history_client import MarketDataHistoryClient
from adapters.market_data_http import MarketDataHttp
from adapters.market_data_source_client import MarketDataSourceClient
from adapters.published_candle_range_client import PublishedCandleRangeClient
from adapters.source_mode_range_history import SourceModeRangeHistory
from adapters.system_clock import SystemClock
from application.candle_range_history import CandleRangeHistory
from application.live_supervisor import LiveSupervisor
from application.run_loop import RunLoop
from application.run_metrics import RunMetrics
from application.run_worker import RunWorker
from application.signals import ReadinessSignal, StopSignal
from application.time_range_warm_up_runner import TimeRangeWarmUpRunner
from application.warm_up import WarmUp
from domain.run import Run
from entrypoints.settings import CANDLES_TOPIC, EVENTS_TOPIC, SERVICE_NAME, Settings
from entrypoints.strategy_catalog_factory import BuiltInStrategies

DELIVERY_TIMEOUT_S = 30.0
HISTORY_TIMEOUT_S = 10.0


class LiveRunWorker(RunWorker):
    """Executes a run against the live Kafka streams."""

    def __init__(self, settings: Settings) -> None:
        """Receive the settings; everything else is created inside the child process."""
        self._settings = settings

    def execute(self, run: Run, stop: StopSignal, readiness: ReadinessSignal, metrics: RunMetrics) -> None:
        """Wire the collaborators and run the loop; log and re-raise any failure."""
        JsonLogging(SERVICE_NAME, self._settings.log_level).configure()
        logger = logging.getLogger("run")
        try:
            run.start()
            self._loop(run, stop, readiness, metrics, logger).execute()
        except Exception:
            logger.error("run failed", exc_info=True, extra={"run_id": str(run.run_id)})
            raise

    def _loop(
        self,
        run: Run,
        stop: StopSignal,
        readiness: ReadinessSignal,
        metrics: RunMetrics,
        logger: logging.Logger,
    ) -> RunLoop:
        strategy = (
            BuiltInStrategies(self._settings.market_structure)
            .catalog()
            .create(run.strategy_id, run.parameters)
        )
        consumer = Consumer(
            {
                **self._settings.kafka_client_config(),
                "group.id": f"strategy-run-{run.run_id}",
                "auto.offset.reset": "latest",
                "enable.auto.commit": False,
            }
        )
        producer = Producer(
            {
                **self._settings.kafka_client_config(),
                "acks": "all",
                "enable.idempotence": True,
                # The broker cannot load Snappy's native library (read-only, no-exec /tmp): no compression.
                "compression.type": "none",
            }
        )
        source = KafkaLiveCandleSource(
            ConfluentConsumerClient(consumer),
            CANDLES_TOPIC,
            run.instrument,
            frozenset(timeframe.value for timeframe in (strategy.timeframe, *strategy.extra_timeframes)),
            strategy.delivery,
            CandleMessageDecoder(),
            logger,
        )
        publisher = KafkaEventPublisher(
            ConfluentProducerClient(producer),
            EVENTS_TOPIC,
            StrategyEventEncoder(),
            SystemClock(),
            DELIVERY_TIMEOUT_S,
        )
        http = MarketDataHttp(self._settings.market_data_url, str(run.run_id), HISTORY_TIMEOUT_S)
        reader = CandleListReader(http)
        source_state = MarketDataSourceClient(http)
        range_history = LoggedCandleRangeHistory(
            SourceModeRangeHistory(
                source_state, ImportedCandleRangeClient(reader), PublishedCandleRangeClient(reader)
            ),
            SystemClock(),
            logger,
            str(run.run_id),
        )
        return RunLoop(
            run,
            strategy,
            source,
            self._warm_up(run, reader, source_state, range_history),
            publisher,
            metrics,
            readiness,
            stop,
            logger,
            LiveSupervisor(range_history, SystemClock(), run.instrument),
        )

    @staticmethod
    def _warm_up(
        run: Run,
        reader: CandleListReader,
        source_state: MarketDataSourceClient,
        range_history: CandleRangeHistory,
    ) -> WarmUp:
        by_time = TimeRangeWarmUpRunner(
            range_history, MarketDataAnalysisStart(source_state, SystemClock()), run.instrument
        )
        return WarmUp(MarketDataHistoryClient(reader), run.instrument, by_time)
