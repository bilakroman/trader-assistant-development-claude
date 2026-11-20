"""Integration test of the run process against the compose Kafka and a stub `market-data`.

The stub serves the REST history from the test process and publishes a scripted candle stream to
`market.candles.v1` as the `market-data` account. Every run is a real child process (`LiveRunWorker`, the
supervisor's launcher), so warm-up, key filtering, the Kafka consumer and producer, the exit codes and the
counters are the production ones. Each test uses its own instrument, so nothing else on the topic interferes.
Needs Kafka and the secret files (`make integration-strategy-execution`).
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from adapters.process_run_launcher import ProcessRunLauncher
from application.candle_metrics import TimeframeRole
from application.run_exit_code import RunExitCode
from application.run_launcher import RunStatus
from application.run_monitor import RunMonitor
from application.run_registry import RunRegistry
from domain.run import Run
from domain.run_record import RunRecord
from domain.run_status import ReportedState, StatusReason
from entrypoints.live_run_worker import LiveRunWorker
from entrypoints.settings import Settings
from tests.fakes import RecordingReporter
from tests.integration.broker_access import EVENTS_TOPIC, KAFKA_BOOTSTRAP, SECRETS_DIR, TopicReader
from tests.integration.stub_market_data import (
    BASE_TIME,
    CandleFactory,
    CandleStream,
    StubMarketData,
    timestamp,
)
from tests.support import ContractSchemas

pytestmark = pytest.mark.integration

SCHEMAS = ContractSchemas()
WAIT_S = 60.0
QUIET_S = 3.0
M5_PER_HOUR = 12


class RunUnderTest:
    """One run process of one strategy on a private instrument, with a stub market-data and a reader."""

    def __init__(self, strategy_id: str, tmp_path: Path) -> None:
        self.instrument = f"IT{uuid.uuid4().hex[:8].upper()}"
        self.factory = CandleFactory(self.instrument)
        self.market_data = StubMarketData()
        self.stream = CandleStream()
        self.reader = TopicReader(EVENTS_TOPIC)
        password = tmp_path / "unused-amqp-password"
        password.write_text("unused", encoding="utf-8")
        settings = Settings.from_environment(
            {
                "KAFKA_BOOTSTRAP": KAFKA_BOOTSTRAP,
                "KAFKA_USERNAME": "strategy-execution",
                "KAFKA_PASSWORD_FILE": str(SECRETS_DIR / "kafka_strategy_execution_password"),
                "RABBITMQ_USERNAME": "unused",
                "RABBITMQ_PASSWORD_FILE": str(password),
                "MARKET_DATA_URL": self.market_data.url,
                "LOG_LEVEL": "info",
            }
        )
        self.launcher = ProcessRunLauncher(LiveRunWorker(settings), 1)
        self.run = Run(uuid.uuid4(), strategy_id, self.instrument, "M5", {})
        self.reporter = RecordingReporter()
        registry = RunRegistry()
        registry.add(RunRecord(self.run, uuid.uuid4()))
        self.monitor = RunMonitor(registry, self.launcher, self.reporter, logging.getLogger("it"))

    def serve_history(self, timeframe: str, *candles: dict[str, Any]) -> None:
        self.market_data.histories[(self.instrument, timeframe)] = list(candles)

    def start(self) -> None:
        self.launcher.launch(self.run)

    def wait_for(self, status: RunStatus) -> None:
        deadline = time.monotonic() + WAIT_S
        while time.monotonic() < deadline:
            if self.launcher.report(self.run.run_id).status is status:
                return
            time.sleep(0.2)
        raise AssertionError(f"run did not reach {status}: {self.launcher.report(self.run.run_id)}")

    def publish(self, *candles: dict[str, Any]) -> None:
        for candle in candles:
            self.stream.publish(candle)

    def wait_for_main_candles(self, count: int) -> None:
        deadline = time.monotonic() + WAIT_S
        while time.monotonic() < deadline:
            if self.launcher.counters.candles_total(TimeframeRole.MAIN) >= count:
                return
            time.sleep(0.2)
        total = self.launcher.counters.candles_total(TimeframeRole.MAIN)
        raise AssertionError(f"only {total} of {count} main candles were processed")

    def events(self) -> list[dict[str, Any]]:
        """The events of this run, read until the topic was quiet for a moment; every message is validated."""
        self.reader.read(QUIET_S)
        own = [m for m in self.reader.messages if m["payload"]["run_id"] == str(self.run.run_id)]
        for message in own:
            assert SCHEMAS.errors("strategy-event-message.schema.json", message) == [], message
            payload = message["payload"]
            assert message["message_id"] == payload["event_id"]
            assert payload["event_id"] == str(uuid.uuid5(self.run.run_id, str(payload["sequence"])))
            assert payload["strategy_id"] == self.run.strategy_id
        return own

    def close(self) -> None:
        self.launcher.stop(self.run.run_id, 10.0)
        self.market_data.close()
        self.reader.close()


RunFactory = Callable[[str], RunUnderTest]


@pytest.fixture
def make_run(tmp_path: Path) -> Iterator[RunFactory]:
    created: list[RunUnderTest] = []

    def build(strategy_id: str) -> RunUnderTest:
        scenario = RunUnderTest(strategy_id, tmp_path)
        created.append(scenario)
        return scenario

    yield build
    for scenario in created:
        scenario.close()


def summary(events: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
    """What the oracles compare: sequence, type, event_time, text and the price attributes of every event."""
    return [
        (
            e["payload"]["sequence"],
            e["payload"]["type"],
            e["payload"]["event_time"],
            e["payload"]["content"]["text"],
            e["payload"]["details"].get("price"),
            e["payload"]["details"].get("stop_loss"),
            e["payload"]["details"].get("take_profit"),
        )
        for e in events
    ]


def m5_time(index: int) -> str:
    return timestamp(BASE_TIME + timedelta(minutes=5 * index))


def test_every_fifth_candle_marks_the_fifth_and_tenth_candle(make_run: RunFactory) -> None:
    scenario: RunUnderTest = make_run("every-fifth-candle")
    scenario.serve_history("M5")
    scenario.start()
    scenario.wait_for(RunStatus.CONSUMING)

    scenario.publish(*[scenario.factory.candle("M5", i) for i in range(12)])
    scenario.wait_for_main_candles(12)

    assert summary(scenario.events()) == [
        (1, "MARKER", m5_time(4), "5", "1.08040", None, None),
        (2, "MARKER", m5_time(9), "10", "1.08090", None, None),
    ]


def test_demo_buy_signals_every_twelfth_candle_with_stop_loss_and_take_profit(make_run: RunFactory) -> None:
    scenario: RunUnderTest = make_run("demo-buy")
    scenario.serve_history("M5")
    scenario.start()
    scenario.wait_for(RunStatus.CONSUMING)

    scenario.publish(*[scenario.factory.candle("M5", i) for i in range(24)])
    scenario.wait_for_main_candles(24)

    assert summary(scenario.events()) == [
        (1, "BUY", m5_time(11), "BUY 1", "1.08110", "1.07894", "1.08542"),
        (2, "BUY", m5_time(23), "BUY 2", "1.08230", "1.08014", "1.08663"),
    ]


def test_demo_sell_signals_every_twelfth_candle_with_mirrored_levels(make_run: RunFactory) -> None:
    scenario: RunUnderTest = make_run("demo-sell")
    scenario.serve_history("M5")
    scenario.start()
    scenario.wait_for(RunStatus.CONSUMING)

    scenario.publish(*[scenario.factory.candle("M5", i) for i in range(24)])
    scenario.wait_for_main_candles(24)

    assert summary(scenario.events()) == [
        (1, "SELL", m5_time(11), "SELL 1", "1.08110", "1.08326", "1.07678"),
        (2, "SELL", m5_time(23), "SELL 2", "1.08230", "1.08446", "1.07797"),
    ]


def test_demo_message_reports_each_closed_hour_once_from_the_next_main_candle(make_run: RunFactory) -> None:
    scenario: RunUnderTest = make_run("demo-message")
    scenario.serve_history("M5")
    scenario.serve_history("H1", scenario.factory.candle("H1", -1))
    scenario.start()
    scenario.wait_for(RunStatus.CONSUMING)
    hour_9 = scenario.factory.candle("H1", 0, open_="1.03402", high="1.03511", low="1.03388", close="1.03495")

    # Stream order of contracts/streams.md rule 6: the M5 candle closing the hour comes before the H1 candle.
    scenario.publish(*[scenario.factory.candle("M5", i) for i in range(M5_PER_HOUR)])
    scenario.publish(hour_9)
    scenario.publish(*[scenario.factory.candle("M5", i) for i in range(M5_PER_HOUR, M5_PER_HOUR + 2)])
    scenario.wait_for_main_candles(M5_PER_HOUR + 2)

    assert summary(scenario.events()) == [
        (1, "MESSAGE", m5_time(12), "H1 closed: O 1.03402 H 1.03511 L 1.03388 C 1.03495", None, None, None)
    ]
    assert scenario.launcher.counters.candles_total(TimeframeRole.EXTRA) == 1


def test_demo_h1_direction_buys_after_an_up_hour_sells_after_a_down_hour_and_ignores_a_doji(
    make_run: RunFactory,
) -> None:
    scenario: RunUnderTest = make_run("demo-h1-direction")
    scenario.serve_history("M5")
    scenario.serve_history("H1", scenario.factory.candle("H1", -1))
    scenario.start()
    scenario.wait_for(RunStatus.CONSUMING)
    hours = [
        scenario.factory.candle("H1", 0, open_="1.10000", close="1.20000"),
        scenario.factory.candle("H1", 1, open_="1.20000", close="1.10000"),
        scenario.factory.candle("H1", 2, open_="1.15000", close="1.15000"),
    ]

    for hour_index, hour in enumerate(hours):
        first = hour_index * M5_PER_HOUR
        scenario.publish(*[scenario.factory.candle("M5", i) for i in range(first, first + M5_PER_HOUR)])
        scenario.publish(hour)
    scenario.publish(scenario.factory.candle("M5", 3 * M5_PER_HOUR))
    scenario.wait_for_main_candles(3 * M5_PER_HOUR + 1)

    assert summary(scenario.events()) == [
        (1, "BUY", m5_time(12), "BUY: H1 up", "1.08120", None, None),
        (2, "SELL", m5_time(24), "SELL: H1 down", "1.08240", None, None),
    ]


def test_warm_up_skips_the_strategy_and_drops_the_buffered_candles_it_contains(make_run: RunFactory) -> None:
    scenario: RunUnderTest = make_run("every-fifth-candle")
    warm_up = [scenario.factory.candle("M5", i) for i in range(5)]
    scenario.serve_history("M5", *warm_up)
    scenario.market_data.hold_answers()
    scenario.start()
    assert scenario.market_data.request_seen.wait(WAIT_S), "the run did not ask for its history"

    # The run waits for the history, so these candles are buffered; the first two are in the history.
    buffered = [*warm_up[3:], *[scenario.factory.candle("M5", i) for i in range(5, 15)]]
    scenario.publish(*buffered)
    scenario.market_data.release.set()
    scenario.wait_for(RunStatus.CONSUMING)
    scenario.wait_for_main_candles(len(buffered) - 2)

    assert summary(scenario.events()) == [
        (1, "MARKER", m5_time(9), "5", "1.08090", None, None),
        (2, "MARKER", m5_time(14), "10", "1.08140", None, None),
    ]
    assert scenario.market_data.requests == ["M5:1"]


def test_a_candle_before_the_previous_one_fails_the_run_with_data_rewound(make_run: RunFactory) -> None:
    scenario: RunUnderTest = make_run("every-fifth-candle")
    scenario.serve_history("M5")
    scenario.start()
    scenario.wait_for(RunStatus.CONSUMING)
    scenario.publish(*[scenario.factory.candle("M5", i) for i in range(4)])
    scenario.wait_for_main_candles(4)

    scenario.publish(scenario.factory.candle("M5", 1))
    scenario.wait_for(RunStatus.EXITED)
    exit_code = scenario.launcher.report(scenario.run.run_id).exit_code
    scenario.monitor.check()

    assert exit_code == RunExitCode.DATA_REWOUND.code
    [failed] = scenario.reporter.reports
    assert (failed.state, failed.reason) == (ReportedState.FAILED, StatusReason.DATA_REWOUND)


def test_a_timeframe_that_market_data_does_not_serve_rejects_the_start(make_run: RunFactory) -> None:
    scenario: RunUnderTest = make_run("demo-message")
    scenario.serve_history("M5")
    scenario.start()

    scenario.wait_for(RunStatus.EXITED)
    exit_code = scenario.launcher.report(scenario.run.run_id).exit_code
    scenario.monitor.check()

    assert exit_code == RunExitCode.START_REJECTED.code
    [failed] = scenario.reporter.reports
    assert (failed.state, failed.reason) == (ReportedState.FAILED, StatusReason.START_REJECTED)
    assert scenario.events() == []
