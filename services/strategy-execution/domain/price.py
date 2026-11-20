"""Exact price arithmetic."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class Price:
    """A price whose derived levels keep the number of decimal places of the price itself."""

    value: Decimal

    def times(self, factor: Decimal) -> Decimal:
        """Return `value` x `factor`, rounded half-up to the decimal places of `value`."""
        places = max(0, -int(self.value.as_tuple().exponent))
        return (self.value * factor).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
