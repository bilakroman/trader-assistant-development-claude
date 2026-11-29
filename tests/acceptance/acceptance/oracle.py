"""The independent oracle: expected candles, expected stream and expected strategy events.

Written from rule 6 of contracts/streams.md (M3 from contract set 1.3.0, iteration 4) and the demo strategy
table of docs/design-i3.md. It shares no code with the services.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

CSV_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
M1 = "M1"
M3 = "M3"
# The aggregated timeframes of iteration 3, in their order of publication; the checks of iterations 1 .. 3
# compare these (their pass conditions name them) and the sets that play market-data publish them.
AGGREGATED = ("M5", "M15", "H1")
# Iteration 4: market-data publishes M3 first after an M1 version (streams.md rule 6, contract set 1.3.0).
AGGREGATED_WITH_M3 = (M3, *AGGREGATED)
MINUTES = {"M1": 1, "M3": 3, "M5": 5, "M15": 15, "H1": 60}
MAIN_TIMEFRAME = "M5"
EXTRA_TIMEFRAME = "H1"
EVERY_FIFTH = "every-fifth-candle"
DEMO_BUY = "demo-buy"
DEMO_SELL = "demo-sell"
DEMO_MESSAGE = "demo-message"
DEMO_H1_DIRECTION = "demo-h1-direction"
STRATEGY_IDS = (DEMO_H1_DIRECTION, DEMO_MESSAGE, DEMO_BUY, DEMO_SELL, EVERY_FIFTH)
FIFTH = 5
TWELFTH = 12
BUY_STOP = Decimal("0.998")
BUY_TAKE = Decimal("1.004")
SELL_STOP = Decimal("1.002")
SELL_TAKE = Decimal("0.996")
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def parse_utc(text: str) -> datetime:
    """An RFC 3339 timestamp with Z, as an aware UTC time."""
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def format_utc(moment: datetime) -> str:
    """The timestamp form of the contracts."""
    return moment.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


class Alignment:
    """Where the intervals of a timeframe start: minutes since the epoch divisible by its length (UTC)."""

    @staticmethod
    def start(moment: datetime, timeframe: str) -> datetime:
        """open_time of the candle of timeframe whose interval contains moment."""
        minutes = MINUTES[timeframe]
        epoch_minutes = int(moment.timestamp()) // 60
        whole_minute = moment.replace(second=0, microsecond=0)
        return whole_minute - timedelta(minutes=epoch_minutes % minutes)


@dataclass(frozen=True)
class OracleCandle:
    """One candle (any timeframe) with decimal prices."""

    timeframe: str
    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal

    @property
    def window(self) -> timedelta:
        """The length of the candle's interval."""
        return timedelta(minutes=MINUTES[self.timeframe])

    @property
    def last_minute(self) -> datetime:
        """open_time of the last M1 slot of the interval."""
        return self.open_time + self.window - timedelta(minutes=1)

    def extended_with(self, other: OracleCandle) -> OracleCandle:
        """The aggregate after another M1 candle of the same interval joined it."""
        return OracleCandle(
            self.timeframe,
            self.open_time,
            self.open,
            max(self.high, other.high),
            min(self.low, other.low),
            other.close,
        )

    def as_tuple(self) -> tuple[str, str, str, str, str]:
        """open_time and the four prices as normalised strings, for comparisons."""
        return (
            format_utc(self.open_time),
            str(self.open.normalize()),
            str(self.high.normalize()),
            str(self.low.normalize()),
            str(self.close.normalize()),
        )

    @classmethod
    def from_json(cls, raw: dict[str, object]) -> OracleCandle:
        """A candle of a REST or stream payload."""
        return cls(
            str(raw["timeframe"]),
            parse_utc(str(raw["open_time"])),
            Decimal(str(raw["open"])),
            Decimal(str(raw["high"])),
            Decimal(str(raw["low"])),
            Decimal(str(raw["close"])),
        )


@dataclass(frozen=True)
class OracleMessage:
    """One expected candle message of market.candles.v1: the candle version and whether it is closed."""

    candle: OracleCandle
    closed: bool


