"""Unit tests of the markup of one timeframe on small hand-made streams (MS-5 .. MS-18, MS-22, NC-I7-02)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from domain.candle import Candle
from domain.market_structure.changes import (
    CandidateMoved,
    CandidateReset,
    EraseKindChanged,
    ExternalMoved,
    InternalFixed,
    LevelErased,
    LevelFixed,
    MarkupChange,
    PairClosed,
    PairOpened,
    TrendBreak,
    TrendSet,
)
from domain.market_structure.errors import InvalidMarkupInputError
from domain.market_structure.level import StoredLevel
from domain.market_structure.liquidity import LiquidityState
from domain.market_structure.pairs import Internal, Pair
from domain.market_structure.threshold import AtrSettings, AtrThreshold, FixedThreshold, ReversalThreshold
from domain.market_structure.timeframe_markup import MarkupState, TimeframeMarkup
from domain.market_structure.values import EraseKind, PricePoint, Side, TrendDirection
from domain.timeframe import Timeframe

BASE = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)
D = Decimal
HIGH, LOW = Side.HIGH, Side.LOW
TOUCH, CROSS = EraseKind.TOUCH, EraseKind.CROSS
DOWN, UP = TrendDirection.DOWN, TrendDirection.UP

# One price per H1 candle, threshold 50: the scheme the comments of `scheme_changes` explain.
SCHEME = ["1000", "1100", "1040", "1000", "1060", "1080", "1020", "990", "950", "1010",
          "960", "1010", "1030", "1020", "940", "1031"]  # fmt: skip


def t(hour: int) -> datetime:
    return BASE + timedelta(hours=hour)


def h1(hour: int, high: str, low: str, close: str, *, closed: bool = False) -> Candle:
    return Candle("EURUSD", "H1", t(hour), D(low), D(high), D(low), D(close), closed, 1)


def flat(hour: int, price: str) -> Candle:
    return h1(hour, price, price, price, closed=True)


def markup(threshold: str = "50") -> TimeframeMarkup:
    return TimeframeMarkup(Timeframe.H1, FixedThreshold(D(threshold)))


def feed(target: TimeframeMarkup, prices: list[str]) -> list[tuple[MarkupChange, ...]]:
    return [target.on_version(flat(hour, price), t(hour)) for hour, price in enumerate(prices)]


def scheme_changes() -> list[tuple[MarkupChange, ...]]:
    return feed(markup(), SCHEME)


def test_scheme_levels_before_the_first_trend() -> None:
    changes = scheme_changes()

    assert changes[:7] == [
        (),  # 1000: the first price is the current high
        (),  # 1100: the high rises
        (LevelFixed(HIGH, D(1100), t(1)),),  # 1040: back by 60 -> high fixed, searching a low
        (),  # 1000: the low falls
        (LevelFixed(LOW, D(1000), t(3)),),  # 1060
        (),  # 1080
        (LevelFixed(HIGH, D(1080), t(5)),),  # 1020
    ]


def test_scheme_first_trend_takes_the_high_the_move_started_from_as_the_internal() -> None:
    changes = scheme_changes()

    assert changes[7] == (
        LevelErased(LOW, D(1000), t(3), CROSS),
        TrendSet(DOWN),
        ExternalMoved(D(990), t(7)),
        InternalFixed(D(1080), t(5)),
        PairOpened(D(1080), t(5)),
    )
    assert changes[8] == (ExternalMoved(D(950), t(8)),)


def test_scheme_rollback_touch_candidate_and_cross() -> None:
    changes = scheme_changes()

    assert changes[9] == (LevelFixed(LOW, D(950), t(8)),)
    assert changes[10] == (LevelFixed(HIGH, D(1010), t(9)),)
    assert changes[11] == (
        LevelErased(HIGH, D(1010), t(9), TOUCH),
        LevelFixed(LOW, D(960), t(10)),
        CandidateMoved(D(1010), t(11)),
    )
    assert changes[12] == (EraseKindChanged(HIGH, D(1010), t(9)), CandidateMoved(D(1030), t(12)))
    assert changes[13] == ()


def test_scheme_internal_fixed_at_the_external_then_trend_break() -> None:
    changes = scheme_changes()

    assert changes[14] == (
        LevelErased(LOW, D(960), t(10), CROSS),
        LevelErased(LOW, D(950), t(8), CROSS),
        LevelFixed(HIGH, D(1030), t(12)),
        PairClosed(D(1080), D(950), t(5), t(8)),
        InternalFixed(D(1030), t(12)),
        PairOpened(D(1030), t(12)),
        CandidateReset(),
        ExternalMoved(D(940), t(14)),
    )
    assert changes[15] == (
        LevelErased(HIGH, D(1030), t(12), CROSS),
        LevelFixed(LOW, D(940), t(14)),
        TrendBreak(UP),
        PairClosed(D(1030), D(940), t(12), t(14)),
        InternalFixed(D(940), t(14)),
        PairOpened(D(940), t(14)),
        ExternalMoved(D(1031), t(15)),
    )


def test_scheme_state_and_queries() -> None:
    target = markup()
    feed(target, SCHEME)

    assert target.trend() is UP
    assert target.closed_pairs() == (
        Pair(Internal(PricePoint(D(1080), t(5)), DOWN), PricePoint(D(950), t(8))),
        Pair(Internal(PricePoint(D(1030), t(12)), DOWN), PricePoint(D(940), t(14))),
    )
    assert target.earliest_minute_of_last_pairs(2) == t(5)
    assert target.live_levels(HIGH) == (
        StoredLevel(HIGH, D(1080), t(5), None),
        StoredLevel(HIGH, D(1100), t(1), None),
    )
    assert target.state() == MarkupState(
        Timeframe.H1,
        (
            StoredLevel(HIGH, D(1100), t(1), None),
            StoredLevel(LOW, D(1000), t(3), CROSS),
            StoredLevel(HIGH, D(1080), t(5), None),
            StoredLevel(LOW, D(950), t(8), CROSS),
            StoredLevel(HIGH, D(1010), t(9), CROSS),
            StoredLevel(LOW, D(960), t(10), CROSS),
            StoredLevel(HIGH, D(1030), t(12), CROSS),
            StoredLevel(LOW, D(940), t(14), None),
        ),
        LiquidityState(
            UP,
            t(15),
            PricePoint(D(1031), t(15)),
            None,
            (
                Internal(PricePoint(D(1080), t(5)), DOWN),
                Internal(PricePoint(D(1030), t(12)), DOWN),
                Internal(PricePoint(D(940), t(14)), UP),
            ),
        ),
    )


def test_forget_before_drops_levels_and_pairs() -> None:
    target = markup()
    feed(target, SCHEME)

    dropped = target.forget_before(t(6))

    assert [level.minute for level in dropped.levels] == [t(1), t(3), t(5)]
    assert dropped.internals == (Internal(PricePoint(D(1080), t(5)), DOWN),)
    assert target.closed_pairs() == (
        Pair(Internal(PricePoint(D(1030), t(12)), DOWN), PricePoint(D(940), t(14))),
    )


def test_first_trend_up_takes_the_last_fixed_low_as_the_internal() -> None:
    target = markup()

    changes = feed(target, ["1000", "1100", "1040", "1090", "1101"])

    assert changes[4] == (
        LevelErased(HIGH, D(1100), t(1), CROSS),
        TrendSet(UP),
        ExternalMoved(D(1101), t(4)),
        InternalFixed(D(1040), t(2)),
        PairOpened(D(1040), t(2)),
    )


def test_older_version_is_dropped_and_the_markup_is_as_without_it() -> None:
    with_older, without = markup(), markup()
    for target in (with_older, without):
        feed(target, SCHEME[:9])
    older = h1(3, "2000", "1", "1000")

    assert with_older.on_version(older, t(9)) == ()

    rest = [flat(hour, price) for hour, price in enumerate(SCHEME) if hour >= 9]
    assert [with_older.on_version(candle, candle.open_time) for candle in rest] == [
        without.on_version(candle, candle.open_time) for candle in rest
    ]


def test_repeated_version_counts_each_touch_once() -> None:
    target = markup()
    feed(target, SCHEME[:7])

    first = target.on_version(h1(7, "1020", "990", "995"), t(7))
    again = target.on_version(h1(7, "1020", "990", "995", closed=True), t(8))

    assert LevelErased(LOW, D(1000), t(3), CROSS) in first
    assert again == ()


def test_move_inside_a_candle_is_no_rollback() -> None:
    target = markup()
    target.on_version(h1(0, "1000", "1000", "1000"), t(0))
    target.on_version(h1(0, "1030", "990", "1020"), t(0) + timedelta(minutes=1))

    changes = target.on_version(h1(0, "1060", "990", "1055"), t(0) + timedelta(minutes=2))

    assert changes == ()
    assert target.on_version(h1(1, "1020", "1011", "1011"), t(1)) == ()
    assert target.on_version(h1(1, "1020", "1009", "1009"), t(1) + timedelta(minutes=1)) == (
        LevelFixed(HIGH, D(1060), t(0) + timedelta(minutes=2)),
    )


def test_both_sides_of_a_version_are_processed_farther_from_close_first() -> None:
    target = markup()
    target.on_version(h1(0, "1000", "1000", "1000"), t(0))

    changes = target.on_version(h1(1, "1100", "940", "1090"), t(1))

    assert changes == (
        LevelFixed(HIGH, D(1000), t(0)),
        LevelErased(HIGH, D(1000), t(0), CROSS),
        LevelFixed(LOW, D(940), t(1)),
        TrendSet(UP),
        ExternalMoved(D(1100), t(1)),
        InternalFixed(D(940), t(1)),
        PairOpened(D(940), t(1)),
    )


def test_markup_does_not_start_before_the_threshold_is_ready() -> None:
    target = TimeframeMarkup(Timeframe.H1, AtrThreshold(AtrSettings(2, D(1))))

    assert target.on_version(h1(0, "1100", "1000", "1050"), t(0)) == ()
    assert target.on_version(h1(1, "1100", "1000", "1050"), t(1)) == ()
    assert target.on_version(h1(2, "1000", "1000", "1000"), t(2)) == ()
    assert target.on_version(h1(3, "1100", "1100", "1100"), t(3)) == ()
    assert target.on_version(h1(4, "990", "990", "990"), t(4)) == (LevelFixed(HIGH, D(1100), t(3)),)


def test_markup_rejects_a_candle_of_another_timeframe() -> None:
    candle = Candle("EURUSD", "M5", t(0), D(1), D(1), D(1), D(1), False, 1)

    with pytest.raises(InvalidMarkupInputError):
        markup().on_version(candle, t(0))


def test_markup_rejects_a_naive_minute() -> None:
    with pytest.raises(InvalidMarkupInputError):
        markup().on_version(flat(0, "1"), datetime(2026, 1, 5, 5, 0))


def test_markup_knows_its_timeframe_and_has_no_trend_at_first() -> None:
    target = markup()

    assert target.timeframe is Timeframe.H1
    assert target.trend() is None
    assert target.state() == MarkupState(Timeframe.H1, (), None)


class SteppedThreshold(ReversalThreshold):
    """A test threshold that changes to the value given for the open time of a candle."""

    def __init__(self, values: dict[datetime, Decimal]) -> None:
        self._values = values
        self._value = Decimal(0)

    def observe(self, candle: Candle) -> None:
        self._value = self._values.get(candle.open_time, self._value)

    def value(self) -> Decimal | None:
        return self._value


def test_first_trend_takes_the_current_extremum_when_the_move_started_there() -> None:
    target = TimeframeMarkup(Timeframe.H1, SteppedThreshold({t(0): D(50), t(3): D(200)}))
    feed(target, ["1000", "1100", "1040"])

    changes = target.on_version(flat(3, "1101"), t(3))

    assert changes == (
        LevelErased(HIGH, D(1100), t(1), CROSS),
        TrendSet(UP),
        ExternalMoved(D(1101), t(3)),
        InternalFixed(D(1040), t(2)),
        PairOpened(D(1040), t(2)),
    )
