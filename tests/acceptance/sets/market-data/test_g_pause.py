"""Pause of the replay in the market-data set: AC-I9-07, 08, 09, 16 and NC-I9-01 (iteration 9, contract set
1.6.0; docs/design-i9.md "Replay pause", contracts/streams.md candles rules 9 and 10).

Every check configures market-data itself; the data is the import of test_b_import.py. The last check leaves
the set's own configuration (generator mode) behind.
"""

from __future__ import annotations

import time

import pytest

from acceptance.candlereader import SourceReader
from acceptance.config import DeployDefaults
from acceptance.contracts import ContractValidator
from acceptance.jsontypes import JsonObject
from acceptance.marketrules import RestartRules
from acceptance.marketset import MarketDataHost
from acceptance.oracle import CsvFixture, StreamOracle, parse_utc
from acceptance.polling import Poller
from acceptance.replaypause import (
    PAUSED,
    RUNNING,
    CandleObservation,
    PausedStart,
    PauseRules,
    ReplayControl,
)
from acceptance.rest import ApiResponse, GatewayApi
from acceptance.setconfig import SetSettings

SPEED_SETTING = "REPLAY_CANDLES_PER_SECOND"
# The default speed: no speed setting, the stack's own default applies.
DEFAULT_SPEED = {"MARKET_DATA_MODE": "replay"}
WITHOUT_PACING = {**DEFAULT_SPEED, SPEED_SETTING: "0"}
# M1 candles observed before the first pause, and the part of them that precedes the observed window.
RUNNING_M1 = 15
SETTLED_M1 = 5
RESUMED_M1 = 15
WATCH_PAUSED_S = 10.0
LONG_PAUSE_S = 20.0
BURST_WINDOW_S = 4.0
BURST_ALLOWANCE_S = 1.0
DELIVERY_S = 1.0
BOUNDARY_SILENCE_S = 3.0
# Replay time between a resume and the next pause: unequal, so that the pauses fall on different minutes.
GAPS_DEFAULT_SPEED_S = (1.0, 1.4, 1.8, 2.2, 2.6)
GAPS_WITHOUT_PACING_S = (0.1, 0.2, 0.15, 0.25, 0.1)
MINIMUM_CURSORS = 3
M1_AFTER_RESTART = 3
FINISH_TIMEOUT_S = 300.0
FINISH_POLL_S = 0.5
CONFLICT = (409, "CONFLICT")


@pytest.fixture(scope="module")
def control(market_api: GatewayApi) -> ReplayControl:
    """Pause and resume requests to market-data."""
    return ReplayControl(market_api)


@pytest.fixture(scope="module")
def rules(eurusd: CsvFixture, oracle: StreamOracle) -> PauseRules:
    """The rules of a paused stream on the EURUSD fixture."""
    return PauseRules(eurusd, oracle)


@pytest.fixture
def observation(set_settings: SetSettings, validator: ContractValidator) -> CandleObservation:
    """The candle topic, not yet observed."""
    return CandleObservation(set_settings.kafka_bootstrap, validator)


@pytest.mark.kind("behaviour")
def test_AC_I9_07_pause_and_resume(
    market_host: MarketDataHost,
    control: ReplayControl,
    rules: PauseRules,
    sources: SourceReader,
    observation: CandleObservation,
) -> None:
    """200 paused; 10 s without a message and with the same cursor; after the resume the next M1 follows,
    every key's sequence without gap or repeat; a second pause or resume answers 200."""
    market_host.configure(DEFAULT_SPEED)
    with observation:
        market_host.start()
        observation.wait_for_m1(RUNNING_M1)
        paused = control.pause()
        end = observation.end_offset()
        observation.assert_silent(end, WATCH_PAUSED_S)
        assert sources.read() == paused, f"the source changed while paused: {paused} -> {sources.read()}"
        again = control.pause()
        assert again == paused, f"a second pause changed the source: {paused} -> {again}"
        observation.assert_silent(end, BOUNDARY_SILENCE_S)
        before = len(observation.m1())
        control.resume()
        control.resume()
        observation.wait_for_m1(before + RESUMED_M1)
        messages = observation.messages()
        m1 = observation.m1()
    cursor = parse_utc(str(paused["cursor_time"]))
    assert parse_utc(str(m1[before - 1].payload["open_time"])) == cursor, (
        f"the last M1 before the resume is {m1[before - 1].payload['open_time']}, cursor_time {cursor}"
    )
    assert parse_utc(str(m1[before].payload["open_time"])) == rules.next_row_after(cursor).open_time, (
        f"the first M1 after the resume is {m1[before].payload['open_time']}, the pause was at {cursor}"
    )
    window = messages[messages.index(m1[SETTLED_M1]) :]
    rules.m1_follow_the_rows(window)
    rules.sequences_without_gap_or_repeat(window)


