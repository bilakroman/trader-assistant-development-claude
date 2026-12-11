"""The strategy `market-structure` and its warm-up by time (MS-4, MS-22, MS-24 .. MS-26, NC-I7-03)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from domain.candle import Candle
from domain.candle_delivery import CandleDelivery
from domain.candle_windows import CandleWindows
from domain.event_draft import EventType, MarkerAction
from domain.history_request import HistoryPurpose, HistoryRequest
from domain.market_structure.marker_drafts import MarkerDrafts
from domain.market_structure.market_structure import MarketStructure
from domain.market_structure.minute_tape import MinuteTape
from domain.market_structure.run_settings import RunSettings
from domain.market_structure.strategy import STRATEGY_ID, MarketStructureStrategy
from domain.market_structure.structure_run import StructureRun
from domain.market_structure.structure_warm_up import WARM_UP_DEPTH, StructureWarmUp
from domain.market_structure.threshold import AtrSettings, FixedThreshold
from domain.market_structure.timeframe_markup import TimeframeMarkup
from domain.market_structure.timeframe_versions import TimeframeVersions
from domain.market_structure.version_builder import VersionBuilder
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe

D = Decimal
H1, M5, M3, M1 = Timeframe.H1, Timeframe.M5, Timeframe.M3, Timeframe.M1
START = datetime(2026, 1, 5, 14, 30, tzinfo=UTC)
FIRST_HOUR = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
INSTRUMENT = "EURUSD"


def candle(
    timeframe: Timeframe, open_time: datetime, high: str, low: str, close: str, closed: bool = True
) -> Candle:
    return Candle(INSTRUMENT, timeframe.value, open_time, D(close), D(high), D(low), D(close), closed, 1)


def flat_m1(open_time: datetime, price: str) -> Candle:
    return candle(M1, open_time, price, price, price)


def hour_minutes(hour: int, path: dict[int, str], base: str) -> list[Candle]:
    """The 60 M1 candles of an hour after FIRST_HOUR: `base` everywhere, `path` at given minutes."""
    open_time = FIRST_HOUR + timedelta(hours=hour)
    return [flat_m1(open_time + timedelta(minutes=index), path.get(index, base)) for index in range(60)]


def h1_of(minutes: list[Candle]) -> Candle:
    return Candle(
        INSTRUMENT,
        "H1",
        minutes[0].open_time,
        minutes[0].open,
        max(c.high for c in minutes),
        min(c.low for c in minutes),
        minutes[-1].close,
        True,
        1,
    )


class WarmUpRig:
    """A warm-up over a fixed threshold of 50 (marks from the first prices)."""

    def __init__(self) -> None:
        markups = {tf: TimeframeMarkup(tf, FixedThreshold(D(50))) for tf in (H1, M5, M3)}
        self.structure = MarketStructure(markups[H1], markups[M5], markups[M3])
        self.tape = MinuteTape()
        builder = VersionBuilder()
        versions = tuple(TimeframeVersions(tf, self.tape, builder, True) for tf in (H1, M5, M3))
        self.warm_up = StructureWarmUp(self.structure, versions, self.tape, builder, MarkerDrafts())


def test_the_warm_up_asks_for_h1_and_m1_of_the_month_before_the_start() -> None:
    requests = WarmUpRig().warm_up.first_requests(START)

    assert requests == [
        HistoryRequest(H1, START - WARM_UP_DEPTH, START, HistoryPurpose.WARM_UP),
        HistoryRequest(M1, START - WARM_UP_DEPTH, START, HistoryPurpose.WARM_UP),
    ]


def test_m5_and_m3_cover_the_whole_month_when_h1_has_fewer_than_two_closed_pairs() -> None:
    rig = WarmUpRig()
    h1_request, m1_request = rig.warm_up.first_requests(START)
    minutes = hour_minutes(0, {}, "1000")

    assert rig.warm_up.on_history(h1_request, [h1_of(minutes)]) == []
    lower = rig.warm_up.on_history(m1_request, minutes)

    assert lower == [
        HistoryRequest(M5, START - WARM_UP_DEPTH, START),
        HistoryRequest(M3, START - WARM_UP_DEPTH, START),
    ]


def test_h1_levels_stand_on_the_minute_of_their_extremum_and_only_the_end_state_is_emitted() -> None:
    rig = WarmUpRig()
    h1_request, m1_request = rig.warm_up.first_requests(START)
    hours = [
        hour_minutes(0, {17: "1100"}, "1060"),
        hour_minutes(1, {25: "990"}, "1030"),
        hour_minutes(2, {40: "1120"}, "1070"),
        hour_minutes(3, {12: "980"}, "1020"),
    ]
    minutes = [m for hour in hours for m in hour]
    rig.warm_up.on_history(h1_request, [h1_of(hour) for hour in hours])
    for request in rig.warm_up.on_history(m1_request, minutes):
        assert rig.warm_up.on_history(request, []) == []

    drafts = rig.warm_up.finish()

    assert drafts
    assert all(draft.details.marker_action is MarkerAction.CREATE for draft in drafts)
    assert all(draft.type is EventType.MARKER and draft.details.instrument == INSTRUMENT for draft in drafts)
    h1_minutes = {draft.event_time for draft in drafts if draft.details.timeframe == "H1"}
    assert FIRST_HOUR + timedelta(minutes=17) in h1_minutes
    assert all(event_time.minute != 0 for event_time in h1_minutes)
    assert rig.tape.newest() == minutes[-1].open_time


def test_a_history_candle_without_m1_stands_at_its_open_time() -> None:
    rig = WarmUpRig()
    h1_request, m1_request = rig.warm_up.first_requests(START)
    hours = [
        candle(H1, FIRST_HOUR + timedelta(hours=index), high, low, low)
        for index, (high, low) in enumerate(
            [("1100", "1050"), ("1060", "990"), ("1120", "1060"), ("1070", "980")]
        )
    ]
    rig.warm_up.on_history(h1_request, hours)
    for request in rig.warm_up.on_history(m1_request, []):
        rig.warm_up.on_history(request, [])

    drafts = rig.warm_up.finish()

    assert {draft.event_time for draft in drafts} <= {hour.open_time for hour in hours}
    assert drafts


def test_lower_timeframes_start_at_the_earliest_level_of_the_last_two_closed_h1_pairs() -> None:
    rig = WarmUpRig()
    h1_request, m1_request = rig.warm_up.first_requests(START)
    prices = ["1000", "1100", "1040", "1000", "1060", "1080", "1020", "990", "1085", "985", "1090", "980"]
    hours = [
        candle(H1, START - timedelta(hours=24 - index), price, price, price)
        for index, price in enumerate(prices)
    ]
    rig.warm_up.on_history(h1_request, hours)

    lower = rig.warm_up.on_history(m1_request, [])

    earliest = rig.structure.lower_warm_up_start()
    assert earliest is not None
    assert [(request.timeframe, request.start) for request in lower] == [(M5, earliest), (M3, earliest)]


def test_lower_candles_are_rebuilt_and_the_open_candles_taken_at_the_end() -> None:
    rig = WarmUpRig()
    h1_request, m1_request = rig.warm_up.first_requests(START)
    minutes = hour_minutes(0, {3: "1100", 7: "1000", 11: "1100"}, "1050")[:14]
    rig.warm_up.on_history(h1_request, [])
    m5_request, m3_request = rig.warm_up.on_history(m1_request, minutes)
    rig.warm_up.on_history(m5_request, [candle(M5, minutes[0].open_time, "1100", "1050", "1050")])
    rig.warm_up.on_history(m3_request, [])

    drafts = rig.warm_up.finish()

    assert {draft.details.timeframe for draft in drafts} >= {"M5", "M3"}
    assert all(draft.event_time.minute in range(14) for draft in drafts)


def test_not_enough_history_for_the_threshold_gives_no_markup() -> None:
    strategy = MarketStructureStrategy(RunSettings())
    warm_up = strategy.time_range_warm_up()
    h1_request, m1_request = warm_up.first_requests(START)
    hours = [candle(H1, FIRST_HOUR + timedelta(hours=index), "1100", "1000", "1050") for index in range(5)]
    warm_up.on_history(h1_request, hours)
    for request in warm_up.on_history(m1_request, []):
        warm_up.on_history(request, [])

    assert warm_up.finish() == []


def test_the_strategy_declares_m1_main_m3_m5_h1_extra_and_every_version() -> None:
    strategy = MarketStructureStrategy(RunSettings(h1=AtrSettings(3)))

    assert strategy.id == STRATEGY_ID == "market-structure"
    assert strategy.timeframe is M1
    assert strategy.extra_timeframes == (M3, M5, H1)
    assert strategy.delivery is CandleDelivery.EVERY_VERSION
    assert isinstance(strategy.live_supervision(), StructureRun)
    assert isinstance(strategy.time_range_warm_up(), StructureWarmUp)


def test_the_strategy_hands_live_versions_to_its_run() -> None:
    strategy = MarketStructureStrategy(RunSettings())
    context = StrategyContext(CandleWindows(strategy.history))
    m1 = Candle(INSTRUMENT, "M1", START, D(1), D(1), D(1), D(1), True, 7, produced_at=START)

    assert strategy.on_candle(m1, context) == []
    assert strategy.live_supervision().synchronized_moment() == START - timedelta(minutes=1)
