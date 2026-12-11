"""Unit tests of the liquidity, the trend and the pairs of one timeframe (MS-12 .. MS-18)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from domain.market_structure.changes import (
    CandidateMoved,
    CandidateReset,
    ExternalMoved,
    InternalFixed,
    PairClosed,
    PairOpened,
    TrendBreak,
    TrendSet,
)
from domain.market_structure.errors import MarketStructureError
from domain.market_structure.liquidity import Liquidity, LiquidityState
from domain.market_structure.pairs import Internal, Pair, PairBook
from domain.market_structure.values import PricePoint, Side, TrendDirection

BASE = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)
D = Decimal
DOWN, UP = TrendDirection.DOWN, TrendDirection.UP
NO_ERASING: tuple[Side, ...] = ()


def at(minute: int) -> datetime:
    return BASE + timedelta(minutes=minute)


def point(price: str, minute: int) -> PricePoint:
    return PricePoint(D(price), at(minute))


def down_trend() -> Liquidity:
    """Down trend set at 990 (minute 7) from the high 1080 (minute 5)."""
    liquidity = Liquidity()
    liquidity.start(DOWN, point("990", 7), point("1080", 5))
    return liquidity


# --- pair book


def test_pair_book_opens_and_closes_one_pair() -> None:
    book = PairBook()

    assert book.close(point("1", 0)) is None
    assert book.open(Internal(point("830", 1), DOWN)) == PairOpened(D(830), at(1))
    assert book.close(point("320", 4)) == PairClosed(D(830), D(320), at(1), at(4))
    assert book.closed_pairs() == (Pair(Internal(point("830", 1), DOWN), point("320", 4)),)
    assert book.close(point("300", 5)) is None


def test_pair_book_internals_include_the_open_pair() -> None:
    book = PairBook()
    book.open(Internal(point("830", 1), DOWN))
    book.close(point("320", 4))
    book.open(Internal(point("320", 4), UP))

    assert book.internals() == (Internal(point("830", 1), DOWN), Internal(point("320", 4), UP))


def test_earliest_minute_of_the_last_closed_pairs() -> None:
    book = PairBook()
    for internal, external in ((1, 3), (3, 6), (6, 9)):
        book.open(Internal(point("1", internal), DOWN))
        book.close(point("2", external))

    assert book.earliest_minute_of_last(2) == at(3)
    assert book.earliest_minute_of_last(3) == at(1)
    assert book.earliest_minute_of_last(4) is None
    with pytest.raises(MarketStructureError):
        book.earliest_minute_of_last(0)


def test_pair_book_forgets_pairs_that_start_before_the_boundary() -> None:
    book = PairBook()
    for internal, external in ((1, 3), (3, 6)):
        book.open(Internal(point("1", internal), DOWN))
        book.close(point("2", external))

    dropped = book.forget_before(at(2))

    assert dropped == (Internal(point("1", 1), DOWN),)
    assert book.closed_pairs() == (Pair(Internal(point("1", 3), DOWN), point("2", 6)),)


def test_pair_earliest_minute() -> None:
    assert Pair(Internal(point("1", 5), UP), point("2", 3)).earliest_minute == at(3)


# --- first trend (MS-12)


def test_no_liquidity_before_the_first_trend() -> None:
    liquidity = Liquidity()

    assert not liquidity.is_started()
    assert liquidity.state() is None
    with pytest.raises(MarketStructureError):
        liquidity.on_price(point("1", 0), NO_ERASING)


def test_first_trend_sets_the_external_and_the_internal_from_the_origin() -> None:
    liquidity = Liquidity()

    changes = liquidity.start(DOWN, point("990", 7), point("1080", 5))

    assert changes == (
        TrendSet(DOWN),
        ExternalMoved(D(990), at(7)),
        InternalFixed(D(1080), at(5)),
        PairOpened(D(1080), at(5)),
    )
    assert liquidity.is_started()


def test_first_trend_without_an_origin_has_no_internal() -> None:
    liquidity = Liquidity()

    assert liquidity.start(UP, point("110", 3), None) == (TrendSet(UP), ExternalMoved(D(110), at(3)))
    assert liquidity.on_price(point("1", 4), NO_ERASING) == ()


def test_first_trend_is_set_once() -> None:
    liquidity = down_trend()

    with pytest.raises(MarketStructureError):
        liquidity.start(UP, point("1", 9), None)


# --- external (MS-13)


def test_external_moves_only_with_a_new_trend_extreme() -> None:
    liquidity = down_trend()

    assert liquidity.on_price(point("950", 8), NO_ERASING) == (ExternalMoved(D(950), at(8)),)
    assert liquidity.on_price(point("1000", 9), NO_ERASING) == ()
    assert liquidity.on_price(point("950", 8), NO_ERASING) == ()
    assert liquidity.on_price(point("950", 10), NO_ERASING) == (ExternalMoved(D(950), at(10)),)


# --- candidate (MS-14)


def test_candidate_appears_when_a_rollback_erases_a_level_against_the_trend() -> None:
    liquidity = down_trend()

    assert liquidity.on_price(point("1000", 8), (Side.LOW,)) == ()
    assert liquidity.on_price(point("1010", 9), (Side.HIGH,)) == (CandidateMoved(D(1010), at(9)),)


def test_candidate_follows_the_rollback_and_stands_when_price_turns() -> None:
    liquidity = down_trend()
    liquidity.on_price(point("1010", 9), (Side.HIGH,))

    assert liquidity.on_price(point("1030", 10), NO_ERASING) == (CandidateMoved(D(1030), at(10)),)
    assert liquidity.on_price(point("1000", 11), NO_ERASING) == ()
    assert liquidity.state() == LiquidityState(
        DOWN, at(7), point("990", 7), point("1030", 10), (Internal(point("1080", 5), DOWN),)
    )


# --- internal (MS-15) and pairs (MS-17, MS-18)


def test_touch_of_the_external_fixes_the_candidate_as_the_internal_and_closes_the_pair() -> None:
    liquidity = down_trend()
    liquidity.on_price(point("1030", 10), (Side.HIGH,))

    changes = liquidity.on_price(point("990", 12), NO_ERASING)

    assert changes == (
        PairClosed(D(1080), D(990), at(5), at(7)),
        InternalFixed(D(1030), at(10)),
        PairOpened(D(1030), at(10)),
        CandidateReset(),
        ExternalMoved(D(990), at(12)),
    )
    assert liquidity.closed_pairs() == (Pair(Internal(point("1080", 5), DOWN), point("990", 7)),)


def test_former_internal_is_no_longer_current() -> None:
    liquidity = down_trend()
    liquidity.on_price(point("1030", 10), (Side.HIGH,))
    liquidity.on_price(point("980", 12), NO_ERASING)

    assert liquidity.on_price(point("1050", 13), NO_ERASING)[0] == TrendBreak(UP)


def test_touch_of_the_external_without_a_candidate_only_moves_it() -> None:
    liquidity = down_trend()

    assert liquidity.on_price(point("990", 12), NO_ERASING) == (ExternalMoved(D(990), at(12)),)
    assert liquidity.closed_pairs() == ()


# --- trend break (MS-16)


def test_touch_exactly_at_the_internal_does_not_break_the_trend() -> None:
    liquidity = down_trend()

    assert liquidity.on_price(point("1080", 9), (Side.HIGH,)) == (CandidateMoved(D(1080), at(9)),)


def test_price_strictly_beyond_the_internal_breaks_the_trend() -> None:
    liquidity = down_trend()
    liquidity.on_price(point("1010", 9), (Side.HIGH,))

    changes = liquidity.on_price(point("1081", 10), (Side.HIGH,))

    assert changes == (
        TrendBreak(UP),
        PairClosed(D(1080), D(990), at(5), at(7)),
        InternalFixed(D(990), at(7)),
        PairOpened(D(990), at(7)),
        CandidateReset(),
        ExternalMoved(D(1081), at(10)),
    )
    assert liquidity.state() == LiquidityState(
        UP, at(10), point("1081", 10), None, (Internal(point("1080", 5), DOWN), Internal(point("990", 7), UP))
    )


def test_trend_breaks_back_and_forth() -> None:
    liquidity = down_trend()
    liquidity.on_price(point("1081", 10), NO_ERASING)

    changes = liquidity.on_price(point("989", 11), NO_ERASING)

    assert changes == (
        TrendBreak(DOWN),
        PairClosed(D(990), D(1081), at(7), at(10)),
        InternalFixed(D(1081), at(10)),
        PairOpened(D(1081), at(10)),
        ExternalMoved(D(989), at(11)),
    )


def test_example_of_ms17_pairs_after_a_break() -> None:
    liquidity = Liquidity()
    liquidity.start(DOWN, point("320", 2), point("830", 1))

    liquidity.on_price(point("831", 3), NO_ERASING)
    liquidity.on_price(point("900", 4), NO_ERASING)
    liquidity.on_price(point("319", 5), NO_ERASING)

    assert liquidity.closed_pairs() == (
        Pair(Internal(point("830", 1), DOWN), point("320", 2)),
        Pair(Internal(point("320", 2), UP), point("900", 4)),
    )
    assert liquidity.earliest_minute_of_last_pairs(2) == at(1)
    assert liquidity.earliest_minute_of_last_pairs(3) is None


def test_liquidity_forgets_old_pairs() -> None:
    liquidity = Liquidity()
    liquidity.start(DOWN, point("320", 2), point("830", 1))
    liquidity.on_price(point("831", 3), NO_ERASING)
    liquidity.on_price(point("319", 5), NO_ERASING)

    dropped = liquidity.forget_before(at(2))

    assert dropped == (Internal(point("830", 1), DOWN),)
    assert liquidity.closed_pairs() == (Pair(Internal(point("320", 2), UP), point("831", 3)),)


def test_up_trend_is_mirrored() -> None:
    liquidity = Liquidity()
    liquidity.start(UP, point("110", 3), point("90", 1))

    assert liquidity.on_price(point("100", 4), (Side.LOW,)) == (CandidateMoved(D(100), at(4)),)
    assert liquidity.on_price(point("95", 5), NO_ERASING) == (CandidateMoved(D(95), at(5)),)
    assert liquidity.on_price(point("111", 6), NO_ERASING) == (
        PairClosed(D(90), D(110), at(1), at(3)),
        InternalFixed(D(95), at(5)),
        PairOpened(D(95), at(5)),
        CandidateReset(),
        ExternalMoved(D(111), at(6)),
    )
    assert liquidity.on_price(point("94", 7), NO_ERASING)[0] == TrendBreak(DOWN)
