"""Domain-specific error types."""


class DomainError(Exception):
    """Base class of all errors raised by the domain layer."""


class InvalidCandleError(DomainError):
    """A candle violates one of its invariants."""


class InvalidEventError(DomainError):
    """A strategy event or one of its parts violates an invariant."""


class InvalidRunTransitionError(DomainError):
    """A run was asked to change state in a way its life cycle does not allow."""


class InvalidStrategyConfigurationError(DomainError):
    """A strategy was configured with parameters it cannot work with."""


class UndeclaredTimeframeError(DomainError):
    """A strategy asked its context for a timeframe it did not declare."""


class StreamRewoundError(DomainError):
    """A closed candle of a stream is earlier than the previous one: the data source started again."""


class InvalidHistoryRequestError(DomainError):
    """A history request of a time-range warm-up has invalid bounds."""
