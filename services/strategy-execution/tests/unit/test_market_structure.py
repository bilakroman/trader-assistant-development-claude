"""Unit tests of the three marked timeframes: markers, storage, snapshot, warm-up query."""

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
    PairClosed,
    PairOpened,
    TrendBreak,
    TrendSet,
)
from domain.market_structure.errors import InvalidMarkupInputError
from domain.market_structure.level import StoredLevel
from domain.market_structure.liquidity import LiquidityState
from domain.market_structure.markers import MarkerAction, MarkerEvent, MarkerNames, MarkerTranslator
from domain.market_structure.market_structure import MarketStructure, StructureUpdate
from domain.market_structure.pairs import Internal
from domain.market_structure.threshold import FixedThreshold
from domain.market_structure.timeframe_markup import MarkupState, TimeframeMarkup
from domain.market_structure.values import EraseKind, PricePoint, Side, TrendDirection
from domain.timeframe import Timeframe
from tests.unit.marker_looks import look_of

BASE = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)
D = Decimal
H1, M5, M3 = Timeframe.H1, Timeframe.M5, Timeframe.M3
CREATE, UPDATE, HIDE = MarkerAction.CREATE, MarkerAction.UPDATE, MarkerAction.HIDE
DOWN, UP = TrendDirection.DOWN, TrendDirection.UP
SCHEME = ["1000", "1100", "1040", "1000", "1060", "1080", "1020", "990", "950", "1010",
          "960", "1010", "1030", "1020", "940", "1031"]  # fmt: skip
# Four trend breaks after the first trend: H1 closes its pairs 1 .. 4 on the last four prices.
ZIGZAG = ["1000", "1100", "1040", "1000", "1060", "1080", "1020", "990", "1085", "985", "1090", "980"]


def t(hour: int, minute: int = 0) -> datetime:
    return BASE + timedelta(hours=hour, minutes=minute)


def flat(timeframe: Timeframe, open_time: datetime, price: str) -> Candle:
    return Candle("EURUSD", timeframe.value, open_time, D(price), D(price), D(price), D(price), True, 1)


def structure() -> MarketStructure:
    return MarketStructure(*(TimeframeMarkup(timeframe, FixedThreshold(D(50))) for timeframe in (H1, M5, M3)))


def feed_h1(target: MarketStructure, prices: list[str]) -> list[StructureUpdate]:
    return [target.on_version(flat(H1, t(hour), price), t(hour)) for hour, price in enumerate(prices)]


def event(
    marker_id: str, action: MarkerAction, minute: datetime, text: str, timeframe: Timeframe = H1
) -> MarkerEvent:
    look = look_of(marker_id) if action is CREATE else None
    return MarkerEvent(marker_id, action, timeframe, minute, text, look)


# --- names


def test_marker_names() -> None:
    names = MarkerNames(H1)

    assert (
        names.marker_id("level", datetime(2026, 1, 5, 5, 4, tzinfo=UTC), "high")
        == "H1:level:20260105T0504:high"
    )
    assert names.level(Side.HIGH, None) == "H1 high"
    assert names.level(Side.LOW, EraseKind.TOUCH) == "H1 low touched"
    assert names.level(Side.HIGH, EraseKind.CROSS) == "H1 high crossed"
    assert names.trend(DOWN) == "H1 trend down"
    assert names.trend_break() == "trend break H1"
    assert (names.external(), names.internal(), names.candidate()) == (
        "H1 ext liq",
        "H1 int liq",
        "H1 candidate",
    )


# --- translator


def test_level_is_created_at_its_extremum_and_updated_in_place() -> None:
    translator = MarkerTranslator(M5)

    events = translator.translate(
        [
            LevelFixed(Side.HIGH, D(110), t(0, 5)),
            LevelErased(Side.HIGH, D(110), t(0, 5), EraseKind.TOUCH),
            EraseKindChanged(Side.HIGH, D(110), t(0, 5)),
        ],
        t(0, 20),
    )

    level_id = "M5:level:20260105T0505:high"
    assert events == (
        event(level_id, CREATE, t(0, 5), "M5 high", M5),
        event(level_id, UPDATE, t(0, 20), "M5 high touched", M5),
        event(level_id, UPDATE, t(0, 20), "M5 high crossed", M5),
    )