class CsvFixture:
    """The M1 rows of one fixture file, in file order."""

    def __init__(self, path: Path) -> None:
        """Read the file; every row becomes an M1 candle."""
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            self._rows = [
                OracleCandle(
                    M1,
                    datetime.strptime(row["time_utc"], CSV_TIME_FORMAT).replace(tzinfo=UTC),
                    Decimal(row["open"]),
                    Decimal(row["high"]),
                    Decimal(row["low"]),
                    Decimal(row["close"]),
                )
                for row in reader
            ]

    @property
    def rows(self) -> list[OracleCandle]:
        """The M1 candles."""
        return list(self._rows)

    @property
    def first_time(self) -> datetime:
        """open_time of the first row."""
        return self._rows[0].open_time

    @property
    def last_time(self) -> datetime:
        """open_time of the last row."""
        return self._rows[-1].open_time

    def up_to(self, cursor: datetime) -> list[OracleCandle]:
        """The rows with open_time <= cursor."""
        return [row for row in self._rows if row.open_time <= cursor]


class StreamOracle:
    """The expected messages of market.candles.v1 for a sequence of M1 candles (rule 6, with gaps).

    `aggregated` are the aggregated timeframes in their order of publication after each M1 version: those of
    iteration 3 by default, AGGREGATED_WITH_M3 for the stream of iteration 4.
    """

    def __init__(self, rows: Sequence[OracleCandle], aggregated: Sequence[str] = AGGREGATED) -> None:
        """Compute the whole stream once; it is small."""
        unknown = [timeframe for timeframe in aggregated if timeframe == M1 or timeframe not in MINUTES]
        if unknown:
            raise ValueError(f"not an aggregated timeframe: {unknown}")
        self._messages: list[OracleMessage] = []
        self._m1_positions: list[int] = []
        open_aggregates: dict[str, OracleCandle] = {}
        for row in rows:
            self._m1_positions.append(len(self._messages))
            self._messages.append(OracleMessage(row, True))
            for timeframe in aggregated:
                self._feed(open_aggregates, timeframe, row)
        for timeframe in aggregated:
            if timeframe in open_aggregates:
                self._messages.append(OracleMessage(open_aggregates.pop(timeframe), True))

    @property
    def messages(self) -> list[OracleMessage]:
        """Every expected message in publication order (the M1 messages and the aggregate versions)."""
        return list(self._messages)

    def closed(self, timeframe: str) -> list[OracleCandle]:
        """The final closed candles of a timeframe, in time order (gaps stay gaps)."""
        return [m.candle for m in self._messages if m.closed and m.candle.timeframe == timeframe]

    def aggregate_of(
        self, timeframe: str, start: datetime, rows: Sequence[OracleCandle]
    ) -> OracleCandle | None:
        """The aggregate of the rows inside one interval, or None when the interval has no row."""
        end = start + timedelta(minutes=MINUTES[timeframe])
        inside = [row for row in rows if start <= row.open_time < end]
        if not inside:
            return None
        result = OracleCandle(
            timeframe, start, inside[0].open, inside[0].high, inside[0].low, inside[0].close
        )
        for row in inside[1:]:
            result = result.extended_with(row)
        return result

    def _feed(self, open_aggregates: dict[str, OracleCandle], timeframe: str, row: OracleCandle) -> None:
        minutes = MINUTES[timeframe]
        start = Alignment.start(row.open_time, timeframe)
        current = open_aggregates.get(timeframe)
        if current is not None and current.open_time != start:
            self._messages.append(OracleMessage(current, True))
            del open_aggregates[timeframe]
            current = None
        updated = (
            OracleCandle(timeframe, start, row.open, row.high, row.low, row.close)
            if current is None
            else current.extended_with(row)
        )
        if row.open_time == start + timedelta(minutes=minutes - 1):
            self._messages.append(OracleMessage(updated, True))
            open_aggregates.pop(timeframe, None)
            return
        open_aggregates[timeframe] = updated
        self._messages.append(OracleMessage(updated, False))


@dataclass(frozen=True)
class ExpectedEvent:
    """One expected strategy event."""

    sequence: int
    type: str
    text: str
    event_time: datetime
    price: Decimal | None
    stop_loss: Decimal | None
    take_profit: Decimal | None

    @property
    def side(self) -> str:
        """Where the page draws the event: BUY below the candle, everything else above."""
        return "below" if self.type == "BUY" else "above"

    def as_tuple(self) -> tuple[object, ...]:
        """The compared fields in a hashable form."""
        return (
            self.sequence,
            self.type,
            self.text,
            format_utc(self.event_time),
            None if self.price is None else str(self.price.normalize()),
            None if self.stop_loss is None else str(self.stop_loss.normalize()),
            None if self.take_profit is None else str(self.take_profit.normalize()),
        )


