"""Replay checks of the market-data set on one watched replay: AC-I3-04, 05, 06, 07 and NC-I3-05 (replay).

Moved from checks/test_i3_replay.py and checks/test_i3_import.py::test_NC_I3_05_replay with the same
conditions; the REST answers come from market-data itself instead of the gateway. The part of AC-I3-05 that
needs the whole stack (the internal path is not served by gateway or web, no container port of it is
published) stays in the system set.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from acceptance.bridge import HostBridge
from acceptance.candlereader import CandleComparison, CandleReader, ImportedReader, SourceReader
from acceptance.contracts import ContractValidator
from acceptance.marketrules import ReplayRules, StreamRules
from acceptance.marketset import MarketDataHost
from acceptance.oracle import AGGREGATED, CsvFixture, OracleCandle, StreamOracle, format_utc
from acceptance.replaywatch import ReplayRecording, ReplayWatcher
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings

RATE = 100
REPLAY = {"MARKET_DATA_MODE": "replay", "REPLAY_CANDLES_PER_SECOND": str(RATE)}
INSTRUMENT = "EURUSD"
UNKNOWN_INSTRUMENT = "USDJPY"
SMALL_LIMIT = 100


@pytest.fixture(scope="module")
def recording(
    set_settings: SetSettings,
    validator: ContractValidator,
    bridge: HostBridge,
    market_host: MarketDataHost,
    sources: SourceReader,
    reader: CandleReader,
    eurusd: CsvFixture,
) -> ReplayRecording:
    """One replay at 100 candles per second, watched from its first message to the end of the data."""
    market_host.configure(REPLAY)
    watcher = ReplayWatcher(
        bridge, validator, set_settings.kafka_bootstrap, sources, reader, len(eurusd.rows)
    )
    return watcher.watch()


def test_AC_I3_04_replay_start(recording: ReplayRecording, eurusd: CsvFixture) -> None:
    """Source state, first candle, histdata candles without volume, served = published, rate."""
    first = recording.first_source
    assert (first["mode"], first["source"], first["instrument"]) == ("replay", "histdata", INSTRUMENT)
    assert first["data_first_time"] == format_utc(eurusd.first_time), first
    assert first["data_last_time"] == format_utc(eurusd.last_time), first
    m1 = [m.payload for m in recording.messages if m.payload["timeframe"] == "M1"]
    assert m1, "no M1 message was published"
    assert OracleCandle.from_json(m1[0]).as_tuple() == eurusd.rows[0].as_tuple(), (
        f"the first candle published is {m1[0]['open_time']}, the first fixture row is {eurusd.first_time}"
    )
    assert all(
        m.body["type"] == "candle.closed" for m in recording.messages if m.payload["timeframe"] == "M1"
    )
    for message in recording.messages:
        payload = message.payload
        assert payload["source"] == "histdata" and "volume" not in payload, payload
    assert recording.snapshots, "no snapshot was taken while the replay ran"
    for snapshot in recording.snapshots:
        ReplayRules.served_equals_published(snapshot, eurusd)
    ReplayRules.rate_within_tolerance(recording, RATE)


def test_AC_I3_05_history_limited_to_cursor(
    recording: ReplayRecording, eurusd: CsvFixture, oracle: StreamOracle, market_api: GatewayApi
) -> None:
    """History never passes the cursor; the internal endpoint serves the fixture; unknown instrument 404."""
    for snapshot in recording.snapshots:
        ReplayRules.history_limited_to_cursor(snapshot, eurusd, oracle)
    reader = ImportedReader(market_api, INSTRUMENT)
    end = eurusd.last_time + timedelta(minutes=1)
    difference = CandleComparison.difference(reader.range("M1", eurusd.first_time, end), eurusd.rows)
    assert difference is None, f"internal M1: {difference}"
    for timeframe in AGGREGATED:
        served = reader.range(timeframe, eurusd.first_time - timedelta(hours=1), end)
        difference = CandleComparison.difference(served, oracle.closed(timeframe))
        assert difference is None, f"internal {timeframe}: {difference}"
    unknown = ImportedReader(market_api, UNKNOWN_INSTRUMENT).reply(
        "M1", **{"from": format_utc(eurusd.first_time), "to": format_utc(end)}
    )
    assert (unknown.status_code, unknown.body.get("code")) == (404, "NOT_FOUND"), unknown.body


def test_AC_I3_06_aggregation_with_gaps(
    recording: ReplayRecording, reader: CandleReader, oracle: StreamOracle, sources: SourceReader
) -> None:
    """After `finished`, M5, M15 and H1 are exactly the oracle's candles, gaps included."""
    assert recording.final_source["state"] == "finished", recording.final_source
    assert sources.read()["state"] == "finished"
    for timeframe in AGGREGATED:
        served = reader.history(timeframe)
        difference = CandleComparison.difference(served, oracle.closed(timeframe))
        assert difference is None, f"{timeframe}: {difference}"
        assert all(item["is_closed"] for item in served), f"{timeframe}: a candle is still open"


def test_AC_I3_07_stream_rules(recording: ReplayRecording, oracle: StreamOracle) -> None:
    """Stream rules on market.candles.v1 over the whole replay."""
    messages = recording.messages
    assert messages, "the topic recorded nothing"
    assert recording.messages_after_settle == 0, (
        f"{recording.messages_after_settle} messages after the last candle"
    )
    StreamRules.sequences_and_times_increase(messages)
    StreamRules.m1_before_aggregates_in_order(messages)
    StreamRules.closed_candles_equal_oracle(messages, oracle)
    StreamRules.aggregate_closes_after_its_minutes(messages)


def test_NC_I3_05_internal_endpoint_errors(
    recording: ReplayRecording, internal: ImportedReader, eurusd: CsvFixture
) -> None:
    """Missing from or to: 400; a range above the limit: at most `limit` candles, the oldest first."""
    assert recording.first_source["mode"] == "replay"
    start, end = format_utc(eurusd.first_time), format_utc(eurusd.last_time + timedelta(minutes=1))
    for missing, params in (("from", {"to": end}), ("to", {"from": start})):
        reply = internal.reply("M1", **params)
        assert (reply.status_code, reply.body.get("code")) == (400, "VALIDATION_FAILED"), (
            f"without {missing}: {reply.status_code} {reply.body}"
        )
    reply = internal.reply("M1", **{"from": start, "to": end, "limit": str(SMALL_LIMIT)})
    assert reply.status_code == 200 and len(reply.items) == SMALL_LIMIT, (
        f"{reply.status_code}: {len(reply.items)}"
    )
    assert [item["open_time"] for item in reply.items] == [
        format_utc(row.open_time) for row in eurusd.rows[:SMALL_LIMIT]
    ], "the candles are not the oldest ones in time order"
