"""Unit tests of the market structure: values, changes, levels, the level book, the extremum, new prices."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from domain.candle import Candle
from domain.market_structure.candle_extension import CandleExtension
from domain.market_structure.changes import (
    CandidateMoved,
    CandidateReset,
    EraseKindChanged,
    ExternalMoved,
    InternalFixed,
    LevelErased,
    LevelFixed,
    PairClosed,
    PairOpened,
    TrendBreak,
    TrendSet,
)
from domain.market_structure.errors import InvalidMarkupInputError
from domain.market_structure.extremum_tracker import ExtremumTracker
from domain.market_structure.level import Level, StoredLevel
from domain.market_structure.level_book import LevelBook
from domain.market_structure.values import EraseKind, Extremum, PricePoint, Side, TrendDirection

BASE = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)
D = Decimal


def at(minute: int) -> datetime:
    return BASE + timedelta(minutes=minute)


def point(price: str, minute: int) -> PricePoint:
    return PricePoint(D(price), at(minute))


def high(price: str, minute: int) -> Extremum:
    return Extremum(Side.HIGH, point(price, minute))


def low(price: str, minute: int) -> Extremum:
    return Extremum(Side.LOW, point(price, minute))


def version(index: int, high_: str, low_: str, close: str) -> Candle:
    return Candle(
        "EURUSD", "M5", BASE + timedelta(minutes=5 * index), D(low_), D(high_), D(low_), D(close), False, 1
    )


# --- values


def test_side_opposite_and_comparisons() -> None:
    assert Side.HIGH.opposite is Side.LOW
    assert Side.LOW.opposite is Side.HIGH
    assert Side.HIGH.reaches(D(10), D(10)) and not Side.HIGH.is_beyond(D(10), D(10))
    assert Side.HIGH.is_beyond(D(11), D(10))
    assert Side.LOW.reaches(D(10), D(10)) and Side.LOW.is_beyond(D(9), D(10))
    assert not Side.LOW.reaches(D(11), D(10))


def test_side_distance_back() -> None:
    assert Side.HIGH.distance_back(D(100), D(40)) == D(60)
    assert Side.LOW.distance_back(D(40), D(100)) == D(60)


def test_trend_direction_rules() -> None:
    assert TrendDirection.UP.opposite is TrendDirection.DOWN
    assert TrendDirection.DOWN.opposite is TrendDirection.UP
    assert TrendDirection.DOWN.extreme_side is Side.LOW
    assert TrendDirection.UP.extreme_side is Side.HIGH
    assert TrendDirection.set_by_erasing(Side.LOW) is TrendDirection.DOWN
    assert TrendDirection.set_by_erasing(Side.HIGH) is TrendDirection.UP


def test_price_point_needs_an_aware_minute() -> None:
    with pytest.raises(InvalidMarkupInputError):
        PricePoint(D(1), datetime(2026, 1, 5, 5, 0))


def test_price_point_minute_text() -> None:
    assert point("1", 4).minute_text == "2026-01-05T05:04"


# --- changes


def test_changes_describe_themselves_with_the_vocabulary() -> None:
    price, minute = D("1.08550"), at(4)
    records = [
        LevelFixed(Side.HIGH, price, minute).describe(),
        LevelErased(Side.LOW, price, minute, EraseKind.TOUCH).describe(),
        EraseKindChanged(Side.LOW, price, minute).describe(),
        TrendSet(TrendDirection.DOWN).describe(),
        TrendBreak(TrendDirection.UP).describe(),
        ExternalMoved(price, minute).describe(),
        InternalFixed(price, minute).describe(),
        CandidateMoved(price, minute).describe(),
        CandidateReset().describe(),
        PairOpened(price, minute).describe(),
        PairClosed(price, D("1.07000"), minute, at(9)).describe(),
    ]

    assert records == [
        {"change": "level_fixed", "side": "high", "price": "1.08550", "minute": "2026-01-05T05:04"},
        {
            "change": "level_erased",
            "side": "low",
            "price": "1.08550",
            "minute": "2026-01-05T05:04",
            "kind": "touch",
        },
        {
            "change": "erase_kind_changed",
            "side": "low",
            "price": "1.08550",
            "minute": "2026-01-05T05:04",
            "kind": "cross",
        },
        {"change": "trend_set", "direction": "down"},
        {"change": "trend_break", "direction": "up"},
        {"change": "external_moved", "price": "1.08550", "minute": "2026-01-05T05:04"},
        {"change": "internal_fixed", "price": "1.08550", "minute": "2026-01-05T05:04"},
        {"change": "candidate_moved", "price": "1.08550", "minute": "2026-01-05T05:04"},
        {"change": "candidate_reset"},
        {"change": "pair_opened", "internal": "1.08550", "internal_minute": "2026-01-05T05:04"},
        {
            "change": "pair_closed",
            "internal": "1.08550",
            "external": "1.07000",
            "internal_minute": "2026-01-05T05:04",
            "external_minute": "2026-01-05T05:09",
        },
    ]


# --- level


def test_level_announces_itself() -> None:
    level = Level(high("110", 1), ())

    assert level.fixed() == LevelFixed(Side.HIGH, D(110), at(1))
    assert (level.side, level.point, level.absorbed, level.erased_at) == (
        Side.HIGH,
        point("110", 1),
        (),
        None,
    )


def test_level_erased_exactly_at_its_price_is_a_touch() -> None:
    level = Level(high("110", 1), ())

    change = level.erase(D(110), at(5))

    assert change == LevelErased(Side.HIGH, D(110), at(1), EraseKind.TOUCH)
    assert level.erased_at == at(5)
    assert level.is_touched()


def test_level_erased_beyond_its_price_is_a_cross() -> None:
    level = Level(low("90", 1), ())

    assert level.erase(D(89), at(5)).kind is EraseKind.CROSS
    assert not level.is_touched()


def test_touch_turns_into_a_cross_only_beyond_the_level() -> None:
    level = Level(high("110", 1), ())
    level.erase(D(110), at(5))

    assert level.cross_if_beyond(D(110)) is None
    assert level.cross_if_beyond(D(111)) == EraseKindChanged(Side.HIGH, D(110), at(1))
    assert level.cross_if_beyond(D(112)) is None


def test_level_is_reached_at_or_beyond_its_price() -> None:
    level = Level(low("90", 1), ())

    assert level.is_reached_by(D(90)) and level.is_reached_by(D(80)) and not level.is_reached_by(D(91))


def test_level_forgets_old_absorbed_levels() -> None:
    old, newer = Level(high("100", 1), ()), Level(high("105", 6), ())
    level = Level(high("110", 9), (old, newer))

    level.forget_absorbed_before(at(5))

    assert level.absorbed == (newer,)
    assert old.is_before(at(5)) and not newer.is_before(at(5))


def test_stored_level_carries_the_mark() -> None:
    level = Level(high("110", 1), ())
    level.erase(D(111), at(5))

    assert level.stored() == StoredLevel(Side.HIGH, D(110), at(1), EraseKind.CROSS)


# --- level book


def test_fixing_puts_the_level_on_its_stack_and_into_the_history() -> None:
    book = LevelBook()

    change = book.fix(high("110", 1))

    assert change == LevelFixed(Side.HIGH, D(110), at(1))
    assert book.live_levels(Side.HIGH) == (StoredLevel(Side.HIGH, D(110), at(1), None),)
    assert book.stored_levels() == (StoredLevel(Side.HIGH, D(110), at(1), None),)
    assert book.last_fixed(Side.HIGH) == point("110", 1)
    assert book.last_fixed(Side.LOW) is None


def test_price_below_a_high_erases_nothing() -> None:
    book = LevelBook()
    book.fix(high("110", 1))

    erasing = book.erase(D("109.9"), at(3))

    assert (erasing.changes, erasing.erased_sides) == ((), ())


def test_gap_over_several_levels_erases_them_nearest_first() -> None:
    book = LevelBook()
    book.fix(high("130", 1))
    book.fix(high("120", 3))
    book.fix(high("110", 5))

    erasing = book.erase(D(120), at(7))

    assert erasing.changes == (
        LevelErased(Side.HIGH, D(110), at(5), EraseKind.CROSS),
        LevelErased(Side.HIGH, D(120), at(3), EraseKind.TOUCH),
    )
    assert erasing.erased_sides == (Side.HIGH, Side.HIGH)
    assert book.live_levels(Side.HIGH) == (StoredLevel(Side.HIGH, D(130), at(1), None),)


def test_touched_level_becomes_crossed_when_price_goes_further_before_the_new_erasings() -> None:
    book = LevelBook()
    book.fix(high("130", 1))
    book.fix(high("110", 3))
    book.erase(D(110), at(5))

    erasing = book.erase(D(131), at(6))

    assert erasing.changes == (
        EraseKindChanged(Side.HIGH, D(110), at(3)),
        LevelErased(Side.HIGH, D(130), at(1), EraseKind.CROSS),
    )


def test_touch_is_final_once_a_new_level_of_the_same_side_is_fixed() -> None:
    book = LevelBook()
    book.fix(high("110", 1))
    book.erase(D(110), at(5))
    book.fix(high("110", 5))
    book.erase(D(111), at(9))

    assert book.stored_levels() == (
        StoredLevel(Side.HIGH, D(110), at(1), EraseKind.TOUCH),
        StoredLevel(Side.HIGH, D(110), at(5), EraseKind.CROSS),
    )


def test_touch_is_not_final_when_a_level_of_the_other_side_is_fixed() -> None:
    book = LevelBook()
    book.fix(high("110", 1))
    book.erase(D(110), at(5))
    book.fix(low("100", 6))

    erasing = book.erase(D(111), at(9))

    assert erasing.changes == (EraseKindChanged(Side.HIGH, D(110), at(1)),)


def test_fixed_level_takes_the_buffer_of_its_side() -> None:
    book = LevelBook()
    book.fix(low("90", 1))
    book.fix(low("95", 3))
    book.erase(D(89), at(5))
    book.fix(high("120", 4))

    book.fix(low("89", 5))

    assert book.live_levels(Side.LOW) == (StoredLevel(Side.LOW, D(89), at(5), None),)


def test_forget_before_drops_old_levels_everywhere() -> None:
    book = LevelBook()
    book.fix(high("130", 1))
    book.fix(low("90", 2))
    book.fix(high("110", 8))
    book.erase(D(110), at(9))

    dropped = book.forget_before(at(5))

    assert dropped == (
        StoredLevel(Side.HIGH, D(130), at(1), None),
        StoredLevel(Side.LOW, D(90), at(2), None),
    )
    assert book.stored_levels() == (StoredLevel(Side.HIGH, D(110), at(8), EraseKind.TOUCH),)
    assert book.live_levels(Side.HIGH) == () and book.live_levels(Side.LOW) == ()
    assert book.erase(D(200), at(10)).changes == (EraseKindChanged(Side.HIGH, D(110), at(8)),)


def test_forget_before_without_old_levels_drops_nothing() -> None:
    book = LevelBook()
    book.fix(high("130", 6))

    assert book.forget_before(at(5)) == ()
    assert len(book.stored_levels()) == 1


# --- extremum tracker


def test_first_price_is_a_high_searched_upwards() -> None:
    tracker = ExtremumTracker()

    assert tracker.current_of(Side.HIGH) is None
    assert tracker.advance(point("100", 0), D(50)) is None
    assert tracker.current_of(Side.HIGH) == point("100", 0)
    assert tracker.current_of(Side.LOW) is None


def test_extremum_moves_also_to_a_later_minute_at_the_same_price() -> None:
    tracker = ExtremumTracker()
    tracker.advance(point("100", 0), D(50))

    tracker.advance(point("100", 3), D(50))

    assert tracker.current_of(Side.HIGH) == point("100", 3)


def test_rollback_less_than_the_threshold_fixes_nothing() -> None:
    tracker = ExtremumTracker()
    tracker.advance(point("100", 0), D(50))

    assert tracker.advance(point("51", 1), D(50)) is None
    assert tracker.advance(point("120", 2), D(50)) is None
    assert tracker.current_of(Side.HIGH) == point("120", 2)


def test_rollback_by_the_threshold_fixes_the_extremum_and_turns() -> None:
    tracker = ExtremumTracker()
    tracker.advance(point("100", 0), D(50))

    fixed = tracker.advance(point("50", 1), D(50))

    assert fixed == high("100", 0)
    assert tracker.current_of(Side.LOW) == point("50", 1)
    assert tracker.advance(point("100", 2), D(50)) == low("50", 1)
    assert tracker.current_of(Side.HIGH) == point("100", 2)


# --- candle extension (MS-5, MS-6)


def test_first_version_gives_both_sides_farther_from_close_first() -> None:
    extension = CandleExtension()

    assert extension.new_prices(version(0, "110", "100", "108")) == (D(100), D(110))


def test_both_sides_with_close_nearer_the_low_give_the_high_first() -> None:
    assert CandleExtension().new_prices(version(0, "110", "100", "101")) == (D(110), D(100))


def test_both_sides_equally_far_give_the_high_first() -> None:
    assert CandleExtension().new_prices(version(0, "110", "100", "105")) == (D(110), D(100))


def test_one_price_candle_gives_one_price() -> None:
    assert CandleExtension().new_prices(version(0, "100", "100", "100")) == (D(100),)


def test_repeated_version_gives_nothing_and_extensions_give_their_side() -> None:
    extension = CandleExtension()
    extension.new_prices(version(0, "110", "100", "105"))

    assert extension.new_prices(version(0, "110", "100", "107")) == ()
    assert extension.new_prices(version(0, "112", "100", "111")) == (D(112),)
    assert extension.new_prices(version(0, "112", "99", "100")) == (D(99),)


def test_new_candle_resets_the_seen_prices() -> None:
    extension = CandleExtension()
    extension.new_prices(version(0, "110", "100", "105"))

    assert extension.new_prices(version(1, "105", "104", "104")) == (D(105), D(104))


def test_older_version_is_outdated() -> None:
    extension = CandleExtension()
    assert not extension.is_outdated(version(0, "110", "100", "105"))
    extension.new_prices(version(1, "110", "100", "105"))

    assert extension.is_outdated(version(0, "110", "100", "105"))
    assert not extension.is_outdated(version(1, "110", "100", "105"))
