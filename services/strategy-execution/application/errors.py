"""Application-level error types."""

from __future__ import annotations

from application.run_exit_code import RunExitCode


class ApplicationError(Exception):
    """Base class of errors raised by the application layer and its ports."""


class UnknownStrategyError(ApplicationError):
    """The configured strategy id is not in the catalog."""


class CandleSourceError(ApplicationError):
    """The candle source cannot continue (for example a fatal broker error)."""


class EventPublishError(ApplicationError):
    """An event could not be delivered to the event stream."""


class CapacityReachedError(ApplicationError):
    """The executor already holds as many live runs as it may."""


class RunLaunchError(ApplicationError):
    """The execution unit of a run could not be started."""


class StatusDeliveryError(ApplicationError):
    """A status message was not confirmed by the broker."""


class UnsupportedModeError(ApplicationError):
    """The command asks for a run mode the executor does not execute."""


class TimeframeMismatchError(ApplicationError):
    """The command's timeframe is not the main timeframe of the strategy."""


class TimeframeNotServedError(ApplicationError):
    """`market-data` does not serve the instrument or timeframe asked for."""


class HistoryUnavailableError(ApplicationError):
    """The candle history could not be read."""


class RunAbortedError(ApplicationError):
    """A run ends itself with a failure the supervisor reports with a specific reason."""

    def __init__(self, message: str, exit_code: RunExitCode) -> None:
        """Keep the process exit code that carries the reason to the supervisor."""
        super().__init__(message)
        self.exit_code = exit_code


class StartRejectedError(RunAbortedError):
    """The run cannot start, for example because `market-data` does not serve a declared timeframe."""

    def __init__(self, message: str) -> None:
        """Create the error with the exit code of a rejected start."""
        super().__init__(message, RunExitCode.START_REJECTED)


class DataRewoundError(RunAbortedError):
    """The data source started again while the run was active."""

    def __init__(self, message: str) -> None:
        """Create the error with the exit code of a rewound stream."""
        super().__init__(message, RunExitCode.DATA_REWOUND)


class WarmUpRequestError(ApplicationError):
    """A strategy asked its time-range warm-up for a range the run does not serve."""


class RunConfigurationError(ApplicationError):
    """The run is wired without a collaborator its strategy needs."""
