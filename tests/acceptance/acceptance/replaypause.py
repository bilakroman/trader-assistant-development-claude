"""The pause of the replay: its two requests, the candle stream around it and the rules of a paused stream.

Written from contracts/streams.md (candles rules 9 and 10) and market-data.openapi.yaml (contract set 1.6.0).
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import httpx

from acceptance.contracts import ContractKind, ContractValidator
from acceptance.jsontypes import JsonObject
from acceptance.kafka import ParsedMessage, TopicTap, TopicWatermark, ValidatedView
from acceptance.marketset import MarketDataHost
from acceptance.oracle import (
    AGGREGATED_WITH_M3,
    M1,
    Alignment,
    CsvFixture,
    OracleCandle,
    StreamOracle,
    format_utc,
    parse_utc,
)
from acceptance.polling import Poller
from acceptance.rest import ApiResponse, GatewayApi

CANDLES_TOPIC = "market.candles.v1"
PAUSE_PATH = "/api/v1/source/pause"
RESUME_PATH = "/api/v1/source/resume"
PAUSED = "paused"
RUNNING = "running"
ONE_MINUTE = timedelta(minutes=1)
MESSAGE_TIMEOUT_S = 60.0
FIRST_ANSWER_TIMEOUT_S = 180.0
POLL_S = 0.1
FIRST_ANSWER_POLL_S = 0.05


class ReplayControl:
    """POST /api/v1/source/pause and /resume of market-data; every answer is validated."""

    def __init__(self, api: GatewayApi) -> None:
        """Use api that points at market-data."""
        self._api = api

    def pause_reply(self) -> ApiResponse:
        """The raw answer of a pause request."""
        return self._api.call("POST", PAUSE_PATH)

    def resume_reply(self) -> ApiResponse:
        """The raw answer of a resume request."""
        return self._api.call("POST", RESUME_PATH)

    def pause(self) -> JsonObject:
        """Pause; the answer must be 200 with state `paused`."""
        return self._accepted(self.pause_reply(), PAUSE_PATH, PAUSED)

    def resume(self) -> JsonObject:
        """Resume; the answer must be 200 with state `running`."""
        return self._accepted(self.resume_reply(), RESUME_PATH, RUNNING)

    def pause_when_reachable(self) -> JsonObject | None:
        """Pause, or None while market-data does not accept connections yet."""
        try:
            return self.pause()
        except httpx.TransportError:
            return None

    @staticmethod
    def _accepted(reply: ApiResponse, path: str, state: str) -> JsonObject:
        assert reply.status_code == 200, f"POST {path} answered {reply.status_code}: {reply.body}"
        assert reply.body["state"] == state, f"POST {path} answered state {reply.body['state']}, not {state}"
        return reply.body


class PausedStart:
    """Starts market-data and pauses the replay with the first request it accepts.

    The blocking start returns only when the container is healthy; a replay without pacing could have finished
    by then, so the start runs beside the requests.
    """

    def __init__(self, host: MarketDataHost, control: ReplayControl) -> None:
        """Start through host, pause through control."""
        self._host = host
        self._control = control

    def start(self) -> JsonObject:
        """The answer of the first accepted pause request, once market-data is ready."""
        with ThreadPoolExecutor(max_workers=1) as pool:
            started = pool.submit(self._host.start)
            answer = Poller(FIRST_ANSWER_POLL_S).until(
                self._control.pause_when_reachable,
                FIRST_ANSWER_TIMEOUT_S,
                "market-data to answer a pause request",
            )
            started.result()
        return answer


class CandleObservation:
    """market.candles.v1 from the start of the observation: validated messages and the end of the topic."""

    def __init__(self, bootstrap: str, validator: ContractValidator) -> None:
        """Observe the topic of the set's Kafka."""
        self._tap = TopicTap(bootstrap, CANDLES_TOPIC, from_beginning=False)
        self._view = ValidatedView(self._tap, ContractKind.CANDLE_MESSAGE, validator)
        self._watermark = TopicWatermark(bootstrap, CANDLES_TOPIC)

    def __enter__(self) -> CandleObservation:
        """Start observing."""
        self._tap.start()
        return self

    def __exit__(self, *_: object) -> None:
        """Stop observing."""
        self._tap.stop()

    def messages(self) -> list[ParsedMessage]:
        """Everything observed so far, validated."""
        return self._view.refresh()

    def m1(self) -> list[ParsedMessage]:
        """The M1 messages observed so far."""
        return [message for message in self.messages() if message.payload["timeframe"] == M1]

    def end_offset(self) -> int:
        """The end of the topic now, whether observed yet or not."""
        return self._watermark.end()

    def wait_for_m1(self, count: int) -> list[ParsedMessage]:
        """Wait until at least count M1 messages have been observed; return them."""

        def probe() -> list[ParsedMessage] | None:
            observed = self.m1()
            return observed if len(observed) >= count else None

        return Poller(POLL_S).until(probe, MESSAGE_TIMEOUT_S, f"{count} M1 messages")

    def wait_for_growth(self, offset: int) -> None:
        """Wait until something was published after the topic ended at offset."""
        Poller(POLL_S).until_true(
            lambda: self.end_offset() > offset, MESSAGE_TIMEOUT_S, "a new message on the topic"
        )

    def assert_silent(self, offset: int, seconds: float) -> None:
        """Nothing is published after the topic ended at offset, for seconds more."""
        time.sleep(seconds)
        published = self.end_offset() - offset
        assert published == 0, f"{published} messages were published while the replay was paused"