def test_trend_internal_and_external_markers() -> None:
    translator = MarkerTranslator(H1)

    events = translator.translate(
        [
            TrendSet(DOWN),
            ExternalMoved(D(990), t(7)),
            InternalFixed(D(1080), t(5)),
            PairOpened(D(1080), t(5)),
        ],
        t(7),
    )

    assert events == (
        event("H1:trend:20260105T1200:down", CREATE, t(7), "H1 trend down"),
        event("H1:ext:20260105T1200:down", CREATE, t(7), "H1 ext liq"),
        event("H1:int:20260105T1000:down", CREATE, t(5), "H1 int liq"),
    )


def test_plain_renewal_hides_the_old_external_marker() -> None:
    translator = MarkerTranslator(H1)
    translator.translate([TrendSet(DOWN), ExternalMoved(D(990), t(7))], t(7))

    events = translator.translate([ExternalMoved(D(950), t(8))], t(8))

    assert events == (
        event("H1:ext:20260105T1200:down", HIDE, t(8), "H1 ext liq"),
        event("H1:ext:20260105T1300:down", CREATE, t(8), "H1 ext liq"),
    )
    assert translator.translate([ExternalMoved(D(940), t(8))], t(8)) == ()


def test_renewal_with_a_candidate_after_the_old_external_keeps_its_marker() -> None:
    translator = MarkerTranslator(H1)
    translator.translate([TrendSet(DOWN), ExternalMoved(D(990), t(7)), CandidateMoved(D(1010), t(9))], t(9))

    events = translator.translate([CandidateReset(), ExternalMoved(D(950), t(10))], t(10))

    assert not any(marker.marker_id == "H1:ext:20260105T1200:down" for marker in events)
    assert event("H1:ext:20260105T1500:down", CREATE, t(10), "H1 ext liq") in events
    assert translator.hidden_externals(t(9), t(11)) == (
        event("H1:ext:20260105T1200:down", HIDE, t(11), "H1 ext liq"),
    )
    assert translator.translate([ExternalMoved(D(940), t(11))], t(11))[0].action is HIDE


def test_candidate_moves_and_resets() -> None:
    translator = MarkerTranslator(H1)
    translator.translate([TrendSet(DOWN)], t(7))

    moved = translator.translate([CandidateMoved(D(1010), t(11)), CandidateMoved(D(1030), t(12))], t(12))
    reset = translator.translate([CandidateReset()], t(14))

    assert moved == (
        event("H1:cand:20260105T1600:down", CREATE, t(11), "H1 candidate"),
        event("H1:cand:20260105T1600:down", HIDE, t(12), "H1 candidate"),
        event("H1:cand:20260105T1700:down", CREATE, t(12), "H1 candidate"),
    )
    assert reset == (event("H1:cand:20260105T1700:down", HIDE, t(14), "H1 candidate"),)
    assert translator.translate([CandidateReset()], t(15)) == ()
    assert translator.translate([CandidateMoved(D(1), t(16)), CandidateMoved(D(2), t(16))], t(16)) == (
        event("H1:cand:20260105T2100:down", CREATE, t(16), "H1 candidate"),
    )


def test_trend_break_marker_and_internal_of_the_new_trend() -> None:
    translator = MarkerTranslator(H1)
    translator.translate([TrendSet(DOWN), ExternalMoved(D(940), t(14))], t(14))

    events = translator.translate(
        [
            TrendBreak(UP),
            PairClosed(D(1030), D(940), t(12), t(14)),
            InternalFixed(D(940), t(14)),
            PairOpened(D(940), t(14)),
            ExternalMoved(D(1031), t(15)),
        ],
        t(15),
    )

    assert events == (
        event("H1:break:20260105T2000:up", CREATE, t(15), "trend break H1"),
        event("H1:int:20260105T1900:up", CREATE, t(14), "H1 int liq"),
        event("H1:ext:20260105T1900:down", HIDE, t(15), "H1 ext liq"),
        event("H1:ext:20260105T2000:up", CREATE, t(15), "H1 ext liq"),
    )


def test_trend_break_with_a_candidate_leaves_the_old_external_and_the_internal() -> None:
    translator = MarkerTranslator(H1)
    translator.translate(
        [TrendSet(DOWN), ExternalMoved(D(940), t(14)), CandidateMoved(D(1030), t(16))], t(16)
    )

    events = translator.translate(
        [TrendBreak(UP), InternalFixed(D(940), t(14)), CandidateReset(), ExternalMoved(D(1031), t(17))], t(17)
    )

    assert not any(marker.marker_id.startswith("H1:ext:20260105T1900") for marker in events)
    assert event("H1:int:20260105T1900:up", CREATE, t(14), "H1 int liq") in events


