"""Unit tests of the reversal threshold (MS-20 .. MS-22)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from domain.candle import Candle
from domain.market_structure.errors import InvalidThresholdError
from domain.market_structure.threshold import AtrSettings, AtrThreshold, FixedThreshold

BASE = datetime(2026, 1, 5, 5, 0, tzinfo=UTC)
D = Decimal


def m5(index: int, high: str, low: str, close: str) -> Candle:
    return Candle(
        "EURUSD", "M5", BASE + timedelta(minutes=5 * index), D(low), D(high), D(low), D(close), True, 1
    )


def test_fixed_threshold_is_always_ready() -> None:
    threshold = FixedThreshold(D(50))
    threshold.observe(m5(0, "1", "1", "1"))

    assert threshold.value() == D(50)


def test_fixed_threshold_must_be_positive() -> None:
    with pytest.raises(InvalidThresholdError):
        FixedThreshold(D(0))


def test_atr_settings_defaults_are_14_and_1_5() -> None:
    settings = AtrSettings()

    assert (settings.period, settings.multiplier) == (14, D("1.5"))


@pytest.mark.parametrize(("period", "multiplier"), [(0, "1.5"), (14, "0"), (14, "-1")])
def test_atr_settings_reject_invalid_values(period: int, multiplier: str) -> None:
    with pytest.raises(InvalidThresholdError):
        AtrSettings(period, D(multiplier))


def test_atr_is_not_ready_before_period_closed_candles() -> None:
    threshold = AtrThreshold(AtrSettings(3, D(2)))
    for index in range(3):
        threshold.observe(m5(index, "110", "100", "105"))

    assert threshold.value() is None


def test_atr_of_the_closed_candles_times_the_multiplier_at_the_open_of_a_new_candle() -> None:
    threshold = AtrThreshold(AtrSettings(3, D(2)))
    threshold.observe(m5(0, "110", "100", "105"))
    threshold.observe(m5(1, "120", "112", "118"))
    threshold.observe(m5(2, "119", "116", "117"))

    threshold.observe(m5(3, "117", "117", "117"))

    # true ranges: 10 (no previous close), max(8, 15, 7) = 15, max(3, 1, 2) = 3; mean 28/3; x 2
    assert threshold.value() == D(28) / 3 * 2


def test_atr_uses_the_last_version_of_a_candle_and_only_closed_candles() -> None:
    threshold = AtrThreshold(AtrSettings(1, D(1)))
    threshold.observe(m5(0, "110", "100", "105"))
    threshold.observe(m5(0, "130", "100", "125"))
    threshold.observe(m5(1, "126", "126", "126"))

    assert threshold.value() == D(30)

    threshold.observe(m5(1, "200", "100", "150"))

    assert threshold.value() == D(30)


def test_atr_takes_the_previous_close_into_the_true_range_and_slides() -> None:
    threshold = AtrThreshold(AtrSettings(1, D(1)))
    threshold.observe(m5(0, "110", "100", "105"))
    threshold.observe(m5(1, "120", "118", "119"))
    threshold.observe(m5(2, "119", "119", "119"))

    assert threshold.value() == D(15)


def test_atr_ignores_an_older_version() -> None:
    threshold = AtrThreshold(AtrSettings(1, D(1)))
    threshold.observe(m5(0, "110", "100", "105"))
    threshold.observe(m5(1, "112", "108", "110"))
    threshold.observe(m5(0, "500", "100", "105"))
    threshold.observe(m5(2, "110", "110", "110"))

    assert threshold.value() == D(7)
