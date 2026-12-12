"""The run of the market structure module (T-I7-04-2): versions, deadlines, recovery, late versions, sync."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from domain.candle import Candle
from domain.event_draft import EventDraft, EventType, MarkerAction
from domain.history_request import HistoryPurpose, HistoryRequest
from domain.market_structure.errors import InvalidMarkupInputError, InvalidRunSettingsError
from domain.market_structure.marker_drafts import MarkerDrafts
from domain.market_structure.markers import MarkerAction as ModuleMarkerAction
from domain.market_structure.markers import MarkerEvent
from domain.market_structure.market_structure import MarketStructure
from domain.market_structure.minute_tape import MinuteTape
from domain.market_structure.run_settings import DeadlineFraction, RunSettings
from domain.market_structure.slots import TimeframeSlots
from domain.market_structure.structure_run import StructureRun
from domain.market_structure.threshold import AtrSettings, FixedThreshold
from domain.market_structure.timeframe_markup import TimeframeMarkup
from domain.market_structure.timeframe_versions import (
    CurrentCandle,
    ExpectedVersion,
    TimeframeVersions,
    VersionOrigin,
)
from domain.market_structure.version_builder import VersionBuilder, VersionFeed
from domain.timeframe import Timeframe
from domain.version_incident import VersionIncident, VersionIncidentKind

D = Decimal
BASE = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
PUBLISHED = datetime(2026, 1, 5, 10, 1, tzinfo=UTC)
INTERVAL = timedelta(seconds=3)
INSTRUMENT = "EURUSD"
H1, M5, M3, M1 = Timeframe.H1, Timeframe.M5, Timeframe.M3, Timeframe.M1


def minute(index: int) -> datetime:
    return BASE + timedelta(minutes=index)


def published(index: int, offset: timedelta = timedelta(0)) -> datetime:
    return PUBLISHED + INTERVAL * index + offset


def m1(index: int, price: str, sequence: int | None = None, produced: datetime | None = None) -> Candle:
    value = D(price)
    return Candle(
        INSTRUMENT,
        "M1",
        minute(index),
        value,
        value,
        value,
        value,
        True,
        index + 1 if sequence is None else sequence,
        produced_at=produced if produced is not None else published(index),
    )


def aggregate(
    timeframe: Timeframe,
    minutes: list[Candle],
    upto: int,
    produced: datetime | None = None,
    sequence: int = 1,
) -> Candle:
    """The real version of `timeframe` after the M1 candle of minute `upto`, as `market-data` builds it."""
    slots = TimeframeSlots(timeframe)
    open_time = slots.open_of(minute(upto))
    own = [candle for candle in minutes if open_time <= candle.open_time <= minute(upto)]
    return Candle(
        INSTRUMENT,
        timeframe.value,
        open_time,
        own[0].open,
        max(candle.high for candle in own),
        min(candle.low for candle in own),
        own[-1].close,
        minute(upto) == slots.last_minute(open_time),
        sequence,
        produced_at=produced if produced is not None else published(upto, timedelta(milliseconds=10)),
    )


def structure() -> MarketStructure:
    return MarketStructure(*(TimeframeMarkup(timeframe, FixedThreshold(D(50))) for timeframe in (H1, M5, M3)))


class Rig:
    """A run with the shared tape and the per-timeframe versions, fixed threshold 50."""

    def __init__(self, late_versions: bool = True) -> None:
        self.tape = MinuteTape()
        builder = VersionBuilder()
        self.versions = tuple(
            TimeframeVersions(timeframe, self.tape, builder, late_versions) for timeframe in (H1, M5, M3)
        )
        self.run = StructureRun(structure(), self.versions, self.tape, DeadlineFraction(), MarkerDrafts())
        self.minutes: list[Candle] = []
        self.drafts: list[EventDraft] = []

    def m1(self, index: int, price: str, sequence: int | None = None) -> None:
        candle = m1(index, price, sequence)
        self.minutes.append(candle)
        self.drafts.extend(self.run.on_version(candle))

    def real(self, timeframe: Timeframe, upto: int, produced: datetime | None = None) -> None:
        self.drafts.extend(self.run.on_version(aggregate(timeframe, self.minutes, upto, produced)))

    def minute(self, index: int, price: str, skip: tuple[Timeframe, ...] = ()) -> None:
        self.m1(index, price)
        for timeframe in (M3, M5, H1):
            if timeframe not in skip:
                self.real(timeframe, index)


# --- settings, slots, tape, builder


def test_deadline_fraction_is_two_thirds_by_default() -> None:
    assert DeadlineFraction().of(timedelta(seconds=60)) == timedelta(seconds=40)


@pytest.mark.parametrize(("numerator", "denominator"), [(0, 3), (4, 3), (1, 0)])
def test_deadline_fraction_outside_zero_one_is_rejected(numerator: int, denominator: int) -> None:
    with pytest.raises(InvalidRunSettingsError):
        DeadlineFraction(numerator, denominator)


def test_run_settings_give_the_atr_of_each_marked_timeframe() -> None:
    settings = RunSettings(m5=AtrSettings(10, D("2")))

    assert settings.atr(M5) == AtrSettings(10, D("2"))
    assert settings.atr(H1) == AtrSettings()
    assert settings.late_versions
    with pytest.raises(InvalidRunSettingsError):
        settings.atr(M1)


def test_slots_align_in_utc() -> None:
    slots = TimeframeSlots(M5)

    assert slots.open_of(minute(7)) == minute(5)
    assert slots.last_minute(minute(5)) == minute(9)
    assert slots.minutes(minute(5)) == [minute(5 + index) for index in range(5)]


def test_tape_keeps_the_latest_version_of_each_minute_and_forgets_old_ones() -> None:
    tape = MinuteTape(timedelta(minutes=10))
    tape.record(m1(0, "1.0"))
    tape.record(m1(0, "1.1", sequence=2))
    tape.record(m1(5, "1.2"))

    assert tape.at(minute(0)) == m1(0, "1.1", sequence=2)
    assert [candle.open_time for candle in tape.between(minute(0), minute(5))] == [minute(0), minute(5)]
    assert tape.newest() == minute(5)

    tape.record(m1(20, "1.3"))

    assert tape.at(minute(0)) is None
    assert tape.between(minute(0), minute(20)) == [m1(20, "1.3")]


def test_tape_takes_m1_only() -> None:
    with pytest.raises(InvalidMarkupInputError):
        MinuteTape().record(aggregate(M5, [m1(0, "1.0")], 0))


def test_builder_aggregates_m1_like_market_data_and_extends_the_base() -> None:
    minutes = [m1(5, "1.10"), m1(6, "1.30"), m1(7, "1.05")]
    builder = VersionBuilder()

    version = builder.rebuilt(M5, None, minutes, minute(6))
    assert version is not None
    assert (version.open_time, version.open, version.high, version.low, version.close, version.is_closed) == (
        minute(5),
        D("1.10"),
        D("1.30"),
        D("1.10"),
        D("1.30"),
        False,
    )
    base = aggregate(M5, [m1(5, "1.50")], 5)
    extended = builder.rebuilt(M5, base, minutes, minute(7))
    assert extended is not None
    assert (extended.open, extended.high, extended.low, extended.close) == (
        D("1.50"),
        D("1.50"),
        D("1.05"),
        D("1.05"),
    )
    assert builder.rebuilt(M5, None, minutes, minute(4)) is None


def test_builder_closes_a_candle_with_its_last_closed_minute() -> None:
    version = VersionBuilder().rebuilt(M3, None, [m1(3, "1.0"), m1(4, "1.1"), m1(5, "1.2")], minute(5))

    assert version is not None and version.is_closed


def test_history_versions_rebuild_minute_by_minute_and_end_with_the_closed_candle() -> None:
    minutes = [m1(0, "1.0"), m1(1, "1.2"), m1(2, "1.1")]
    closed = aggregate(M3, minutes, 2)

    feeds = VersionBuilder().history_versions(closed, minutes)

    assert [feed.minute for feed in feeds] == [minute(0), minute(1), minute(2)]
    assert [feed.candle.high for feed in feeds] == [D("1.0"), D("1.2"), D("1.2")]
    assert not any(feed.candle.is_closed for feed in feeds[:-1])
    assert feeds[-1] == VersionFeed(closed, minute(2))


def test_history_versions_without_m1_are_the_closed_candle_at_its_open() -> None:
    closed = aggregate(H1, [m1(0, "1.0")], 0)

    assert VersionBuilder().history_versions(closed, []) == [VersionFeed(closed, closed.open_time)]


def test_history_versions_reject_m1() -> None:
    with pytest.raises(InvalidMarkupInputError):
        VersionBuilder().history_versions(m1(0, "1.0"), [])


# --- expected version, current candle


def test_expected_version_fits_the_version_of_its_m1() -> None:
    expected = ExpectedVersion(m1(6, "1.2"), published(6))
    minutes = [m1(5, "1.3"), m1(6, "1.2")]

    assert expected.fits(aggregate(M5, minutes, 6), minute(5))
    assert not expected.fits(aggregate(M5, minutes, 5), minute(5))
    assert not expected.is_due(published(5))
    assert expected.is_due(published(6))
    expected.resolve(VersionOrigin.REAL)
    assert expected.is_real() and expected.is_processed() and not expected.is_late()
    assert not expected.is_due(published(9))


def test_expected_version_without_deadline_is_never_due() -> None:
    assert not ExpectedVersion(m1(0, "1.0"), None).is_due(published(100))


def test_current_candle_tells_older_and_extending_versions() -> None:
    current = CurrentCandle()
    minutes = [m1(5, "1.2"), m1(6, "1.3"), m1(7, "1.25")]
    current.take(aggregate(M5, minutes, 6))

    assert current.extends(aggregate(M5, [m1(5, "1.4")], 5))
    assert not current.extends(aggregate(M5, minutes, 7))
    assert current.is_older(aggregate(M5, [m1(0, "1.0")], 0))
    assert current.extends(aggregate(M5, [m1(10, "1.0")], 10))
    current.take(aggregate(M5, minutes, 7))
    assert current.version is not None and current.version.close == D("1.25")


# --- one timeframe: matching, recovery, late versions (MS-32, MS-33, MS-35, MS-36)


class Single:
    """M5 alone, its tape and the M1 candles seen."""

    def __init__(self, late_versions: bool = True) -> None:
        self.tape = MinuteTape()
        self.versions = TimeframeVersions(M5, self.tape, VersionBuilder(), late_versions)
        self.minutes: list[Candle] = []

    def m1(self, index: int, price: str) -> None:
        candle = m1(index, price)
        self.minutes.append(candle)
        self.tape.record(candle)
        self.versions.expect(candle, published(index) + timedelta(seconds=2))

    def real(self, upto: int) -> list[VersionFeed]:
        outcome = self.versions.on_real(aggregate(M5, self.minutes, upto))
        assert outcome.matched
        return list(outcome.feeds)


def test_real_versions_in_time_are_taken_as_they_come() -> None:
    single = Single()
    single.m1(0, "1.10")
    feeds = single.real(0)
    single.m1(1, "1.20")
    feeds += single.real(1)

    assert [(feed.minute, feed.candle.high) for feed in feeds] == [
        (minute(0), D("1.10")),
        (minute(1), D("1.20")),
    ]
    assert single.versions.origin(minute(1)) is VersionOrigin.REAL
    assert single.versions.first_unresolved() is None


def test_a_missing_version_is_restored_at_its_deadline() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.real(0)
    single.m1(1, "1.20")

    assert single.versions.expire(published(1, timedelta(seconds=1))) == []
    feeds = single.versions.expire(published(1, timedelta(seconds=2)))

    assert [(feed.minute, feed.candle.high, feed.candle.low) for feed in feeds] == [
        (minute(1), D("1.20"), D("1.10"))
    ]
    assert single.versions.origin(minute(1)) is VersionOrigin.RESTORED


def test_a_lost_version_skipped_by_a_later_real_one_is_restored_first() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.m1(1, "1.20")

    feeds = single.real(1)

    assert [(feed.minute, feed.candle.close) for feed in feeds] == [
        (minute(0), D("1.10")),
        (minute(1), D("1.20")),
    ]
    assert single.versions.origin(minute(0)) is VersionOrigin.RESTORED
    assert single.versions.origin(minute(1)) is VersionOrigin.REAL


def test_late_version_with_nothing_after_it_that_extends_is_taken() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.real(0)
    single.m1(1, "1.20")
    single.tape.record(m1(1, "1.15"))
    single.versions.expire(published(5))

    feeds = single.real(1)

    assert [(feed.minute, feed.candle.high) for feed in feeds] == [(minute(1), D("1.20"))]
    assert single.versions.origin(minute(1)) is VersionOrigin.REAL_AFTER_RESTORED


def test_late_version_after_a_restored_later_one_is_taken_and_the_later_one_recomputed() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.real(0)
    single.m1(1, "1.05")
    single.tape.record(m1(1, "1.08"))
    single.m1(2, "1.07")
    single.versions.expire(published(5))
    assert single.versions.origin(minute(2)) is VersionOrigin.RESTORED

    feeds = single.real(1)

    assert [(feed.minute, feed.candle.low) for feed in feeds] == [(minute(1), D("1.05"))]
    assert single.versions.origin(minute(1)) is VersionOrigin.REAL_AFTER_RESTORED


def test_recomputed_later_version_is_taken_when_it_goes_beyond_its_bounds() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.real(0)
    single.m1(1, "1.05")
    single.tape.record(m1(1, "1.08"))
    single.m1(2, "1.07")
    single.versions.expire(published(5))
    single.tape.record(m1(2, "1.01"))

    feeds = single.real(1)

    assert [(feed.minute, feed.candle.low) for feed in feeds] == [
        (minute(1), D("1.05")),
        (minute(2), D("1.01")),
    ]


def test_late_version_after_the_real_later_one_is_skipped() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.m1(1, "1.20")
    single.real(1)

    outcome = single.versions.on_real(aggregate(M5, single.minutes, 0))

    assert outcome.matched and outcome.feeds == ()
    assert single.versions.origin(minute(0)) is VersionOrigin.RESTORED


def test_late_version_that_does_not_extend_is_skipped() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.real(0)
    single.m1(1, "1.05")
    single.versions.expire(published(5))

    assert single.real(1) == []
    assert single.versions.origin(minute(1)) is VersionOrigin.RESTORED


def test_late_versions_switched_off_are_skipped_and_recovery_still_works() -> None:
    single = Single(late_versions=False)
    single.m1(0, "1.10")
    single.real(0)
    single.m1(1, "1.20")
    single.tape.record(m1(1, "1.15"))
    restored = single.versions.expire(published(5))

    assert [feed.candle.high for feed in restored] == [D("1.15")]
    assert single.real(1) == []
    assert single.versions.origin(minute(1)) is VersionOrigin.RESTORED


def test_nothing_to_restore_without_m1() -> None:
    versions = TimeframeVersions(M5, MinuteTape(), VersionBuilder(), True)
    versions.expect(m1(3, "1.0"), published(3))

    assert versions.expire(published(4)) == []
    assert versions.origin(minute(3)) is VersionOrigin.NOTHING_TO_RESTORE
    assert versions.origin(minute(9)) is None


def test_an_older_version_is_dropped() -> None:
    single = Single()
    single.m1(5, "1.10")
    single.real(5)
    older = aggregate(M5, [m1(0, "1.30")], 0)

    outcome = single.versions.on_real(older)

    assert outcome.matched and outcome.feeds == ()
    assert single.versions.take_history(older, minute(0)) is None


def test_a_version_that_fits_no_expected_one_is_unmatched() -> None:
    single = Single()
    single.m1(0, "1.10")

    outcome = single.versions.on_real(aggregate(M5, [m1(0, "1.50")], 0))

    assert not outcome.matched
    feed = single.versions.take_unmatched(aggregate(M5, [m1(0, "1.50")], 0), minute(0))
    assert feed is not None and feed.minute == minute(0)


def test_restore_before_restores_the_lost_minutes_only() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.m1(1, "1.20")
    single.m1(2, "1.30")

    feeds = single.versions.restore_before(minute(2))

    assert [feed.minute for feed in feeds] == [minute(0), minute(1)]
    assert single.versions.first_unresolved() == minute(2)


# --- the run: clock, deadline, loss, synchronization (MS-29 .. MS-36)


def test_drafts_are_released_when_every_timeframe_reflects_the_minute() -> None:
    rig = Rig()
    prices = ["1000", "1100", "1100", "1100", "1100", "1100", "1100", "1100", "1100", "1040"]
    for index, price in enumerate(prices[:-1]):
        rig.minute(index, price)
    rig.m1(9, prices[9])
    rig.real(M3, 9)
    rig.real(M5, 9)
    held = list(rig.drafts)

    assert rig.run.synchronized_moment() == minute(8)
    assert all(draft.event_time <= minute(8) for draft in held)

    assert len(held) < len(rig.run.on_version(aggregate(H1, rig.minutes, 9))) + len(held)

    assert rig.run.synchronized_moment() == minute(9)
    assert all(draft.type is EventType.MARKER and draft.details.marker_id for draft in rig.drafts)
    assert rig.run.completeness(H1, minute(9)) is VersionOrigin.REAL


def test_no_deadline_before_an_interval_is_known() -> None:
    rig = Rig()
    rig.m1(0, "1.1000")

    assert rig.run.on_moment(published(100)) == []
    assert rig.run.completeness(M5, minute(0)) is None
    assert rig.run.synchronized_moment() == minute(0) - timedelta(minutes=1)


def test_a_missing_version_is_restored_at_two_thirds_of_the_interval() -> None:
    rig = Rig()
    rig.minute(0, "1.1000")
    rig.m1(1, "1.1100")
    rig.real(M3, 1)
    rig.real(H1, 1)

    rig.run.on_moment(published(1, timedelta(seconds=1)))
    assert rig.run.completeness(M5, minute(1)) is None

    rig.run.on_moment(published(1, timedelta(seconds=2)))

    assert rig.run.completeness(M5, minute(1)) is VersionOrigin.RESTORED
    assert rig.run.synchronized_moment() == minute(1)


def test_the_next_m1_after_the_deadline_restores_before_it_is_taken() -> None:
    rig = Rig()
    rig.minute(0, "1.1000")
    rig.minute(1, "1.1100", skip=(M5,))
    rig.minute(2, "1.1200")

    assert rig.run.completeness(M5, minute(1)) is VersionOrigin.RESTORED
    assert rig.run.completeness(M5, minute(2)) is VersionOrigin.REAL


def test_a_late_real_version_is_judged_by_its_produced_at() -> None:
    rig = Rig()
    rig.minute(0, "1.1000")
    rig.m1(1, "1.1100")
    rig.real(M3, 1)
    rig.real(H1, 1)
    rig.real(M5, 1, produced=published(1, timedelta(seconds=2, milliseconds=1)))

    assert rig.run.completeness(M5, minute(1)) is VersionOrigin.RESTORED


def test_a_jump_of_the_m1_sequence_requests_the_lost_range_and_holds_the_state() -> None:
    rig = Rig()
    rig.minute(0, "1.1000")
    rig.minute(1, "1.1100")
    lost = [m1(2, "1.1200"), m1(3, "1.1300")]
    rig.minutes.extend(lost)
    rig.m1(4, "1.1400")
    rig.real(M3, 4)

    requests = rig.run.requests()

    assert requests == [HistoryRequest(M1, minute(2), minute(4), HistoryPurpose.MISSING_CANDLE)]
    assert rig.run.requests() == []
    assert rig.run.synchronized_moment() == minute(1)

    released = rig.run.on_history(requests[0], lost)
    rig.real(M5, 4)
    rig.real(H1, 4)

    assert all(draft.event_time <= minute(4) for draft in released)
    assert rig.run.completeness(M5, minute(2)) is VersionOrigin.RESTORED
    assert rig.run.completeness(M3, minute(4)) is VersionOrigin.REAL
    assert rig.run.completeness(H1, minute(4)) is VersionOrigin.REAL
    assert rig.run.synchronized_moment() == minute(4)


def test_a_lost_range_without_history_goes_on_with_what_arrives() -> None:
    rig = Rig()
    rig.minute(0, "1.1000")
    rig.m1(3, "1.1300", sequence=5)
    request = rig.run.requests()[0]

    rig.run.on_history(request, [])
    for timeframe in (M3, M5, H1):
        rig.real(timeframe, 3)

    assert rig.run.synchronized_moment() == minute(3)
    assert rig.run.completeness(M5, minute(3)) is VersionOrigin.REAL


def test_a_lost_version_of_the_open_minute_is_requested_as_a_version() -> None:
    rig = Rig()
    open_m1 = Candle(INSTRUMENT, "M1", minute(0), D(1), D(1), D(1), D(1), False, 1, produced_at=published(0))
    rig.run.on_version(open_m1)
    rig.run.on_version(m1(1, "1.0", sequence=4))

    assert rig.run.requests() == [HistoryRequest(M1, minute(0), minute(1), HistoryPurpose.MISSING_VERSION)]


def test_an_answer_to_no_pending_loss_changes_nothing() -> None:
    rig = Rig()
    rig.minute(0, "1.1000")

    assert rig.run.on_history(HistoryRequest(M1, minute(0), minute(1)), [m1(0, "1.2")]) == []


def test_an_unmatched_version_is_taken_at_the_next_m1() -> None:
    rig = Rig()
    rig.minute(0, "1.1000")
    rig.run.on_version(aggregate(M5, [m1(0, "1.3000")], 0, sequence=2))

    assert rig.run.synchronized_moment() == minute(0) - timedelta(minutes=1)

    rig.minute(1, "1.1000")

    assert rig.run.synchronized_moment() == minute(1)


def test_marker_drafts_carry_the_minute_timeframe_and_marker_fields() -> None:
    marker = MarkerEvent(
        "M5:level:20260105T1003:high", ModuleMarkerAction.UPDATE, M5, minute(3), "M5 high touched"
    )

    draft = MarkerDrafts().draft(marker, INSTRUMENT)

    assert (draft.type, draft.event_time, draft.content.text) == (
        EventType.MARKER,
        minute(3),
        "M5 high touched",
    )
    assert (draft.details.instrument, draft.details.timeframe) == (INSTRUMENT, "M5")
    assert (draft.details.marker_id, draft.details.marker_action) == (marker.marker_id, MarkerAction.UPDATE)


def test_open_versions_extend_per_candle_and_close_at_the_last_slot() -> None:
    minutes = [m1(0, "1.0"), m1(1, "1.2"), m1(2, "0.9"), m1(3, "1.1")]

    feeds = VersionBuilder().open_versions(M3, minutes)

    assert [
        (feed.candle.open_time, feed.candle.high, feed.candle.low, feed.candle.is_closed) for feed in feeds
    ] == [
        (minute(0), D("1.0"), D("1.0"), False),
        (minute(0), D("1.2"), D("1.0"), False),
        (minute(0), D("1.2"), D("0.9"), True),
        (minute(3), D("1.1"), D("1.1"), False),
    ]
    assert [feed.minute for feed in feeds] == [minute(index) for index in range(4)]


# --- TD-17: missed, late and recovered versions


MISSED, LATE, RECOVERED = VersionIncidentKind.MISSED, VersionIncidentKind.LATE, VersionIncidentKind.RECOVERED


def cases(versions: TimeframeVersions) -> list[tuple[VersionIncidentKind, datetime]]:
    return [(incident.kind, incident.minute) for incident in versions.incidents()]


def test_versions_in_time_are_no_incident() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.real(0)

    assert single.versions.incidents() == []


def test_a_version_restored_at_its_deadline_is_missed_and_recovered_once() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.real(0)
    single.m1(1, "1.20")

    single.versions.expire(published(5))
    single.versions.expire(published(6))

    assert cases(single.versions) == [(MISSED, minute(1)), (RECOVERED, minute(1))]
    assert single.versions.incidents() == []


def test_a_version_skipped_by_a_later_real_one_is_missed_and_recovered() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.m1(1, "1.20")

    single.real(1)

    assert cases(single.versions) == [(MISSED, minute(0)), (RECOVERED, minute(0))]


def test_a_version_with_nothing_to_restore_is_missed_only() -> None:
    single = Single()
    single.versions.expect(m1(0, "1.10"), published(0))

    single.versions.expire(published(5))

    assert cases(single.versions) == [(MISSED, minute(0))]


@pytest.mark.parametrize("late_versions", [True, False])
def test_a_late_version_is_counted_whether_it_is_taken_or_not(late_versions: bool) -> None:
    single = Single(late_versions)
    single.m1(0, "1.10")
    single.real(0)
    single.m1(1, "1.20")
    single.tape.record(m1(1, "1.15"))
    single.versions.expire(published(5))
    single.versions.incidents()

    feeds = single.real(1)

    assert bool(feeds) is late_versions
    assert cases(single.versions) == [(LATE, minute(1))]


def test_a_late_version_after_the_real_later_one_is_counted() -> None:
    single = Single()
    single.m1(0, "1.10")
    single.m1(1, "1.20")
    single.real(1)
    single.versions.incidents()

    single.real(0)

    assert cases(single.versions) == [(LATE, minute(0))]


def test_a_late_version_of_an_older_candle_is_counted() -> None:
    single = Single()
    single.m1(4, "1.10")
    single.versions.expire(published(4, timedelta(seconds=2)))
    single.m1(5, "1.20")
    single.real(5)
    single.versions.incidents()

    feeds = single.real(4)

    assert feeds == []
    assert cases(single.versions) == [(LATE, minute(4))]


def test_the_run_reports_the_incidents_of_every_timeframe() -> None:
    rig = Rig()
    rig.minute(0, "1.1000")
    rig.minute(1, "1.1100", skip=(M3, M5))

    rig.run.on_moment(published(5))

    assert rig.run.version_incidents() == [
        VersionIncident(kind, timeframe, minute(1)) for timeframe in (M5, M3) for kind in (MISSED, RECOVERED)
    ]
    assert rig.run.version_incidents() == []


def test_timeframe_versions_name_their_timeframe() -> None:
    assert TimeframeVersions(H1, MinuteTape(), VersionBuilder(), True).timeframe is H1