class PauseRules:
    """streams.md, candles rule 10, on the observed messages."""

    def __init__(self, fixture: CsvFixture, oracle: StreamOracle) -> None:
        """Compare with the imported rows of fixture; oracle aggregates them."""
        self._fixture = fixture
        self._oracle = oracle

    def next_row_after(self, moment: datetime) -> OracleCandle:
        """The first imported row later than moment."""
        return next(row for row in self._fixture.rows if row.open_time > moment)

    def m1_follow_the_rows(self, messages: list[ParsedMessage]) -> None:
        """The M1 messages are consecutive rows of the data: none skipped, none repeated."""
        published = [str(m.payload["open_time"]) for m in messages if m.payload["timeframe"] == M1]
        rows = [format_utc(row.open_time) for row in self._fixture.rows]
        assert published and published[0] in rows, f"unexpected M1 candles: {published[:3]}"
        first = rows.index(published[0])
        expected = rows[first : first + len(published)]
        differences = [pair for pair in zip(published, expected, strict=False) if pair[0] != pair[1]]
        assert published == expected, (
            f"M1 candles do not follow the data: (published, expected) {differences[:3]}"
        )

    @staticmethod
    def sequences_without_gap_or_repeat(messages: list[ParsedMessage]) -> None:
        """Per key every sequence is the previous one plus one."""
        last: dict[str, int] = {}
        for message in messages:
            key, sequence = str(message.record.key), int(message.payload["sequence"])
            previous = last.get(key)
            assert previous is None or sequence == previous + 1, (
                f"sequence of {key}: {sequence} follows {previous}"
            )
            last[key] = sequence

    def last_minute_is_complete(self, messages: list[ParsedMessage], cursor: str) -> None:
        """The last M1 is the cursor's candle, and after it every aggregated timeframe has its version: the
        aggregate of the rows up to the cursor, closed exactly when that is the interval's last slot."""
        positions = [index for index, m in enumerate(messages) if m.payload["timeframe"] == M1]
        assert positions, "no M1 candle was published"
        last = messages[positions[-1]].payload
        assert last["open_time"] == cursor, f"the last M1 is {last['open_time']}, cursor_time is {cursor}"
        moment = parse_utc(cursor)
        rows = self._fixture.up_to(moment)
        for timeframe in AGGREGATED_WITH_M3:
            start = Alignment.start(moment, timeframe)
            versions = [
                m.payload
                for m in messages[positions[-1] + 1 :]
                if m.payload["timeframe"] == timeframe and m.payload["open_time"] == format_utc(start)
            ]
            assert versions, f"pause at {cursor}: no {timeframe} version of {format_utc(start)} after the M1"
            expected = self._oracle.aggregate_of(timeframe, start, rows)
            assert expected is not None, f"the data has no row of {timeframe} {format_utc(start)}"
            version = versions[-1]
            assert OracleCandle.from_json(version).as_tuple() == expected.as_tuple(), (
                f"pause at {cursor}: {timeframe} is {version}, expected {expected.as_tuple()}"
            )
            closed = moment + ONE_MINUTE == start + expected.window
            assert version["is_closed"] is closed, f"pause at {cursor}: {timeframe} is_closed: {version}"
