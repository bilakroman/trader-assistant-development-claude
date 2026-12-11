"""Unit tests of the strategy interface of contract set 1.4.0: delivery, marker fields, history requests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from domain.candle_delivery import CandleDelivery
from domain.demo_buy import DemoBuy
from domain.demo_h1_direction import DemoH1Direction
from domain.demo_message import DemoMessage
from domain.demo_sell import DemoSell
from domain.errors import InvalidEventError, InvalidHistoryRequestError, StreamRewoundError
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType, MarkerAction
from domain.every_fifth_candle import EveryFifthCandle
from domain.history_request import HistoryRequest
from domain.strategy import Strategy
from domain.stream_progress import StreamProgress
from domain.timeframe import Timeframe
from tests.support import bar
from tests.version_probe import VersionProbe

T0 = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
MARKER_ID = "H1:level:20260105T0504:high"


def test_every_timeframe_knows_its_duration() -> None:
    assert [tf.duration for tf in Timeframe] == [timedelta(minutes=minutes) for minutes in (1, 3, 5, 15, 60)]


@pytest.mark.parametrize(
    ("closed", "timeframe", "expected"), [(True, "M5", True), (False, "M5", False), (True, "H1", False)]
)
def test_closed_delivery_passes_closed_candles_of_the_main_timeframe_only(
    closed: bool, timeframe: str, expected: bool
) -> None:
    assert CandleDelivery.CLOSED.passes(bar(timeframe, T0, closed=closed), "M5") is expected


@pytest.mark.parametrize(("closed", "timeframe"), [(True, "M5"), (False, "M5"), (False, "H1")])
def test_every_version_delivery_passes_every_version_of_every_declared_timeframe(
    closed: bool, timeframe: str
) -> None:
    assert CandleDelivery.EVERY_VERSION.passes(bar(timeframe, T0, closed=closed), "M5") is True


def test_only_every_version_delivery_asks_the_source_for_updated_versions() -> None:
    assert CandleDelivery.EVERY_VERSION.passes_versions() is True
    assert CandleDelivery.CLOSED.passes_versions() is False


@pytest.mark.parametrize(
    "strategy", [EveryFifthCandle(), DemoBuy(), DemoSell(), DemoMessage(), DemoH1Direction()]
)
def test_the_demo_strategies_declare_closed_candles_and_the_warm_up_by_counts(strategy: Strategy) -> None:
    assert strategy.delivery is CandleDelivery.CLOSED
    assert strategy.time_range_warm_up() is None
    assert strategy.receives(bar(strategy.timeframe.value, T0)) is True
    assert strategy.receives(bar(strategy.timeframe.value, T0, closed=False)) is False


def test_a_strategy_may_declare_versions_and_a_time_range_warm_up() -> None:
    probe = VersionProbe()

    assert probe.delivery is CandleDelivery.EVERY_VERSION
    assert probe.time_range_warm_up() is probe
    assert probe.receives(bar("H1", T0, closed=False)) is True


def test_a_history_request_is_a_half_open_range_of_one_timeframe() -> None:
    request = HistoryRequest(Timeframe.H1, T0 - timedelta(days=30), T0)

    assert (request.timeframe, request.end - request.start) == (Timeframe.H1, timedelta(days=30))


@pytest.mark.parametrize(
    ("start", "end"),
    [(T0, T0), (T0, T0 - timedelta(minutes=1)), (T0.replace(tzinfo=None), T0 + timedelta(hours=1))],
)
def test_a_history_request_rejects_an_empty_inverted_or_naive_range(start: datetime, end: datetime) -> None:
    with pytest.raises(InvalidHistoryRequestError):
        HistoryRequest(Timeframe.M5, start, end)


def marker(
    action: MarkerAction | None, marker_id: str | None, event_type: EventType = EventType.MARKER
) -> EventDraft:
    return EventDraft(
        event_type,
        T0,
        EventContent("H1 high"),
        EventDetails("EURUSD", "H1", Decimal("1.08"), marker_id=marker_id, marker_action=action),
    )


@pytest.mark.parametrize("action", list(MarkerAction))
def test_a_marker_event_carries_an_id_and_an_action(action: MarkerAction) -> None:
    draft = marker(action, MARKER_ID)

    assert (draft.details.marker_id, draft.details.marker_action) == (MARKER_ID, action)
    assert draft.details.acts_on_a_marker() is True


def test_an_event_without_marker_fields_acts_on_no_marker() -> None:
    assert EventDetails("EURUSD", "M5").acts_on_a_marker() is False


@pytest.mark.parametrize(("action", "marker_id"), [(MarkerAction.CREATE, None), (None, MARKER_ID)])
def test_marker_id_and_marker_action_come_together(
    action: MarkerAction | None, marker_id: str | None
) -> None:
    with pytest.raises(InvalidEventError, match="together"):
        marker(action, marker_id)


@pytest.mark.parametrize("marker_id", ["", ":H1", "H1 level", "x" * 129, "H1/level"])
def test_a_marker_id_outside_the_contract_pattern_is_rejected(marker_id: str) -> None:
    with pytest.raises(InvalidEventError, match="marker_id"):
        marker(MarkerAction.CREATE, marker_id)


@pytest.mark.parametrize("event_type", [EventType.BUY, EventType.SELL, EventType.MESSAGE])
def test_only_a_marker_event_may_carry_a_marker_action(event_type: EventType) -> None:
    with pytest.raises(InvalidEventError, match="marker action"):
        marker(MarkerAction.CREATE, MARKER_ID, event_type)


def test_the_longest_marker_id_the_contract_allows_is_accepted() -> None:
    assert marker(MarkerAction.HIDE, "a" * 128).details.marker_id == "a" * 128


# --- stream progress of versions ---


def test_progress_admits_newer_versions_of_an_open_candle_and_drops_them_after_its_close() -> None:
    progress = StreamProgress()

    admitted = [
        progress.admit(bar("M5", T0, sequence=1, closed=False)),
        progress.admit(bar("M5", T0, sequence=2, closed=False)),
        progress.admit(bar("M5", T0, sequence=2, closed=False)),
        progress.admit(bar("M5", T0, sequence=3)),
        progress.admit(bar("M5", T0, sequence=4, closed=False)),
        progress.admit(bar("M5", T0 + timedelta(minutes=5), sequence=5, closed=False)),
    ]

    assert admitted == [True, True, False, True, False, True]


def test_progress_seeded_by_a_time_range_warm_up_drops_the_overlap_regardless_of_sequence() -> None:
    progress = StreamProgress()
    progress.seed_time_range(bar("M5", T0, sequence=1))

    assert progress.admit(bar("M5", T0 - timedelta(minutes=5), sequence=700)) is False
    assert progress.admit(bar("M5", T0, sequence=701)) is False
    assert progress.admit(bar("M5", T0 + timedelta(minutes=5), sequence=702, closed=False)) is True


def test_after_the_overlap_an_earlier_candle_is_a_rewind_again() -> None:
    progress = StreamProgress()
    progress.seed_time_range(bar("M5", T0, sequence=1))
    progress.admit(bar("M5", T0 + timedelta(minutes=5), sequence=702))

    with pytest.raises(StreamRewoundError):
        progress.admit(bar("M5", T0 - timedelta(hours=5), sequence=703))
