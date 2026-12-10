"""Errors of the market structure module."""

from domain.errors import DomainError


class MarketStructureError(DomainError):
    """Base class of the errors of the market structure module."""


class InvalidMarkupInputError(MarketStructureError):
    """A candle version or a minute cannot be taken into the markup."""


class InvalidThresholdError(MarketStructureError):
    """A reversal threshold or its settings cannot be used."""
