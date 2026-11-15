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

from adapters.json_logging import JsonLogging
from adapters.process_run_launcher import ProcessRunLauncher
from application.errors import UnknownStrategyError
from application.run_supervisor import RunSupervisor
from domain.run import Run
from entrypoints.health_server import HealthServer
from entrypoints.live_run_worker import LiveRunWorker
from entrypoints.settings import HEALTH_PORT, SERVICE_NAME, ConfigurationError, Settings
from entrypoints.strategy_catalog_factory import BuiltInStrategies

CHECK_INTERVAL_S = 0.5
STOP_TIMEOUT_S = 8.0
CONFIGURATION_EXIT_CODE = 2


class SupervisorMain:
    """Creates one run, launches it, serves health endpoints and stops on SIGTERM."""

    def __init__(
        self, environment: Mapping[str, str], new_run_id: Callable[[], uuid.UUID] = uuid.uuid4
    ) -> None:
        """Receive the environment and the source of run ids."""
        self._environment = environment
        self._new_run_id = new_run_id
        self._stopping = threading.Event()

    def run(self) -> int:
        """Run until SIGTERM or SIGINT; return the process exit code."""
        try:
            settings = Settings.from_environment(self._environment)
            JsonLogging(SERVICE_NAME, settings.log_level).configure()
            catalog = BuiltInStrategies().catalog()
            catalog.require(settings.strategy_id)
        except (ConfigurationError, UnknownStrategyError) as error:
            JsonLogging(SERVICE_NAME, "error").configure()
            logging.getLogger("supervisor").error("invalid configuration: %s", error)
            return CONFIGURATION_EXIT_CODE
        logger = logging.getLogger("supervisor")
        run = Run(self._new_run_id(), settings.strategy_id, settings.instrument, settings.timeframe, {})
        supervisor = RunSupervisor(run, ProcessRunLauncher(LiveRunWorker(settings)), logger)
        server = HealthServer(HEALTH_PORT, supervisor.is_ready)
        signal.signal(signal.SIGTERM, self._request_stop)
        signal.signal(signal.SIGINT, self._request_stop)
        server.start()
        supervisor.start()
        while not self._stopping.wait(CHECK_INTERVAL_S):
            supervisor.check()
        logger.info("stopping")
        supervisor.stop(STOP_TIMEOUT_S)
        server.stop()
        return 0

    def _request_stop(self, _signal_number: int, _frame: FrameType | None) -> None:
        self._stopping.set()


def main() -> None:
    """Glue: run the supervisor with the process environment."""
    sys.exit(SupervisorMain(os.environ).run())


if __name__ == "__main__":
    main()
