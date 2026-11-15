"""Application-level error types."""


class ApplicationError(Exception):
    """Base class of errors raised by the application layer and its ports."""


class UnknownStrategyError(ApplicationError):
    """The configured strategy id is not in the catalog."""


class CandleSourceError(ApplicationError):
    """The candle source cannot continue (for example a fatal broker error)."""


class EventPublishError(ApplicationError):
    """An event could not be delivered to the event stream."""
