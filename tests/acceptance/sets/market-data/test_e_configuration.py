"""Other configurations of market-data: NC-I3-02, AC-I3-14 (market-data part), NC-I3-03,
NC-I3-01 (service part) and, of iteration 4, NC-I4-01 and NC-I4-02 (MARKET_TIMEFRAMES and M3).

Moved from checks/test_i3_page.py::test_NC_I3_02, test_AC_I3_14 and checks/test_i3_import.py::test_NC_I3_01,
test_NC_I3_03 with the same conditions on market-data. Parts that stay elsewhere: the page of NC-I3-02 (web);
the run and the page of AC-I3-14 and, of NC-I3-01, `make up` printing the hint and no other service becoming
ready (system set: they need the host Makefile and the whole stack).
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator

import pytest

from acceptance.candlereader import CandleComparison, CandleReader, SourceReader
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.kafka import TopicTap, TopicWatermark, ValidatedView
from acceptance.marketset import MarketDataHost
from acceptance.oracle import AGGREGATED, CsvFixture, StreamOracle
from acceptance.polling import Poller
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings

CANDLES_TOPIC = "market.candles.v1"
QUIET_S = 5.0
FINISH_TIMEOUT_S = 300.0
POLL_S = 0.5
AFTER_THE_DATA = {"MARKET_DATA_MODE": "replay", "REPLAY_START_TIME": "2030-01-01T00:00:00Z"}
GBPUSD_REPLAY = {
    "MARKET_DATA_MODE": "replay",
    "MARKET_INSTRUMENT": "GBPUSD",
    "REPLAY_CANDLES_PER_SECOND": "100",
}
NC03_VALUES = (
    ("MARKET_DATA_MODE", "other"),
    ("REPLAY_ON_RESTART", "other"),
    ("REPLAY_CANDLES_PER_SECOND", "-1"),
)
NOT_IMPORTED = {"MARKET_DATA_MODE": "replay", "MARKET_INSTRUMENT": "USDJPY"}
UNREADY_EXIT = 2
IMPORT_HINT = "make import-histdata"
# NC-I4-01: the values of the contract enum (common.schema.json, contract set 1.3.0) the message must name.
TIMEFRAMES_VARIABLE = "MARKET_TIMEFRAMES"
ALLOWED_TIMEFRAMES = ("M1", "M3", "M5", "M15", "H1")
NC401_VALUES = (("nc-i4-01-m2", "M1,M2"), ("nc-i4-01-without-m1", "M5"))
# NC-I4-02: a stack without M3, watched for 12 x T (four M3 intervals) in generator mode.
WITHOUT_M3 = {TIMEFRAMES_VARIABLE: "M1,M5,M15,H1"}
WITHOUT_M3_WINDOW_T = 12


@pytest.fixture(scope="module", autouse=True)
def default_configuration_afterwards(market_host: MarketDataHost) -> Iterator[None]:
    """The set's own configuration of market-data again after the last configuration check."""
    yield
    market_host.configure_and_start({})