@pytest.mark.kind("behaviour")
def test_AC_I9_08_no_burst_after_a_resume(
    market_host: MarketDataHost,
    control: ReplayControl,
    observation: CandleObservation,
    deploy_defaults: DeployDefaults,
) -> None:
    """At the default speed, 4 s after a resume that follows a pause of 20 s: at most speed x 4 s plus one
    second of speed M1 candles."""
    speed = float(deploy_defaults.value(SPEED_SETTING))
    market_host.configure(DEFAULT_SPEED)
    with observation:
        market_host.start()
        observation.wait_for_m1(RUNNING_M1)
        control.pause()
        observation.assert_silent(observation.end_offset(), LONG_PAUSE_S)
        resumed_at = time.monotonic()
        control.resume()
        time.sleep(BURST_WINDOW_S + DELIVERY_S)
        arrivals = [message.record.received_at - resumed_at for message in observation.m1()]
    counted = sum(1 for after in arrivals if 0 <= after <= BURST_WINDOW_S)
    limit = speed * (BURST_WINDOW_S + BURST_ALLOWANCE_S)
    assert 0 < counted <= limit, (
        f"{counted} M1 candles in {BURST_WINDOW_S:.0f} s after the resume, expected 1 .. {limit:.0f}"
    )


class PausedBoundary:
    """One pause of a running replay, judged at once: the last minute is complete and nothing follows it."""

    def __init__(self, control: ReplayControl, rules: PauseRules, observation: CandleObservation) -> None:
        """Pause through control, judge what observation saw with rules."""
        self._control = control
        self._rules = rules
        self._observation = observation

    def check(self) -> str:
        """Pause and judge; return the cursor_time of the pause (the replay stays paused)."""
        paused = self._control.pause()
        end = self._observation.end_offset()
        self._observation.assert_silent(end, BOUNDARY_SILENCE_S)
        cursor = str(paused["cursor_time"])
        self._rules.last_minute_is_complete(self._observation.messages(), cursor)
        return cursor


@pytest.mark.kind("behaviour")
def test_AC_I9_09_pause_boundary_at_default_speed(
    market_host: MarketDataHost,
    control: ReplayControl,
    rules: PauseRules,
    observation: CandleObservation,
) -> None:
    """Several pauses at the default speed: each time the last M1 has its M3, M5, M15 and H1 versions."""
    market_host.configure(DEFAULT_SPEED)
    boundary = PausedBoundary(control, rules, observation)
    cursors = []
    with observation:
        market_host.start()
        observation.wait_for_m1(1)
        for gap in GAPS_DEFAULT_SPEED_S:
            time.sleep(gap)
            cursors.append(boundary.check())
            control.resume()
    assert len(set(cursors)) >= MINIMUM_CURSORS, f"the pauses did not fall on different minutes: {cursors}"


