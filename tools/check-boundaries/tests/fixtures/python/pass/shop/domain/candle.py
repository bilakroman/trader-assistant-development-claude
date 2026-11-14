"""Candle."""

from dataclasses import dataclass

from shop.domain import money
from . import price


@dataclass(frozen=True)
class Candle:
    """Value object."""

    close: price.Price
    unit: money.Money