def test_trend_break_without_a_candidate_hides_the_old_external() -> None:
    translator = MarkerTranslator(H1)
    translator.translate([TrendSet(DOWN), ExternalMoved(D(940), t(14))], t(14))

    events = translator.translate(
        [TrendBreak(UP), InternalFixed(D(940), t(14)), ExternalMoved(D(1031), t(15))], t(15)
    )

    assert event("H1:ext:20260105T1900:down", HIDE, t(15), "H1 ext liq") in events
    assert event("H1:int:20260105T1900:up", CREATE, t(14), "H1 int liq") in events


def test_hidden_externals_hides_only_former_ones_before_the_boundary() -> None:
    translator = MarkerTranslator(M3)
    translator.translate(
        [TrendSet(DOWN), ExternalMoved(D(990), t(2, 3)), CandidateMoved(D(1), t(4, 3))], t(4, 3)
    )
    translator.translate([ExternalMoved(D(950), t(8, 3))], t(8, 3))

    early = translator.hidden_externals(t(1, 3), t(9))
    hidden = translator.hidden_externals(t(5, 3), t(9))
    again = translator.hidden_externals(t(5, 3), t(10))

    assert early == ()
    assert hidden == (event("M3:ext:20260105T0703:down", HIDE, t(9), "M3 ext liq", M3),)
    assert again == ()


def test_hidden_levels() -> None:
    translator = MarkerTranslator(M3)

    events = translator.hidden([StoredLevel(Side.LOW, D(90), t(0, 3), EraseKind.CROSS)], t(9))

    assert events == (event("M3:level:20260105T0503:low", HIDE, t(9), "M3 low crossed", M3),)


def test_hidden_internals() -> None:
    translator = MarkerTranslator(M3)

    events = translator.hidden_internals([Internal(PricePoint(D(90), t(0, 3)), TrendDirection.UP)], t(9))

    assert events == (event("M3:int:20260105T0503:up", HIDE, t(9), "M3 int liq", M3),)


def test_snapshot_creates_what_is_kept_at_the_minute_of_each_place() -> None:
    translator = MarkerTranslator(H1)
    state = MarkupState(
        H1,
        (StoredLevel(Side.HIGH, D(1100), t(1), None), StoredLevel(Side.LOW, D(1000), t(3), EraseKind.TOUCH)),
        LiquidityState(
            UP,
            t(15),
            PricePoint(D(1031), t(15)),
            PricePoint(D(1001), t(16)),
            (Internal(PricePoint(D(1080), t(5)), DOWN), Internal(PricePoint(D(940), t(14)), UP)),
        ),
    )

    assert translator.snapshot(state) == (
        event("H1:level:20260105T0600:high", CREATE, t(1), "H1 high"),
        event("H1:level:20260105T0800:low", CREATE, t(3), "H1 low touched"),
        event("H1:int:20260105T1000:down", CREATE, t(5), "H1 int liq"),
        event("H1:int:20260105T1900:up", CREATE, t(14), "H1 int liq"),
        event("H1:ext:20260105T2000:up", CREATE, t(15), "H1 ext liq"),
        event("H1:trend:20260105T2000:up", CREATE, t(15), "H1 trend up"),
        event("H1:cand:20260105T2100:up", CREATE, t(16), "H1 candidate"),
    )


def test_snapshot_of_an_empty_markup_is_empty() -> None:
    assert MarkerTranslator(M5).snapshot(MarkupState(M5, (), None)) == ()


# --- market structure


def test_structure_routes_a_version_to_its_timeframe_and_translates() -> None:
    target = structure()

    updates = feed_h1(target, SCHEME)

    assert updates[2] == StructureUpdate(
        H1,
        (LevelFixed(Side.HIGH, D(1100), t(1)),),
        (event("H1:level:20260105T0600:high", CREATE, t(1), "H1 high"),),
    )
    assert updates[7].markers == (
        event("H1:level:20260105T0800:low", UPDATE, t(7), "H1 low crossed"),
        event("H1:trend:20260105T1200:down", CREATE, t(7), "H1 trend down"),
        event("H1:ext:20260105T1200:down", CREATE, t(7), "H1 ext liq"),
        event("H1:int:20260105T1000:down", CREATE, t(5), "H1 int liq"),
    )
    assert target.trend(H1) is UP
    assert target.trend(M5) is None