class StrategyOracle:
    """The expected events of one demo strategy for a run that started at a given candle of the stream."""

    def __init__(self, strategy_id: str, decimal_places: int) -> None:
        """Compute prices rounded half-up to decimal_places (the places of the candle's close)."""
        if strategy_id not in STRATEGY_IDS:
            raise ValueError(f"unknown strategy {strategy_id}")
        self._strategy_id = strategy_id
        self._quantum = Decimal(1).scaleb(-decimal_places)

    def events(self, messages: Sequence[OracleMessage], first_live_index: int) -> list[ExpectedEvent]:
        """Events of a run whose first live M5 candle is the closed M5 message at first_live_index.

        Closed M5 and H1 messages before that index only fill the windows (warm-up).
        """
        events: list[ExpectedEvent] = []
        latest_h1: OracleCandle | None = None
        remembered: OracleCandle | None = None
        first_call = True
        count = 0
        for index, message in enumerate(messages):
            if not message.closed:
                continue
            candle = message.candle
            if candle.timeframe == EXTRA_TIMEFRAME:
                latest_h1 = candle
                continue
            if candle.timeframe != MAIN_TIMEFRAME or index < first_live_index:
                continue
            count += 1
            changed = latest_h1 != remembered
            if first_call:
                remembered, first_call, changed = latest_h1, False, False
            elif changed:
                remembered = latest_h1
            events.extend(self._decide(candle, count, changed, latest_h1, len(events) + 1))
        return events

    def _decide(
        self, candle: OracleCandle, count: int, h1_changed: bool, h1: OracleCandle | None, sequence: int
    ) -> list[ExpectedEvent]:
        sid = self._strategy_id
        if sid == EVERY_FIFTH and count % FIFTH == 0:
            return [self._event(sequence, "MARKER", str(count), candle, None, None, None)]
        if sid in (DEMO_BUY, DEMO_SELL) and count % TWELFTH == 0:
            buying = sid == DEMO_BUY
            stop, take = (BUY_STOP, BUY_TAKE) if buying else (SELL_STOP, SELL_TAKE)
            kind = "BUY" if buying else "SELL"
            return [
                self._event(
                    sequence,
                    kind,
                    f"{kind} {count // TWELFTH}",
                    candle,
                    candle.close,
                    self._round(candle.close * stop),
                    self._round(candle.close * take),
                )
            ]
        if sid == DEMO_MESSAGE and h1_changed and h1 is not None:
            text = (
                f"H1 closed: O {self._price_text(h1.open)} H {self._price_text(h1.high)} "
                f"L {self._price_text(h1.low)} C {self._price_text(h1.close)}"
            )
            return [self._event(sequence, "MESSAGE", text, candle, None, None, None)]
        if sid == DEMO_H1_DIRECTION and h1_changed and h1 is not None and h1.close != h1.open:
            up = h1.close > h1.open
            return [
                self._event(
                    sequence,
                    "BUY" if up else "SELL",
                    "BUY: H1 up" if up else "SELL: H1 down",
                    candle,
                    candle.close,
                    None,
                    None,
                )
            ]
        return []

    def _price_text(self, value: Decimal) -> str:
        return format(self._round(value), "f")

    def _round(self, value: Decimal) -> Decimal:
        return value.quantize(self._quantum, rounding=ROUND_HALF_UP)

    @staticmethod
    def _event(
        sequence: int,
        kind: str,
        text: str,
        candle: OracleCandle,
        price: Decimal | None,
        stop_loss: Decimal | None,
        take_profit: Decimal | None,
    ) -> ExpectedEvent:
        return ExpectedEvent(sequence, kind, text, candle.open_time, price, stop_loss, take_profit)


def closed_m5_indexes(messages: Sequence[OracleMessage]) -> Iterator[int]:
    """Positions of the closed M5 messages: the possible first live candles of a run."""
    for index, message in enumerate(messages):
        if message.closed and message.candle.timeframe == MAIN_TIMEFRAME:
            yield index
