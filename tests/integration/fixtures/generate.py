"""Writes the small M1 fixture files of the integration tests (deterministic; run: python3 generate.py).

EURUSD_M1_utc.csv: Friday 20:00-21:59 UTC, the weekend gap, Sunday 22:00 to Monday 03:59, with single missing minutes,
a whole missing M5 interval, a missing hour and a row with high == low. GBPUSD_M1_utc.csv: 120 plain rows.
"""

import random
from datetime import datetime, timedelta
from pathlib import Path

HEADER = "time_utc,open,high,low,close"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
PRICE_FORMAT = "{:.5f}"
FRIDAY_START = datetime(2025, 3, 7, 20, 0)
SUNDAY_OPEN = datetime(2025, 3, 9, 22, 0)
FRIDAY_MINUTES = 120
SUNDAY_MINUTES = 6 * 60
FLAT_ROW_INDEX = 61
SEED = 20250307


def missing_minutes() -> set[datetime]:
    missing = {
        SUNDAY_OPEN + timedelta(minutes=5),  # first minute of an M5 interval
        SUNDAY_OPEN + timedelta(minutes=14),  # last minute of an M5 interval
        SUNDAY_OPEN + timedelta(minutes=27),  # inside an M5 interval
    }
    missing |= {SUNDAY_OPEN + timedelta(minutes=40 + offset) for offset in range(5)}  # a whole M5 interval
    missing |= {SUNDAY_OPEN + timedelta(minutes=180 + offset) for offset in range(60)}  # a whole hour
    return missing


def rows(start: datetime, minutes: int, skipped: set[datetime], rng: random.Random, price: float) -> list[tuple[datetime, str]]:
    result = []
    for index in range(minutes):
        moment = start + timedelta(minutes=index)
        open_price = price
        close_price = round(open_price + rng.uniform(-0.0004, 0.0004), 5)
        high = round(max(open_price, close_price) + rng.uniform(0, 0.0002), 5)
        low = round(min(open_price, close_price) - rng.uniform(0, 0.0002), 5)
        price = close_price
        values = [open_price, high, low, close_price]
        if index == FLAT_ROW_INDEX:
            values = [open_price] * 4
            price = open_price
        if moment in skipped:
            continue
        result.append((moment, ",".join(PRICE_FORMAT.format(value) for value in values)))
    return result


def write(path: Path, entries: list[tuple[datetime, str]]) -> None:
    lines = [HEADER] + [f"{moment.strftime(TIME_FORMAT)},{values}" for moment, values in entries]
    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    directory = Path(__file__).parent
    rng = random.Random(SEED)
    friday = rows(FRIDAY_START, FRIDAY_MINUTES, set(), rng, 1.08000)
    sunday = rows(SUNDAY_OPEN, SUNDAY_MINUTES, missing_minutes(), rng, 1.08000)
    write(directory / "EURUSD_M1_utc.csv", friday + sunday)
    write(directory / "GBPUSD_M1_utc.csv", rows(FRIDAY_START, 120, set(), random.Random(SEED + 1), 1.29000))


if __name__ == "__main__":
    main()
