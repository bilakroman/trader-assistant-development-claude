"""Process entry point of the supervisor."""

from __future__ import annotations

import logging
import os
import signal
import sys
import threading
import uuid
from collections.abc import Callable, Mapping
from types import FrameType

from confluent_kafka.admin import AdminClient

from adapters.amqp_session import AmqpError, AmqpLinkFactory
from adapters.amqp_status_reporter import AmqpStatusReporter
from adapters.json_logging import JsonLogging
from adapters.kafka_reachability_probe import KafkaReachabilityProbe
from adapters.process_run_launcher import ProcessRunLauncher
from adapters.prometheus_metrics import PrometheusMetrics
from adapters.reconnect_backoff import ReconnectBackoff
from adapters.resilient_amqp_session import ResilientAmqpSession
from adapters.run_command_decoder import RunCommandDecoder
from adapters.system_clock import SystemClock
from adapters.system_pause import SystemPause
from application.errors import ApplicationError
from application.readiness import AllReady
from application.run_monitor import RunMonitor
from application.run_registry import RunRegistry
from application.start_run import StartRun
from application.stop_all_runs import StopAllRuns
from application.stop_run import StopRun
from entrypoints.command_consumer import CommandConsumer
from entrypoints.health_server import HealthServer
from entrypoints.live_run_worker import LiveRunWorker
from entrypoints.settings import HEALTH_PORT, SERVICE_NAME, ConfigurationError, Settings
from entrypoints.strategy_catalog_factory import BuiltInStrategies

CHECK_INTERVAL_S = 0.5
STOP_TIMEOUT_S = 4.0
RABBITMQ_VIRTUAL_HOST = "trader"
CONFIGURATION_EXIT_CODE = 2
FAILURE_EXIT_CODE = 1


class SupervisorMain:
    """Wires the executor, serves commands and health endpoints, stops all runs on SIGTERM."""

    def __init__(
        self, environment: Mapping[str, str], new_instance_id: Callable[[], uuid.UUID] = uuid.uuid4
    ) -> None:
        """Receive the environment and the source of the executor instance id."""
        self._environment = environment
        self._new_instance_id = new_instance_id
        self._stopping = threading.Event()

    def run(self) -> int:
        """Run until SIGTERM or SIGINT; return the process exit code."""
        try:
            settings = Settings.from_environment(self._environment)
        except ConfigurationError as error:
            JsonLogging(SERVICE_NAME, "error").configure()
            logging.getLogger("supervisor").error("invalid configuration: %s", error)
            return CONFIGURATION_EXIT_CODE
        JsonLogging(SERVICE_NAME, settings.log_level).configure()
        logger = logging.getLogger("supervisor")
        try:
            return self._serve(settings, logger)
        except (ConfigurationError, ApplicationError, OSError, AmqpError):
            logger.error("executor failed", exc_info=True)
            return FAILURE_EXIT_CODE

    def _serve(self, settings: Settings, logger: logging.Logger) -> int:
        clock = SystemClock()
        registry = RunRegistry()
        launcher = ProcessRunLauncher(LiveRunWorker(settings), settings.max_live_runs)
        metrics = PrometheusMetrics(
            registry.live_count,
            launcher.counters.events_total,
            launcher.counters.candles_total,
            launcher.counters.version_incidents_total,
        )
        links = AmqpLinkFactory(
            settings.rabbitmq_host,
            settings.rabbitmq_port,
            RABBITMQ_VIRTUAL_HOST,
            settings.rabbitmq_username,
            settings.rabbitmq_password(),
        )
        session = ResilientAmqpSession(links, clock, SystemPause(), ReconnectBackoff(), logger)
        reporter = AmqpStatusReporter(session, self._new_instance_id(), clock, logger)
        stop_all = StopAllRuns(registry, launcher, reporter, STOP_TIMEOUT_S, logger)
        consumer = CommandConsumer(
            session,
            RunCommandDecoder(),
            StartRun(
                registry,
                launcher,
                BuiltInStrategies(settings.market_structure).catalog(),
                reporter,
                metrics,
                logger,
            ),
            StopRun(registry, launcher, reporter, metrics, STOP_TIMEOUT_S),
            metrics,
            logger,
        )
        probe = KafkaReachabilityProbe(AdminClient(settings.kafka_client_config()), clock)
        server = HealthServer(HEALTH_PORT, AllReady([consumer, probe]), metrics.render, metrics)
        monitor = RunMonitor(registry, launcher, reporter, logger)
        signal.signal(signal.SIGTERM, self._request_stop)
        signal.signal(signal.SIGINT, self._request_stop)
        server.start()
        try:
            session.open()
            reporter.announce_started()
            consumer.start()
            logger.info("executor started")
            while not self._stopping.is_set():
                consumer.serve(CHECK_INTERVAL_S)
                monitor.check()
            logger.info("stopping")
            consumer.stop()
        finally:
            self._shutdown(stop_all, session, server)
        return 0

    @staticmethod
    def _shutdown(stop_all: StopAllRuns, session: ResilientAmqpSession, server: HealthServer) -> None:
        try:
            stop_all.execute()
        finally:
            session.close()
            server.stop()

    def _request_stop(self, _signal_number: int, _frame: FrameType | None) -> None:
        self._stopping.set()


def main() -> None:
    """Glue: run the supervisor with the process environment."""
    sys.exit(SupervisorMain(os.environ).run())


if __name__ == "__main__":
    main()
