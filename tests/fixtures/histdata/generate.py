"""Writes the CSV fixtures of the iteration 3 acceptance suite (deterministic; run: python3 generate.py).

EURUSD_M1_utc.csv holds the M1 rows of Friday 2025-03-07 20:00-21:59 UTC, the weekend gap and 40 hours from Sunday 22:00.
Inside the Sunday stretch: three single missing minutes (the first and the last minute of an M5 interval and one in
between), a whole missing M5 interval, a missing hour, an hour whose last M5 interval is missing, and a row with
high == low. GBPUSD_M1_utc.csv holds 300 plain rows. invalid/<INSTRUMENT>_M1_utc.csv holds one broken file per case
(one instrument per case, so that one import run meets all of them); invalid/expected-lines.json names the case and the
line that each of them must be reported at.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

HEADER = "time_utc,open,high,low,close"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
UNIT = 100_000
EURUSD_START_PRICE = 108_000
GBPUSD_START_PRICE = 129_000
FRIDAY_START = datetime(2025, 3, 7, 20, 0)
FRIDAY_MINUTES = 120
SUNDAY_OPEN = datetime(2025, 3, 9, 22, 0)
SUNDAY_MINUTES = 40 * 60
GBPUSD_ROWS = 300
FLAT_ROW_OFFSET = 100
SEED = 20250307
MISSING_SINGLE_MINUTES = (5, 14, 27)
MISSING_M5_START = 40
MISSING_HOUR_START = 180
MISSING_LAST_M5_HOUR_START = 300
MINUTES_PER_M5 = 5
MINUTES_PER_HOUR = 60
INVALID_ROWS = 8
BAD_LINE = 5


def price_text(units: int) -> str:
    """A price in units of 1e-5 as a decimal with 5 places."""
    return f"{units // UNIT}.{units % UNIT:05d}"


def missing_offsets() -> set[int]:
    """Minutes (from the Sunday open) that the file does not contain."""
    missing = set(MISSING_SINGLE_MINUTES)
    missing |= set(range(MISSING_M5_START, MISSING_M5_START + MINUTES_PER_M5))
    missing |= set(range(MISSING_HOUR_START, MISSING_HOUR_START + MINUTES_PER_HOUR))
    last_m5 = MISSING_LAST_M5_HOUR_START + MINUTES_PER_HOUR - MINUTES_PER_M5
    missing |= set(range(last_m5, MISSING_LAST_M5_HOUR_START + MINUTES_PER_HOUR))
    return missing


def stretch(
    start: datetime, minutes: int, skipped: set[int], rng: random.Random, price: int, flat_at: int | None
) -> tuple[list[tuple[datetime, list[int]]], int]:
    """Rows of one stretch of minutes; returns them with the last close, so that stretches chain."""
    rows: list[tuple[datetime, list[int]]] = []
    for offset in range(minutes):
        open_price = price
        close_price = open_price + rng.randint(-40, 40)
        high = max(open_price, close_price) + rng.randint(0, 20)
        low = min(open_price, close_price) - rng.randint(0, 20)
        values = [open_price, high, low, close_price]
        if offset == flat_at:
            values = [open_price] * 4
        price = values[3]
        if offset not in skipped:
            rows.append((start + timedelta(minutes=offset), values))
    return rows, price


def line(moment: datetime, values: list[int]) -> str:
    """One CSV data line."""
    return f"{moment.strftime(TIME_FORMAT)}," + ",".join(price_text(value) for value in values)


def write_rows(path: Path, rows: list[tuple[datetime, list[int]]]) -> None:
    """Write a valid file."""
    path.write_text("\n".join([HEADER, *(line(moment, values) for moment, values in rows)]) + "\n")


def eurusd_rows() -> list[tuple[datetime, list[int]]]:
    """All rows of the EURUSD fixture."""
    friday, price = stretch(
        FRIDAY_START, FRIDAY_MINUTES, set(), random.Random(SEED), EURUSD_START_PRICE, None
    )
    sunday, _ = stretch(
        SUNDAY_OPEN, SUNDAY_MINUTES, missing_offsets(), random.Random(SEED + 2), price, FLAT_ROW_OFFSET
    )
    return friday + sunday


INVALID_INSTRUMENTS = {
    "bad-header": "AUDUSD",
    "bad-time": "NZDUSD",
    "high-below-low": "USDCAD",
    "duplicate-time": "USDCHF",
    "descending-time": "USDJPY",
    "negative-price": "EURGBP",
}


def broken_files() -> dict[str, tuple[list[str], int]]:
    """Every invalid case: its lines and the number of the line that is wrong (1 is the header)."""
    rows = [line(moment, values) for moment, values in eurusd_rows()[:INVALID_ROWS]]
    index = BAD_LINE - 2
    cases: dict[str, tuple[list[str], int]] = {"bad-header": (["time,open,high,low,close", *rows], 1)}
    broken = rows.copy()
    broken[index] = "2025-13-45 99:99:00,1.08000,1.08010,1.07990,1.08005"
    cases["bad-time"] = ([HEADER, *broken], BAD_LINE)
    broken = rows.copy()
    broken[index] = f"{rows[index].split(',')[0]},1.08000,1.07990,1.08010,1.08005"
    cases["high-below-low"] = ([HEADER, *broken], BAD_LINE)
    broken = rows.copy()
    broken[index] = rows[index - 1]
    cases["duplicate-time"] = ([HEADER, *broken], BAD_LINE)
    broken = rows.copy()
    broken[index], broken[index - 1] = rows[index - 1], rows[index]
    cases["descending-time"] = ([HEADER, *broken], BAD_LINE)
    broken = rows.copy()
    broken[index] = f"{rows[index].split(',')[0]},-1.08000,1.08010,-1.08020,1.08005"
    cases["negative-price"] = ([HEADER, *broken], BAD_LINE)
    return cases


def main() -> None:
    """Write every fixture file."""
    directory = Path(__file__).parent
    write_rows(directory / "EURUSD_M1_utc.csv", eurusd_rows())
    gbp, _ = stretch(FRIDAY_START, GBPUSD_ROWS, set(), random.Random(SEED + 1), GBPUSD_START_PRICE, None)
    write_rows(directory / "GBPUSD_M1_utc.csv", gbp)
    expected: dict[str, dict[str, object]] = {}
    target = directory / "invalid"
    target.mkdir(parents=True, exist_ok=True)
    for case, (lines, wrong) in broken_files().items():
        instrument = INVALID_INSTRUMENTS[case]
        (target / f"{instrument}_M1_utc.csv").write_text("\n".join(lines) + "\n")
        expected[instrument] = {"case": case, "line": wrong}
    (directory / "invalid" / "expected-lines.json").write_text(json.dumps(expected, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
