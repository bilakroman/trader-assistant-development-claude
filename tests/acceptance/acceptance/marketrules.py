"""The rules the market-data checks apply to a replay, its REST answers and the candle stream.

Moved unchanged from the iteration 3 suite (checks/test_i3_replay.py and checks/test_i3_runs.py, T-I4-05): the
same conditions, now applied to what market-data itself serves and publishes.
"""

from __future__ import annotations

import statistics
from datetime import datetime, timedelta

from acceptance.candlereader import CandleComparison
from acceptance.jsontypes import JsonObject
from acceptance.kafka import ParsedMessage
from acceptance.oracle import (
    AGGREGATED,
    MINUTES,
    CsvFixture,
    OracleCandle,
    StreamOracle,
    format_utc,
    parse_utc,
)
from acceptance.replaywatch import ReplayRecording, Snapshot

RATE_TOLERANCE = 0.2
RATE_WINDOW_S = 2.0
RATE_WINDOW_START_S = 1.0
# The order of the aggregates after an M1 version (streams.md rule 6): M3 first from contract set 1.3.0.
TIMEFRAME_RANK = {"M3": 0, "M5": 1, "M15": 2, "H1": 3}
M1 = "M1"
CLOSED_TYPE = "candle.closed"


class ReplayRules:
    """AC-I3-04 and AC-I3-05 on the REST snapshots and arrival times of one watched replay."""

    @staticmethod
    def served_equals_published(snapshot: Snapshot, eurusd: CsvFixture) -> None:
        """The M1 candles served equal the fixture rows up to the cursor; histdata candles without volume."""
        served = snapshot.with_to[M1]
        assert served, "no M1 candle served"
        last = parse_utc(str(served[-1]["open_time"]))
        assert snapshot.cursor_before <= last <= snapshot.cursor_after, (
            f"last served M1 {last} is outside the cursor interval "
            f"{snapshot.cursor_before} .. {snapshot.cursor_after}"
        )
        difference = CandleComparison.difference(served, eurusd.up_to(last))
        assert difference is None, (
            f"the M1 candles served differ from the fixture rows up to the cursor: {difference}"
        )
        for timeframe, items in snapshot.with_to.items():
            for item in items:
                assert item["source"] == "histdata" and "volume" not in item, (timeframe, item)
                assert timeframe != M1 or item["is_closed"] is True, item

    @staticmethod
    def rate_within_tolerance(recording: ReplayRecording, rate: int) -> None:
        """The median rate of the 2 s windows of the replay is within 20 % of the configured rate.

        The median, not one window: a loaded laptop stalls single windows; the pacing is what is checked.
        """
        times = [
            arrival
            for message, arrival in zip(recording.messages, recording.arrival_times, strict=False)
            if message.payload["timeframe"] == M1
        ]
        first, last = times[0] + RATE_WINDOW_START_S, times[-1] - RATE_WINDOW_START_S
        rates = []
        start = first
        while start + RATE_WINDOW_S <= last:
            counted = sum(1 for arrival in times if start <= arrival < start + RATE_WINDOW_S)
            rates.append(counted / RATE_WINDOW_S)
            start += RATE_WINDOW_S
        assert rates, "the replay was shorter than one measuring window"
        measured = statistics.median(rates)
        assert abs(measured - rate) <= RATE_TOLERANCE * rate, (
            f"median {measured:.1f} candles per second over {len(rates)} windows of {RATE_WINDOW_S:.0f} s "
            f"({[round(r) for r in rates]}), configured {rate}"
        )

    @classmethod
    def history_limited_to_cursor(cls, snapshot: Snapshot, eurusd: CsvFixture, oracle: StreamOracle) -> None:
        """No candle later than the cursor; closed aggregates hold no later minute and equal the oracle."""
        cursor = snapshot.cursor_after
        for variant, grouped in (("to=far future", snapshot.with_to), ("no to", snapshot.without_to)):
            for timeframe, items in grouped.items():
                for item in items:
                    opened = parse_utc(str(item["open_time"]))
                    assert opened <= cursor, (
                        f"{variant} {timeframe}: candle {item['open_time']} is later than the cursor {cursor}"
                    )
                    if timeframe == M1:
                        continue
                    if item["is_closed"]:
                        last_slot = opened + timedelta(minutes=MINUTES[timeframe] - 1)
                        assert last_slot <= cursor or cls._gap_closed(opened, timeframe, cursor), (
                            f"{variant} {timeframe}: closed candle {item['open_time']} "
                            f"holds minutes after {cursor}"
                        )
                    else:
                        cls._open_aggregate_matches(item, timeframe, snapshot, eurusd, oracle)
        cls._closed_aggregates_equal_oracle(snapshot, oracle)

    @staticmethod
    def _gap_closed(opened: datetime, timeframe: str, cursor: datetime) -> bool:
        """A candle closed by a later interval's first candle: the cursor is past the end of its interval."""
        return opened + timedelta(minutes=MINUTES[timeframe]) <= cursor

    @staticmethod
    def _open_aggregate_matches(
        item: JsonObject, timeframe: str, snapshot: Snapshot, eurusd: CsvFixture, oracle: StreamOracle
    ) -> None:
        opened = parse_utc(str(item["open_time"]))
        candidates = [
            oracle.aggregate_of(timeframe, opened, eurusd.up_to(row.open_time))
            for row in eurusd.rows
            if snapshot.cursor_before <= row.open_time <= snapshot.cursor_after
        ]
        served = OracleCandle.from_json(item).as_tuple()
        assert any(c is not None and c.as_tuple() == served for c in candidates), (
            f"{timeframe} candle {item['open_time']} in progress does not equal an aggregate "
            "of the rows up to the cursor"
        )

    @staticmethod
    def _closed_aggregates_equal_oracle(snapshot: Snapshot, oracle: StreamOracle) -> None:
        for timeframe in (timeframe for timeframe in snapshot.with_to if timeframe != M1):
            expected = {c.open_time: c for c in oracle.closed(timeframe)}
            for item in snapshot.with_to[timeframe]:
                if not item["is_closed"]:
                    continue
                opened = parse_utc(str(item["open_time"]))
                assert opened in expected, (
                    f"{timeframe} candle {item['open_time']} does not exist in the oracle"
                )
                assert OracleCandle.from_json(item).as_tuple() == expected[opened].as_tuple(), (
                    f"{timeframe} {item['open_time']}: {item}"
                )


