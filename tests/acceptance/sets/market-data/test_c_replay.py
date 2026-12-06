"""Replay checks of the market-data set on one watched replay: AC-I3-04, 05, 06, 07, NC-I3-05 (replay), the M3
checks of iteration 4 on the same replay (AC-I4-08) and the upgrade of a store without M3 after it (AC-I4-09
b).

Moved from checks/test_i3_replay.py and checks/test_i3_import.py::test_NC_I3_05_replay with the same
conditions; the REST answers come from market-data itself instead of the gateway. The part of AC-I3-05 that
needs the whole stack (the internal path is not served by gateway or web, no container port of it is
published) stays in the system set.
"""

from __future__ import annotations

import time
from datetime import timedelta

import pytest

from acceptance.bridge import HostBridge
from acceptance.candlereader import CandleComparison, CandleReader, ImportedReader, SourceReader
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.kafka import TopicTap, ValidatedView
from acceptance.marketrules import ReplayRules, StreamRules
from acceptance.marketset import MarketDataHost
from acceptance.oracle import (
    AGGREGATED,
    AGGREGATED_WITH_M3,
    M3,
    CsvFixture,
    OracleCandle,
    StreamOracle,
    format_utc,
    parse_utc,
)
from acceptance.polling import Poller
from acceptance.replaywatch import ReplayRecording, ReplayWatcher
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings

RATE = 100
REPLAY = {"MARKET_DATA_MODE": "replay", "REPLAY_CANDLES_PER_SECOND": str(RATE)}
INSTRUMENT = "EURUSD"
UNKNOWN_INSTRUMENT = "USDJPY"
SMALL_LIMIT = 100
CANDLES_TOPIC = "market.candles.v1"
M3_MINUTES = 3
# AC-I4-09 (b): the replay has finished; market-data starts again with `continue` on the store without M3.
UPGRADE = {**REPLAY, "REPLAY_ON_RESTART": "continue"}
UPGRADE_KEYS = ("M1", "M5", "M15", "H1")
FINISH_TIMEOUT_S = 120.0
SETTLE_S = 3.0
POLL_S = 0.5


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


@pytest.mark.kind("behaviour")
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


@pytest.mark.kind("behaviour")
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


@pytest.mark.kind("behaviour")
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


@pytest.mark.kind("behaviour")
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


@pytest.mark.kind("behaviour")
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


@pytest.fixture(scope="module")
def oracle_with_m3(eurusd: CsvFixture) -> StreamOracle:
    """The oracle's stream of iteration 4: M3 first among the aggregates."""
    return StreamOracle(eurusd.rows, AGGREGATED_WITH_M3)


@pytest.mark.kind("behaviour")
def test_AC_I4_08_m3_on_the_stream(recording: ReplayRecording, oracle_with_m3: StreamOracle) -> None:
    """market.candles.v1 from the first message: closed M3 = oracle, aligned, M3 M5 M15 H1 after each M1."""
    messages = recording.messages
    m3 = [m.payload for m in messages if m.payload["timeframe"] == M3]
    assert m3, f"no M3 message among the {len(messages)} messages of the replay"
    misaligned = [p["open_time"] for p in m3 if parse_utc(str(p["open_time"])).minute % M3_MINUTES]
    assert not misaligned, f"M3 open_time not on a minute divisible by 3: {misaligned[:5]}"
    keys = {f"{p['instrument']}:{p['timeframe']}" for p in m3}
    assert keys == {f"{INSTRUMENT}:{M3}"}, keys
    sequences = [int(p["sequence"]) for p in m3]
    rising = all(later > earlier for earlier, later in zip(sequences, sequences[1:], strict=False))
    assert rising, f"sequence of {INSTRUMENT}:{M3} does not strictly increase"
    StreamRules.every_aggregate_after_each_m1(messages, AGGREGATED_WITH_M3)
    StreamRules.closed_candles_equal_oracle(messages, oracle_with_m3, (M3,))
    StreamRules.aggregate_closes_after_its_minutes(messages)


@pytest.mark.kind("behaviour")
def test_AC_I4_08_m3_history_and_internal_endpoint(
    recording: ReplayRecording,
    eurusd: CsvFixture,
    oracle_with_m3: StreamOracle,
    reader: CandleReader,
    internal: ImportedReader,
) -> None:
    """Public M3 history within the cursor during the replay, = oracle at the end; internal M3 = oracle."""
    assert recording.snapshots, "no snapshot was taken while the replay ran"
    for snapshot in recording.snapshots:
        ReplayRules.history_limited_to_cursor(snapshot.m3(), eurusd, oracle_with_m3)
    assert recording.final_source["state"] == "finished", recording.final_source
    expected = oracle_with_m3.closed(M3)
    served = reader.history(M3)
    difference = CandleComparison.difference(served, expected)
    assert difference is None, f"public M3 after the end of the data: {difference}"
    end = eurusd.last_time + timedelta(minutes=1)
    imported = internal.range(M3, eurusd.first_time - timedelta(hours=1), end)
    difference = CandleComparison.difference(imported, expected)
    assert difference is None, f"internal M3 over the full range: {difference}"


@pytest.mark.kind("behaviour")
def test_AC_I4_09_b_store_without_m3_gets_m3_at_start(
    set_settings: SetSettings,
    validator: ContractValidator,
    recording: ReplayRecording,
    market_host: MarketDataHost,
    sources: SourceReader,
    reader: CandleReader,
) -> None:
    """A store with M1, M5, M15, H1 and no M3, then a start: every M3 candle of the stored M1 period exists
    and equals the oracle; no M1 candle changed; the sequence of the other keys did not move back."""
    assert recording.final_source["state"] == "finished", recording.final_source
    market_host.configure(UPGRADE)
    market_host.drop_m3()
    before = market_host.stored_candles("ac-i4-09-before")
    assert M3 not in before.counts, f"M3 candles are still stored: {before.counts}"
    missing = [key for key in UPGRADE_KEYS if not before.counts.get(key)]
    assert not missing, f"the store lacks {missing} before the start: {before.counts}"
    tap = TopicTap(set_settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
    tap.start()
    try:
        market_host.start()
        Poller(POLL_S).until(
            lambda: True if sources.read()["state"] == "finished" else None, FINISH_TIMEOUT_S, "`finished`"
        )
        time.sleep(SETTLE_S)
        published = ValidatedView(tap, ContractKind.CANDLE_MESSAGE, validator).refresh()
    finally:
        tap.stop()
    after = market_host.stored_candles("ac-i4-09-after")
    assert after.m1_checksum == before.m1_checksum and after.counts["M1"] == before.counts["M1"], (
        "the stored M1 candles changed at the start"
    )
    for key in UPGRADE_KEYS:
        assert after.max_sequences[key] >= before.max_sequences[key], (
            f"the highest sequence of {key} moved back: "
            f"{before.max_sequences[key]} -> {after.max_sequences[key]}"
        )
    for message in published:
        timeframe = str(message.payload["timeframe"])
        if timeframe in before.max_sequences:
            assert int(message.payload["sequence"]) > before.max_sequences[timeframe], (
                f"{timeframe} published with sequence {message.payload['sequence']}, "
                f"not above the stored {before.max_sequences[timeframe]}"
            )
    stored_m1 = [OracleCandle.from_json(item) for item in reader.history("M1")]
    expected = StreamOracle(stored_m1, AGGREGATED_WITH_M3).closed(M3)
    served = reader.history(M3)
    difference = CandleComparison.difference(served, expected)
    assert difference is None, f"M3 built from the stored M1 candles: {difference}"
