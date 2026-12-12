"""`market-structure` in the service: live supervision, the MS-34 log, settings, catalog, decoder."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from adapters.candle_message_decoder import CandleMessageDecoder
from adapters.json_logging import JsonLineFormatter
from adapters.logged_candle_range_history import HistoryResult, LoggedCandleRangeHistory
from application.clock import Clock
from application.errors import HistoryUnavailableError, RunConfigurationError
from application.live_supervisor import LiveSupervisor
from application.run_loop import RunLoop
from application.time_range_warm_up_runner import TimeRangeWarmUpRunner
from application.warm_up import WarmUp
from domain.candle import Candle
from domain.candle_delivery import CandleDelivery
from domain.candle_windows import CandleWindows
from domain.errors import InvalidCandleError
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType
from domain.history_request import HistoryPurpose, HistoryRequest
from domain.live_supervision import LiveSupervision
from domain.market_structure.run_settings import DeadlineFraction, RunSettings
from domain.market_structure.strategy import MarketStructureStrategy
from domain.market_structure.threshold import AtrSettings
from domain.strategy import Strategy
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe
from domain.version_incident import VersionIncident, VersionIncidentKind
from entrypoints.market_structure_settings import MarketStructureEnvironment, MarketStructureSettingsError
from entrypoints.settings import ConfigurationError, Settings
from entrypoints.strategy_catalog_factory import BuiltInStrategies
from tests.fakes import FakeRangeHistory
from tests.support import bar
from tests.unit.test_application import FIRST_HOUR, RunHarness

NOW = datetime(2026, 1, 5, 12, 0, 30, tzinfo=UTC)
D = Decimal


class FixedClock(Clock):
    def now(self) -> datetime:
        return NOW


def m1(minute: int) -> Candle:
    return bar("M1", FIRST_HOUR + timedelta(minutes=minute), sequence=minute + 1)


def draft(text: str) -> EventDraft:
    return EventDraft(EventType.MARKER, FIRST_HOUR, EventContent(text), EventDetails("EURUSD", "H1"))


class SupervisedProbe(Strategy, LiveSupervision):
    """Asks for one M1 range after its first candle; records the instants and the answers it gets."""

    def __init__(self) -> None:
        super().__init__(
            "supervised-probe", Timeframe.M1, (), {Timeframe.M1: 1}, CandleDelivery.EVERY_VERSION
        )
        self.moments: list[datetime] = []
        self.answers: list[tuple[HistoryRequest, list[Candle]]] = []
        self._requests: list[HistoryRequest] = []
        self._asked = False
        self.incidents: list[VersionIncident] = []

    def live_supervision(self) -> LiveSupervision:
        return self

    def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
        if not self._asked:
            self._asked = True
            self._requests.append(
                HistoryRequest(
                    Timeframe.M1, FIRST_HOUR, FIRST_HOUR + timedelta(minutes=3), HistoryPurpose.MISSING_CANDLE
                )
            )
        return []

    def on_moment(self, moment: datetime) -> list[EventDraft]:
        self.moments.append(moment)
        return [draft("moment")]

    def requests(self) -> list[HistoryRequest]:
        requests, self._requests = self._requests, []
        return requests

    def on_history(self, request: HistoryRequest, candles: list[Candle]) -> list[EventDraft]:
        self.answers.append((request, candles))
        return [draft(f"history {len(candles)}")]

    def version_incidents(self) -> list[VersionIncident]:
        incidents, self.incidents = self.incidents, []
        return incidents


def empty_context(strategy: Strategy) -> StrategyContext:
    return StrategyContext(CandleWindows(strategy.history))


class FailingHistory(FakeRangeHistory):
    def closed_candles(self, instrument: str, request: HistoryRequest) -> list[Candle]:
        raise HistoryUnavailableError("down")


# --- live supervisor and run loop


def test_the_supervisor_serves_the_requests_after_a_candle() -> None:
    probe = SupervisedProbe()
    probe.on_candle(m1(5), empty_context(probe))
    history = FakeRangeHistory({Timeframe.M1: [m1(0), m1(1), bar("M1", FIRST_HOUR, closed=False)]})

    drafts = LiveSupervisor(history, FixedClock(), "EURUSD").after_candle(probe)

    assert [d.content.text for d in drafts] == ["history 2"]
    assert probe.answers[0][1] == [m1(0), m1(1)]
    assert LiveSupervisor(history, FixedClock(), "EURUSD").after_candle(probe) == []


def test_a_range_that_cannot_be_read_is_answered_with_no_candles() -> None:
    probe = SupervisedProbe()
    probe.on_candle(m1(5), empty_context(probe))

    drafts = LiveSupervisor(FailingHistory({}), FixedClock(), "EURUSD").after_candle(probe)

    assert [d.content.text for d in drafts] == ["history 0"]


def test_the_supervisor_hands_the_instant_when_idle() -> None:
    probe = SupervisedProbe()

    drafts = LiveSupervisor(FakeRangeHistory({}), FixedClock(), "EURUSD").on_idle(probe)

    assert probe.moments == [NOW]
    assert [d.content.text for d in drafts] == ["moment"]


def test_the_run_loop_serves_a_supervised_strategy() -> None:
    probe = SupervisedProbe()
    harness = RunHarness(probe, [m1(4), None], {Timeframe.M1: []})
    harness.range_history = FakeRangeHistory({Timeframe.M1: [m1(0)]})
    loop = RunLoop(
        harness.run,
        probe,
        harness.source,
        WarmUp(
            harness.history, "EURUSD", TimeRangeWarmUpRunner(harness.range_history, harness.start, "EURUSD")
        ),
        harness.publisher,
        harness.metrics,
        harness.readiness,
        harness.stop,
        logging.getLogger("test"),
        LiveSupervisor(harness.range_history, FixedClock(), "EURUSD"),
    )

    loop.execute()

    assert [event.content.text for event in harness.publisher.events] == ["history 1", "moment", "moment"]
    assert probe.moments == [NOW, NOW]


def test_the_run_loop_counts_and_logs_each_version_incident_once() -> None:
    probe = SupervisedProbe()
    probe.incidents = [
        VersionIncident(VersionIncidentKind.MISSED, Timeframe.M5, FIRST_HOUR),
        VersionIncident(VersionIncidentKind.RECOVERED, Timeframe.M5, FIRST_HOUR),
    ]
    harness = RunHarness(probe, [m1(4), None], {Timeframe.M1: []})
    harness.range_history = FakeRangeHistory({Timeframe.M1: [m1(0)]})
    logger = logging.getLogger(f"versions-{uuid.uuid4()}")
    logger.setLevel(logging.INFO)
    handler = RecordingHandler()
    logger.addHandler(handler)
    loop = RunLoop(
        harness.run,
        probe,
        harness.source,
        WarmUp(
            harness.history, "EURUSD", TimeRangeWarmUpRunner(harness.range_history, harness.start, "EURUSD")
        ),
        harness.publisher,
        harness.metrics,
        harness.readiness,
        harness.stop,
        logger,
        LiveSupervisor(harness.range_history, FixedClock(), "EURUSD"),
    )

    loop.execute()

    assert harness.metrics.versions == [
        (VersionIncidentKind.MISSED, Timeframe.M5),
        (VersionIncidentKind.RECOVERED, Timeframe.M5),
    ]
    lines = [line for line in handler.lines if line["message"] == "version incident"]
    assert [(line["kind"], line["timeframe"], line["minute"], line["level"]) for line in lines] == [
        ("missed", "M5", FIRST_HOUR.isoformat(), "info"),
        ("recovered", "M5", FIRST_HOUR.isoformat(), "info"),
    ]


def test_a_supervised_strategy_without_a_supervisor_is_rejected() -> None:
    harness = RunHarness(SupervisedProbe(), [], {Timeframe.M1: []})

    with pytest.raises(RunConfigurationError):
        harness.play()


# --- MS-34 log of history requests


class RecordingHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[dict[str, object]] = []
        self._formatter = JsonLineFormatter("strategy-execution")

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(json.loads(self._formatter.format(record)))


def logged(inner: FakeRangeHistory) -> tuple[LoggedCandleRangeHistory, RecordingHandler]:
    logger = logging.getLogger(f"ms34-{uuid.uuid4()}")
    logger.setLevel(logging.INFO)
    handler = RecordingHandler()
    logger.addHandler(handler)
    return LoggedCandleRangeHistory(inner, FixedClock(), logger, "run-1"), handler


def test_every_request_is_logged_with_the_fields_of_ms34() -> None:
    history, handler = logged(FakeRangeHistory({Timeframe.M1: [m1(0), m1(1), m1(2)]}))
    request = HistoryRequest(Timeframe.M1, FIRST_HOUR, FIRST_HOUR + timedelta(minutes=3))

    assert history.closed_candles("EURUSD", request) == [m1(0), m1(1), m1(2)]

    line = handler.lines[0]
    assert line["message"] == "history request"
    assert {
        key: line[key] for key in ("requested_at", "range_from", "range_to", "instrument", "timeframe")
    } == {
        "requested_at": NOW.isoformat(),
        "range_from": FIRST_HOUR.isoformat(),
        "range_to": (FIRST_HOUR + timedelta(minutes=3)).isoformat(),
        "instrument": "EURUSD",
        "timeframe": "M1",
    }
    assert (line["reason"], line["warm_up"], line["result"], line["candles"]) == (
        "warm-up",
        True,
        "complete",
        3,
    )


def test_a_live_request_is_marked_apart_from_the_warm_up_and_partial() -> None:
    history, handler = logged(FakeRangeHistory({Timeframe.M1: [m1(0)]}))
    request = HistoryRequest(
        Timeframe.M1, FIRST_HOUR, FIRST_HOUR + timedelta(minutes=3), HistoryPurpose.MISSING_VERSION
    )

    history.closed_candles("EURUSD", request)

    line = handler.lines[0]
    assert (line["reason"], line["warm_up"], line["result"]) == ("version did not arrive", False, "partial")


def test_a_failed_request_is_logged_as_no_data_and_raised() -> None:
    history, handler = logged(FailingHistory({}))
    request = HistoryRequest(
        Timeframe.M1, FIRST_HOUR, FIRST_HOUR + timedelta(minutes=3), HistoryPurpose.MISSING_CANDLE
    )

    with pytest.raises(HistoryUnavailableError):
        history.closed_candles("EURUSD", request)

    line = handler.lines[0]
    assert (line["level"], line["result"], line["error"], line["reason"]) == (
        "warning",
        "no data",
        "down",
        "candle did not arrive",
    )


def test_history_result_by_the_slots_of_the_range() -> None:
    request = HistoryRequest(Timeframe.M5, FIRST_HOUR, FIRST_HOUR + timedelta(minutes=10))

    assert request.slots() == 2
    assert HistoryResult.of(request, []) is HistoryResult.NO_DATA
    assert HistoryResult.of(request, [bar("M5", FIRST_HOUR)]) is HistoryResult.PARTIAL
    assert HistoryResult.of(request, [bar("M5", FIRST_HOUR)] * 2) is HistoryResult.COMPLETE


def test_history_purpose_marks_the_warm_up() -> None:
    assert HistoryPurpose.WARM_UP.is_warm_up()
    assert not HistoryPurpose.MISSING_CANDLE.is_warm_up()


# --- settings and catalog


def test_settings_default_to_the_values_of_the_rules() -> None:
    assert MarketStructureEnvironment({}).settings() == RunSettings()


def test_settings_are_read_per_timeframe() -> None:
    settings = MarketStructureEnvironment(
        {
            "MARKET_STRUCTURE_ATR_PERIOD_H1": "20",
            "MARKET_STRUCTURE_ATR_MULTIPLIER_M3": "2.5",
            "MARKET_STRUCTURE_DEADLINE_FRACTION": "1/2",
            "MARKET_STRUCTURE_LATE_VERSIONS": "off",
        }
    ).settings()

    assert settings.h1 == AtrSettings(20, D("1.5"))
    assert settings.m3 == AtrSettings(14, D("2.5"))
    assert settings.deadline == DeadlineFraction(1, 2)
    assert not settings.late_versions


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MARKET_STRUCTURE_ATR_PERIOD_M5", "x"),
        ("MARKET_STRUCTURE_ATR_PERIOD_M5", "0"),
        ("MARKET_STRUCTURE_ATR_MULTIPLIER_H1", "abc"),
        ("MARKET_STRUCTURE_ATR_MULTIPLIER_H1", "NaN"),
        ("MARKET_STRUCTURE_ATR_MULTIPLIER_H1", "-1"),
        ("MARKET_STRUCTURE_DEADLINE_FRACTION", "0.66"),
        ("MARKET_STRUCTURE_DEADLINE_FRACTION", "3/2"),
        ("MARKET_STRUCTURE_LATE_VERSIONS", "yes"),
    ],
)
def test_bad_settings_are_rejected(name: str, value: str) -> None:
    with pytest.raises(MarketStructureSettingsError):
        MarketStructureEnvironment({name: value}).settings()


def test_service_settings_carry_the_module_settings_and_fail_fast() -> None:
    base = {"RABBITMQ_USERNAME": "user", "RABBITMQ_PASSWORD_FILE": "/run/secrets/x"}

    assert Settings.from_environment(base).market_structure == RunSettings()
    with pytest.raises(ConfigurationError):
        Settings.from_environment({**base, "MARKET_STRUCTURE_LATE_VERSIONS": "maybe"})


def test_the_catalog_builds_market_structure_with_its_settings() -> None:
    catalog = BuiltInStrategies(RunSettings(h1=AtrSettings(3))).catalog()

    strategy = catalog.create("market-structure", {})

    assert isinstance(strategy, MarketStructureStrategy)
    assert isinstance(BuiltInStrategies().catalog().create("market-structure", {}), MarketStructureStrategy)


def test_demo_strategies_have_no_live_supervision() -> None:
    catalog = BuiltInStrategies().catalog()

    for strategy_id in ("every-fifth-candle", "demo-buy", "demo-sell", "demo-message", "demo-h1-direction"):
        assert catalog.create(strategy_id, {}).live_supervision() is None


# --- candle produced_at


def test_the_decoder_keeps_produced_at() -> None:
    message = {
        "message_id": str(uuid.uuid4()),
        "type": "candle.closed",
        "schema_version": 1,
        "produced_at": "2026-11-13T10:00:02.004Z",
        "producer": "market-data",
        "payload": {
            "instrument": "EURUSD",
            "timeframe": "M1",
            "open_time": "2026-11-13T09:59:00Z",
            "open": "1.08000",
            "high": "1.08100",
            "low": "1.07900",
            "close": "1.08050",
            "is_closed": True,
            "source": "synthetic",
            "sequence": 7,
        },
    }

    candle = CandleMessageDecoder().decode(json.dumps(message).encode())

    assert candle.produced_at == datetime(2026, 11, 13, 10, 0, 2, 4000, tzinfo=UTC)


def test_a_naive_produced_at_is_rejected() -> None:
    with pytest.raises(InvalidCandleError):
        Candle("EURUSD", "M1", FIRST_HOUR, D(1), D(1), D(1), D(1), True, 1, produced_at=datetime(2026, 1, 1))