@pytest.mark.kind("behaviour")
def test_NC_I3_02_start_after_the_data(
    set_settings: SetSettings,
    validator: ContractValidator,
    market_host: MarketDataHost,
    sources: SourceReader,
) -> None:
    """REPLAY_START_TIME after the last candle: ready, finished at once, no cursor, nothing published."""
    market_host.configure(AFTER_THE_DATA)
    tap = TopicTap(set_settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
    tap.start()
    try:
        market_host.start()
        source = sources.read()
        assert source["state"] == "finished" and "cursor_time" not in source, f"source: {source}"
        assert (source["mode"], source["source"]) == ("replay", "histdata"), source
        time.sleep(QUIET_S)
        published = ValidatedView(tap, ContractKind.CANDLE_MESSAGE, validator).refresh()
        assert not published, f"{len(published)} candles were published"
    finally:
        tap.stop()


@pytest.mark.kind("behaviour")
def test_AC_I3_14_one_instrument_per_stack(
    market_host: MarketDataHost, market_api: GatewayApi, sources: SourceReader, gbpusd: CsvFixture
) -> None:
    """MARKET_INSTRUMENT=GBPUSD: market-data serves GBPUSD only (fixture and oracle); EURUSD answers 404."""
    market_host.configure_and_start(GBPUSD_REPLAY)
    source = sources.read()
    assert (source["mode"], source["instrument"]) == ("replay", "GBPUSD"), source
    other = CandleReader(market_api, "EURUSD").reply("M1", limit="5")
    assert (other.status_code, other.body.get("code")) == (404, "NOT_FOUND"), (
        f"EURUSD candles: {other.status_code} {other.body}"
    )
    Poller(POLL_S).until(
        lambda: True if sources.read()["state"] == "finished" else None,
        FINISH_TIMEOUT_S,
        "the replay to finish",
    )
    reader = CandleReader(market_api, "GBPUSD")
    difference = CandleComparison.difference(reader.history("M1"), gbpusd.rows)
    assert difference is None, f"GBPUSD M1 candles differ from the fixture: {difference}"
    expected = StreamOracle(gbpusd.rows)
    for timeframe in AGGREGATED:
        difference = CandleComparison.difference(reader.history(timeframe), expected.closed(timeframe))
        assert difference is None, f"GBPUSD {timeframe}: {difference}"


@pytest.mark.kind("behaviour")
def test_NC_I3_03_invalid_values_stop_the_service(market_host: MarketDataHost) -> None:
    """Invalid MARKET_DATA_MODE, REPLAY_ON_RESTART or REPLAY_CANDLES_PER_SECOND: exit at start naming it."""
    for variable, value in NC03_VALUES:
        outcome = market_host.run_once(f"nc03-{variable.lower().replace('_', '-')}", {variable: value})
        assert outcome.exit_code != 0, f"{variable}: the service started with an invalid value"
        assert variable in outcome.output, (
            f"{variable}: the message does not name it:\n{outcome.output[-600:]}"
        )


@pytest.mark.kind("behaviour")
def test_NC_I3_01_replay_without_imported_data(
    set_settings: SetSettings, market_host: MarketDataHost
) -> None:
    """Replay of an instrument with nothing imported: the hint naming make import-histdata, exit code 2,
    nothing published."""
    market_host.stop()
    watermark = TopicWatermark(set_settings.kafka_bootstrap, CANDLES_TOPIC)
    before = watermark.end()
    outcome = market_host.run_once("nc01-market-data", NOT_IMPORTED)
    assert outcome.exit_code == UNREADY_EXIT, (
        f"market-data exited {outcome.exit_code}:\n{outcome.output[-800:]}"
    )
    assert IMPORT_HINT in outcome.output, f"market-data log has no hint:\n{outcome.output[-800:]}"
    assert watermark.end() == before, "candles were published"


@pytest.mark.kind("behaviour")
def test_NC_I4_02_m3_not_served_without_m3(
    set_settings: SetSettings,
    validator: ContractValidator,
    market_host: MarketDataHost,
    market_api: GatewayApi,
) -> None:
    """MARKET_TIMEFRAMES without M3: GET candles M3 is 404 NOT_FOUND; nothing is published on EURUSD:M3."""
    market_host.configure_and_start(WITHOUT_M3)
    reply = CandleReader(market_api, "EURUSD").reply("M3", limit="5")
    assert (reply.status_code, reply.body.get("code")) == (404, "NOT_FOUND"), (
        f"M3 candles: {reply.status_code} {reply.body}"
    )
    tap = TopicTap(set_settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
    tap.start()
    try:
        time.sleep(WITHOUT_M3_WINDOW_T * set_settings.candle_interval_s)
        published = ValidatedView(tap, ContractKind.CANDLE_MESSAGE, validator).refresh()
    finally:
        tap.stop()
    keys = {str(message.record.key) for message in published}
    assert "EURUSD:M1" in keys, f"nothing was published in the window to judge by: {sorted(keys)}"
    assert "EURUSD:M3" not in keys, "M3 candles were published although MARKET_TIMEFRAMES has no M3"


@pytest.mark.kind("behaviour")
def test_NC_I4_01_invalid_timeframes_stop_the_service(market_host: MarketDataHost) -> None:
    """MARKET_TIMEFRAMES=M1,M2 or M5 (without M1): exit at start, the message names the variable and the
    allowed values M1, M3, M5, M15, H1."""
    market_host.stop()
    for name, value in NC401_VALUES:
        outcome = market_host.run_once(name, {TIMEFRAMES_VARIABLE: value})
        assert outcome.exit_code != 0, f"{TIMEFRAMES_VARIABLE}={value}: the service started"
        lines = [line for line in outcome.output.splitlines() if TIMEFRAMES_VARIABLE in line]
        assert lines, f"{TIMEFRAMES_VARIABLE}={value}: no message names it:\n{outcome.output[-800:]}"
        naming_all = [
            line for line in lines if all(re.search(rf"\b{tf}\b", line) for tf in ALLOWED_TIMEFRAMES)
        ]
        assert naming_all, (
            f"{TIMEFRAMES_VARIABLE}={value}: no message names the allowed values "
            f"{list(ALLOWED_TIMEFRAMES)}:\n" + "\n".join(lines)[-800:]
        )