def test_each_timeframe_is_marked_independently() -> None:
    target = structure()
    feed_h1(target, SCHEME[:3])

    update = target.on_version(flat(M5, t(0, 5), "1000"), t(0, 5))

    assert update == StructureUpdate(M5, (), ())


def test_structure_rejects_an_unmarked_timeframe() -> None:
    with pytest.raises(InvalidMarkupInputError):
        structure().on_version(flat(Timeframe.M1, t(0), "1"), t(0))
    with pytest.raises(InvalidMarkupInputError):
        structure().trend(Timeframe.M1)


def test_structure_needs_the_markups_of_h1_m5_m3() -> None:
    markups = [TimeframeMarkup(timeframe, FixedThreshold(D(50))) for timeframe in (M5, H1, M3)]

    with pytest.raises(InvalidMarkupInputError):
        MarketStructure(*markups)


def test_lower_warm_up_starts_at_the_earliest_level_of_the_last_two_closed_h1_pairs() -> None:
    target = structure()
    feed_h1(target, ZIGZAG[:9])
    assert target.lower_warm_up_start() is None

    update = target.on_version(flat(H1, t(9), ZIGZAG[9]), t(9))

    assert any(isinstance(change, PairClosed) for change in update.changes)
    assert target.lower_warm_up_start() == t(5)


def test_lower_warm_up_follows_the_last_two_pairs() -> None:
    target = structure()

    feed_h1(target, ZIGZAG)

    assert target.lower_warm_up_start() == t(8)


def lower_levels(target: MarketStructure) -> None:
    """M5: a high 1100 at 05:05 (before the storage boundary of 10:00) and a low 990 at 10:00."""
    for open_time, price in (
        (t(0), "1000"),
        (t(0, 5), "1100"),
        (t(0, 10), "1040"),
        (t(5), "990"),
        (t(5, 5), "1045"),
    ):
        target.on_version(flat(M5, open_time, price), open_time)


def test_lower_levels_beyond_the_last_four_closed_h1_pairs_are_hidden() -> None:
    target = structure()
    lower_levels(target)

    updates = feed_h1(target, ZIGZAG)

    hides = [marker for update in updates for marker in update.markers if marker.action is HIDE]
    assert [marker for marker in hides if marker.marker_id.startswith("M5")] == [
        event("M5:level:20260105T0505:high", HIDE, t(11), "M5 high", M5)
    ]
    assert not any(marker.marker_id.startswith("H1:level") for marker in hides)


def test_int_markers_of_pairs_that_leave_the_storage_are_hidden_and_kept_pairs_keep_theirs() -> None:
    target = structure()
    for step, price in enumerate(ZIGZAG):
        target.on_version(flat(M5, t(0, 5 * step), price), t(0, 5 * step))

    updates = feed_h1(target, ZIGZAG)

    hidden = [m.marker_id for u in updates for m in u.markers if m.action is HIDE and ":int:" in m.marker_id]
    assert hidden
    assert all(marker_id.startswith(("M5:", "M3:")) for marker_id in hidden)
    assert not any(marker_id.startswith("H1:") for marker_id in hidden)


def test_storage_keeps_the_lower_levels_until_four_h1_pairs_are_closed() -> None:
    target = structure()
    lower_levels(target)

    updates = feed_h1(target, ZIGZAG[:11])

    assert not any(marker.timeframe is not H1 for update in updates for marker in update.markers)


def test_snapshot_after_the_storage_shows_what_is_kept() -> None:
    target = structure()
    lower_levels(target)
    feed_h1(target, ZIGZAG)

    snapshot = target.snapshot()

    assert [marker for marker in snapshot if marker.timeframe is M5] == [
        event("M5:level:20260105T1000:low", CREATE, t(5), "M5 low", M5)
    ]
    h1_levels = [marker.marker_id for marker in snapshot if marker.marker_id.startswith("H1:level")]
    assert h1_levels == [
        "H1:level:20260105T0600:high",
        "H1:level:20260105T0800:low",
        "H1:level:20260105T1000:high",
        "H1:level:20260105T1200:low",
        "H1:level:20260105T1300:high",
        "H1:level:20260105T1400:low",
        "H1:level:20260105T1500:high",
    ]
    assert all(marker.action is CREATE for marker in snapshot)
    assert event("H1:trend:20260105T1600:down", CREATE, t(11), "H1 trend down") in snapshot
