"""The look of the markers of the module (MS-43 .. MS-45; ws-protocol.md, Marker presentation)."""

from __future__ import annotations

from dataclasses import dataclass

from domain.market_structure.values import Side

HIGH_SYMBOL = "▽"
LOW_SYMBOL = "△"
TREND_SYMBOL = "●"
LEVEL_COLOR = "#1E88E5"
LIQUIDITY_COLOR = "#FB8C00"
TREND_COLOR = "#FDD835"
LEVEL_GROUP = "levels.regular"
LIQUIDITY_GROUP = "levels.liquidity"
TREND_GROUP = "trends"


@dataclass(frozen=True)
class MarkerAppearance:
    """What a `create` carries: symbol, position (None = not sent), colour and group.

    `update` and `hide` carry none, so that the marker keeps what it was created with.
    """

    symbol: str
    position: str | None
    color: str
    group: str

    @classmethod
    def level(cls, side: Side) -> MarkerAppearance:
        """Return the look of a level of `side`."""
        return cls._at(side, LEVEL_COLOR, LEVEL_GROUP)

    @classmethod
    def liquidity(cls, side: Side) -> MarkerAppearance:
        """Return the look of an external or internal liquidity or a candidate at a `side`."""
        return cls._at(side, LIQUIDITY_COLOR, LIQUIDITY_GROUP)

    @classmethod
    def trend(cls) -> MarkerAppearance:
        """Return the look of a trend and of a trend break."""
        return cls(TREND_SYMBOL, None, TREND_COLOR, TREND_GROUP)

    @classmethod
    def _at(cls, side: Side, color: str, group: str) -> MarkerAppearance:
        if side is Side.HIGH:
            return cls(HIGH_SYMBOL, "above", color, group)
        return cls(LOW_SYMBOL, "below", color, group)