class StreamRules:
    """AC-I3-07: the rules of market.candles.v1 over a whole replay."""

    @staticmethod
    def sequences_and_times_increase(messages: list[ParsedMessage]) -> None:
        """Per key: sequence increases, open_time never goes back, nothing follows a closed version."""
        last_sequence: dict[str, int] = {}
        last_time: dict[str, str] = {}
        closed_at: dict[tuple[str, str], bool] = {}
        for message in messages:
            key, payload = str(message.record.key), message.payload
            assert key == f"{payload['instrument']}:{payload['timeframe']}", (
                f"key {key} does not match {payload}"
            )
            assert payload["sequence"] > last_sequence.get(key, 0), (
                f"sequence of {key} does not increase at {payload}"
            )
            last_sequence[key] = payload["sequence"]
            assert payload["open_time"] >= last_time.get(key, ""), (
                f"open_time of {key} goes back at {payload}"
            )
            last_time[key] = payload["open_time"]
            candle = (key, payload["open_time"])
            assert not closed_at.get(candle), (
                f"{key} {payload['open_time']}: a version follows its closed version"
            )
            closed_at[candle] = payload["is_closed"]
            if payload["timeframe"] == M1:
                assert message.body["type"] == CLOSED_TYPE, f"M1 message {payload} is not candle.closed"

    @staticmethod
    def m1_before_aggregates_in_order(messages: list[ParsedMessage]) -> None:
        """After each M1 message the aggregates of that minute follow in the order (M3,) M5, M15, H1."""
        rank = -1
        seen_m1 = False
        for message in messages:
            timeframe = message.payload["timeframe"]
            if timeframe == M1:
                rank, seen_m1 = -1, True
                continue
            assert seen_m1, "an aggregate was published before any M1 candle"
            assert TIMEFRAME_RANK[timeframe] >= rank, (
                f"{timeframe} {message.payload['open_time']} follows a coarser timeframe in the same minute"
            )
            rank = TIMEFRAME_RANK[timeframe]

    @staticmethod
    def every_aggregate_after_each_m1(messages: list[ParsedMessage], order: tuple[str, ...]) -> None:
        """After each M1 message every aggregate of `order` follows once, in that order (a candle closed by
        the gap and the version of the next one are two messages of one timeframe in a row)."""
        groups: list[list[str]] = []
        for message in messages:
            timeframe = str(message.payload["timeframe"])
            if timeframe == M1:
                groups.append([])
                continue
            assert groups, "an aggregate was published before any M1 candle"
            if not groups[-1] or groups[-1][-1] != timeframe:
                groups[-1].append(timeframe)
        assert groups, "no M1 candle was published"
        for position, group in enumerate(groups):
            assert tuple(group) == order, (
                f"after M1 candle number {position + 1} the aggregates follow as {group}, "
                f"expected {list(order)}"
            )

    @staticmethod
    def closed_candles_equal_oracle(
        messages: list[ParsedMessage], oracle: StreamOracle, timeframes: tuple[str, ...] = AGGREGATED
    ) -> None:
        """The closed aggregates published are exactly the oracle's."""
        for timeframe in timeframes:
            got = [
                OracleCandle.from_json(m.payload)
                for m in messages
                if m.payload["timeframe"] == timeframe and m.payload["is_closed"]
            ]
            expected = oracle.closed(timeframe)
            assert [c.as_tuple() for c in got] == [c.as_tuple() for c in expected], (
                f"{timeframe}: the closed candles published differ from the oracle "
                f"({len(got)} against {len(expected)})"
            )

    @staticmethod
    def aggregate_closes_after_its_minutes(messages: list[ParsedMessage]) -> None:
        """A closed aggregate appears only after every M1 candle of its interval that exists in the data."""
        m1_times = {m.payload["open_time"] for m in messages if m.payload["timeframe"] == M1}
        published: set[str] = set()
        for message in messages:
            payload = message.payload
            if payload["timeframe"] == M1:
                published.add(payload["open_time"])
                continue
            if not payload["is_closed"]:
                continue
            start = parse_utc(payload["open_time"])
            window = [
                format_utc(start + timedelta(minutes=minute))
                for minute in range(MINUTES[payload["timeframe"]])
                if format_utc(start + timedelta(minutes=minute)) in m1_times
            ]
            missing = [time for time in window if time not in published]
            assert not missing, (
                f"{payload['timeframe']} {payload['open_time']} closed before its M1 candles {missing[:3]}"
            )


