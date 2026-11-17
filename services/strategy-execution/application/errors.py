"""Application-level error types."""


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
