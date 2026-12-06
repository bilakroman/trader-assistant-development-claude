"""Restart checks of the market-data set: AC-I3-09 (market-data part) and AC-I3-10.

Moved from checks/test_i3_runs.py::test_AC_I3_09 and test_AC_I3_10 with the same conditions on the stream and
the stored candles. AC-I3-09 here: the first candle after a restart with `from-start` is the first fixture
row and every key's sequence continues; the run that fails with `data_rewound` belongs to strategy-execution,
the page's full load to web, the path through the whole stack to the system set. The replay rate is 50
candles per second (the iteration 3 suite used 20 because of the page): the restart lands in the middle of
the data with a margin and the checks take less than a minute each.
"""

from __future__ import annotations

import time
from collections.abc import Iterator

import pytest

from acceptance.candlereader import CandleComparison, CandleReader, SourceReader
from acceptance.contracts import ContractKind, ContractValidator
from acceptance.kafka import ParsedMessage, TopicTap, ValidatedView
from acceptance.marketrules import RestartRules
from acceptance.marketset import MarketDataHost
from acceptance.oracle import CsvFixture, StreamOracle, format_utc
from acceptance.polling import Poller
from acceptance.setconfig import SetSettings

CANDLES_TOPIC = "market.candles.v1"
RATE = "50"
FROM_START = {"MARKET_DATA_MODE": "replay", "REPLAY_CANDLES_PER_SECOND": RATE}
CONTINUE = {**FROM_START, "REPLAY_ON_RESTART": "continue"}
TIMEFRAMES = ("M1", "M5", "M15", "H1")
HALF_WAY = 0.5
PROGRESS_TIMEOUT_S = 300.0
STREAM_TIMEOUT_S = 60.0
FINISH_TIMEOUT_S = 300.0
FIRST_ROW_TIMEOUT_S = 120.0
SETTLE_S = 2.0
POLL_S = 0.2


class CandleStream:
    """market.candles.v1 from now on, every message validated."""

    def __init__(self, set_settings: SetSettings, validator: ContractValidator) -> None:
        """Observe the topic of the set's Kafka."""
        self._tap = TopicTap(set_settings.kafka_bootstrap, CANDLES_TOPIC, from_beginning=False)
        self._view = ValidatedView(self._tap, ContractKind.CANDLE_MESSAGE, validator)

    def start(self) -> None:
        """Start observing."""
        self._tap.start()

    def stop(self) -> None:
        """Stop observing."""
        self._tap.stop()

    def messages(self) -> list[ParsedMessage]:
        """Everything observed so far."""
        return self._view.refresh()


class ReplayProgress:
    """Waits for the cursor of market-data."""

    def __init__(self, sources: SourceReader, eurusd: CsvFixture) -> None:
        """Read the source state of market-data; the fixture gives the span of the data."""
        self._sources = sources
        self._eurusd = eurusd

    def wait_for(self, fraction: float) -> None:
        """Wait until the cursor has passed `fraction` of the data."""
        span = (self._eurusd.last_time - self._eurusd.first_time) * fraction

        def probe() -> bool | None:
            cursor = self._sources.cursor()
            return True if cursor is not None and cursor - self._eurusd.first_time >= span else None

        Poller(POLL_S).until(probe, PROGRESS_TIMEOUT_S, f"the replay to reach {fraction:.0%}")

    def wait_finished(self) -> None:
        """Wait until the replay is `finished`."""
        Poller(POLL_S).until(
            lambda: True if self._sources.read()["state"] == "finished" else None,
            FINISH_TIMEOUT_S,
            "the replay to finish",
        )


@pytest.fixture
def stream(set_settings: SetSettings, validator: ContractValidator) -> Iterator[CandleStream]:
    """The candle stream observed during one check."""
    observed = CandleStream(set_settings, validator)
    observed.start()
    yield observed
    observed.stop()


@pytest.mark.kind("behaviour")
def test_AC_I3_09_restart_from_start_rewinds_the_stream(
    market_host: MarketDataHost, stream: CandleStream, sources: SourceReader, eurusd: CsvFixture
) -> None:
    """Restart half way, from-start: the first candle after it is the first row; sequences continue."""
    market_host.configure_and_start(FROM_START)
    ReplayProgress(sources, eurusd).wait_for(HALF_WAY)
    boundary = len(stream.messages())
    market_host.restart()

    def rewound() -> int | None:
        return RestartRules.first_rewound(stream.messages()[boundary:])

    offset = Poller(POLL_S).until(rewound, STREAM_TIMEOUT_S, "the first candle after the restart")
    RestartRules.rewound_to_first_row_and_sequences_continue(stream.messages(), boundary + offset, eurusd)


@pytest.mark.kind("behaviour")
def test_AC_I3_10_restart_continue(
    market_host: MarketDataHost,
    stream: CandleStream,
    sources: SourceReader,
    reader: CandleReader,
    oracle: StreamOracle,
    eurusd: CsvFixture,
) -> None:
    """REPLAY_ON_RESTART=continue: nothing is published twice and the final candles equal the oracle; after
    `make replay-reset` with market-data stopped the start begins at the first row."""
    market_host.configure(CONTINUE)
    mark = len(stream.messages())
    market_host.replay_reset()

    def first_row_published() -> int | None:
        messages = stream.messages()
        for index in range(mark, len(messages)):
            payload = messages[index].payload
            if payload["timeframe"] == "M1" and payload["open_time"] == format_utc(eurusd.first_time):
                return index
        return None

    first_index = Poller(POLL_S).until(
        first_row_published, FIRST_ROW_TIMEOUT_S, "the first row after the reset"
    )
    progress = ReplayProgress(sources, eurusd)
    progress.wait_for(HALF_WAY)
    cursor_at_restart = sources.cursor()
    assert cursor_at_restart is not None
    cursor_text = format_utc(cursor_at_restart)

    def cursor_candle_received() -> bool:
        return any(
            m.payload["timeframe"] == "M1" and m.payload["open_time"] == cursor_text
            for m in stream.messages()[first_index:]
        )

    # The REST cursor runs ahead of the consumer: the boundary is taken once the cursor's candle has arrived.
    Poller(POLL_S).until_true(cursor_candle_received, STREAM_TIMEOUT_S, "the cursor's candle on the topic")
    boundary = len(stream.messages()) - first_index
    market_host.restart()
    progress.wait_finished()
    time.sleep(SETTLE_S)
    RestartRules.no_candle_published_twice(stream.messages()[first_index:], boundary, cursor_at_restart)
    for timeframe in TIMEFRAMES:
        served = reader.history(timeframe)
        expected = eurusd.rows if timeframe == "M1" else oracle.closed(timeframe)
        difference = CandleComparison.difference(served, expected)
        assert difference is None, f"{timeframe} after a continued replay: {difference}"