class RestartRules:
    """AC-I3-09 (from-start) and AC-I3-10 (continue) on the stream around a restart of market-data."""

    @staticmethod
    def first_rewound(messages: list[ParsedMessage]) -> int | None:
        """Index of the first M1 message whose open_time is earlier than an earlier M1 message's."""
        newest = ""
        for index, message in enumerate(messages):
            if not str(message.record.key).endswith(f":{M1}"):
                continue
            opened = str(message.payload["open_time"])
            if opened < newest:
                return index
            newest = opened
        return None

    @staticmethod
    def rewound_to_first_row_and_sequences_continue(
        messages: list[ParsedMessage], index: int, eurusd: CsvFixture
    ) -> None:
        """The first candle after the restart is the first fixture row; every key's sequence continues."""
        earlier_max: dict[str, int] = {}
        for message in messages[:index]:
            key = str(message.record.key)
            earlier_max[key] = max(earlier_max.get(key, 0), int(message.payload["sequence"]))
        first = messages[index].payload
        assert first["open_time"] == format_utc(eurusd.first_time), (
            f"the first candle after the restart is {first['open_time']}"
        )
        seen = dict(earlier_max)
        for message in messages[index:]:
            key, sequence = str(message.record.key), int(message.payload["sequence"])
            assert sequence > seen.get(key, 0), (
                f"sequence of {key} does not continue above {seen.get(key)}: {sequence}"
            )
            seen[key] = sequence

    @staticmethod
    def no_candle_published_twice(messages: list[ParsedMessage], boundary: int, cursor: datetime) -> None:
        """Sequences continue; no M1 candle is published again; after the restart only later candles."""
        sequences: dict[str, int] = {}
        last_m1 = ""
        for position, message in enumerate(messages):
            payload = message.payload
            key = str(message.record.key)
            assert int(payload["sequence"]) > sequences.get(key, 0), (
                f"sequence of {key} does not continue: {payload}"
            )
            sequences[key] = int(payload["sequence"])
            if key.endswith(f":{M1}"):
                assert payload["open_time"] > last_m1, (
                    f"M1 {payload['open_time']} was published again after {last_m1}"
                )
                last_m1 = str(payload["open_time"])
                if position >= boundary:
                    assert parse_utc(str(payload["open_time"])) > cursor, (
                        f"M1 {payload['open_time']} is not later than the cursor {cursor}"
                    )