@pytest.mark.kind("behaviour")
def test_AC_I9_09_pause_boundary_without_pacing(
    market_host: MarketDataHost,
    control: ReplayControl,
    rules: PauseRules,
    observation: CandleObservation,
    sources: SourceReader,
) -> None:
    """The same at speed 0, the replay paused from its first moment on."""
    market_host.configure(WITHOUT_PACING)
    boundary = PausedBoundary(control, rules, observation)
    cursors = []
    with observation:
        PausedStart(market_host, control).start()
        for gap in GAPS_WITHOUT_PACING_S:
            control.resume()
            time.sleep(gap)
            cursors.append(boundary.check())
        source = sources.read()
    assert len(set(cursors)) >= MINIMUM_CURSORS, f"the pauses did not fall on different minutes: {cursors}"
    assert str(source["cursor_time"]) < str(source["data_last_time"]), f"no pause mid-replay: {source}"


@pytest.mark.kind("behaviour")
def test_AC_I9_16_restart_forgets_the_pause(
    market_host: MarketDataHost,
    control: ReplayControl,
    sources: SourceReader,
    observation: CandleObservation,
    eurusd: CsvFixture,
) -> None:
    """A paused service is restarted: `running`, and candles are published by the restart rules (D-059,
    from-start: the first row again, sequences continue)."""
    market_host.configure(DEFAULT_SPEED)
    with observation:
        market_host.start()
        observation.wait_for_m1(RUNNING_M1)
        control.pause()
        observation.assert_silent(observation.end_offset(), BOUNDARY_SILENCE_S)
        boundary = len(observation.messages())
        assert sources.read()["state"] == PAUSED
        market_host.restart()
        assert sources.read()["state"] == RUNNING, f"after the restart: {sources.read()}"

        def rewound() -> int | None:
            return RestartRules.first_rewound(observation.messages()[boundary:])

        offset = Poller(FINISH_POLL_S).until(rewound, FINISH_TIMEOUT_S, "the first candle after the restart")
        published = len(observation.m1())
        observation.wait_for_m1(published + M1_AFTER_RESTART)
        messages = observation.messages()
    RestartRules.rewound_to_first_row_and_sequences_continue(messages, boundary + offset, eurusd)


class Refusal:
    """A pause and a resume that market-data must refuse."""

    def __init__(self, control: ReplayControl) -> None:
        """Send through control."""
        self._control = control

    def check(self) -> None:
        """Both answer 409 CONFLICT."""
        for name, reply in (("pause", self._control.pause_reply()), ("resume", self._control.resume_reply())):
            assert self._outcome(reply) == CONFLICT, f"{name} answered {reply.status_code}: {reply.body}"

    @staticmethod
    def _outcome(reply: ApiResponse) -> tuple[int, object]:
        return reply.status_code, reply.body.get("code")


@pytest.mark.kind("behaviour")
def test_NC_I9_01_refused_after_finished(
    market_host: MarketDataHost,
    control: ReplayControl,
    sources: SourceReader,
    observation: CandleObservation,
) -> None:
    """After `finished`: 409 CONFLICT for both, the source unchanged and nothing published."""
    market_host.configure_and_start(WITHOUT_PACING)

    def finished() -> JsonObject | None:
        source = sources.read()
        return source if source["state"] == "finished" else None

    before = Poller(FINISH_POLL_S).until(finished, FINISH_TIMEOUT_S, "`finished`")
    time.sleep(BOUNDARY_SILENCE_S)
    with observation:
        end = observation.end_offset()
        Refusal(control).check()
        observation.assert_silent(end, BOUNDARY_SILENCE_S)
    assert sources.read() == before, f"the source changed: {before} -> {sources.read()}"


@pytest.mark.kind("behaviour")
def test_NC_I9_01_refused_in_generator_mode(
    market_host: MarketDataHost,
    control: ReplayControl,
    sources: SourceReader,
    observation: CandleObservation,
) -> None:
    """In generator mode: 409 CONFLICT for both; mode and state unchanged, candles keep coming."""
    market_host.configure_and_start({})
    before = sources.read()
    assert before["mode"] == "generator", before
    with observation:
        Refusal(control).check()
        observation.wait_for_growth(observation.end_offset())
    after = sources.read()
    kept = ("mode", "source", "instrument", "state")
    assert [after[name] for name in kept] == [before[name] for name in kept], f"{before} -> {after}"
