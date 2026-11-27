"""Unit tests of the strategy interface, the candle windows, the context and the five demo strategies."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from domain.candle import Candle
from domain.candle_windows import CandleWindows
from domain.demo_buy import DemoBuy
from domain.demo_h1_direction import DemoH1Direction
from domain.demo_message import DemoMessage
from domain.demo_sell import DemoSell
from domain.errors import (
    InvalidCandleError,
    InvalidEventError,
    InvalidStrategyConfigurationError,
    UndeclaredTimeframeError,
)
from domain.event_draft import EventContent, EventDetails, EventDraft, EventType
from domain.every_fifth_candle import EveryFifthCandle
from domain.price import Price
from domain.signal_counter import SignalCounter
from domain.strategy import Strategy
from domain.strategy_context import StrategyContext
from domain.timeframe import Timeframe
from tests.support import bar

FIRST_HOUR = datetime(2025, 1, 2, 9, 0, tzinfo=UTC)
M5_STEP = timedelta(minutes=5)
H1_STEP = timedelta(hours=1)
CANDLES_PER_SIGNAL = 12


class StrategyDriver:
    """Plays the part of the run: keeps the windows, adds candles, calls the strategy."""

    def __init__(self, strategy: Strategy) -> None:
        self.strategy = strategy
        self.windows = CandleWindows(strategy.history)
        self.context = StrategyContext(self.windows)
        self._sequence = 0

    def main(self, open_time: datetime, close: str = "1.08050") -> list[EventDraft]:
        self._sequence += 1
        candle = bar("M5", open_time, close=close, sequence=self._sequence)
        self.windows.add(candle)
        return self.strategy.on_candle(candle, self.context)

    def extra(self, candle: Candle) -> None:
        self.windows.add(candle)

    def warm_up(self, candle: Candle) -> None:
        self.windows.add(candle)


def hour(index: int, *, open_: str, close: str, high: str = "1.20000", low: str = "1.00000") -> Candle:
    return bar("H1", FIRST_HOUR + H1_STEP * index, open_=open_, high=high, low=low, close=close)


def run_m5(driver: StrategyDriver, count: int, close: str = "1.08050") -> list[list[EventDraft]]:
    return [driver.main(FIRST_HOUR + M5_STEP * i, close) for i in range(count)]


# --- Timeframe, price, counter ---


def test_timeframe_equals_its_contract_code() -> None:
    assert Timeframe.H1 == "H1"
    assert [timeframe.value for timeframe in Timeframe] == ["M1", "M3", "M5", "M15", "H1"]


@pytest.mark.parametrize(
    ("price", "factor", "expected"),
    [
        ("1.08050", "0.998", "1.07834"),
        ("1.08050", "1.004", "1.08482"),
        ("1.00250", "0.998", "1.00050"),
        ("150.25", "0.998", "149.95"),
        ("150.25", "1.004", "150.85"),
        ("2", "1.004", "2"),
    ],
)
def test_price_levels_are_exact_and_rounded_half_up_to_the_decimals_of_the_price(
    price: str, factor: str, expected: str
) -> None:
    level = Price(Decimal(price)).times(Decimal(factor))

    assert str(level) == expected


def test_signal_counter_signals_every_interval_with_the_number_of_the_signal() -> None:
    counter = SignalCounter(3)

    assert [counter.advance() for _ in range(7)] == [None, None, 1, None, None, 2, None]


def test_signal_counter_interval_must_be_positive() -> None:
    with pytest.raises(InvalidStrategyConfigurationError):
        SignalCounter(0)


# --- Events ---


def test_a_signal_event_without_a_price_is_invalid() -> None:
    with pytest.raises(InvalidEventError):
        EventDraft(
            EventType.BUY, FIRST_HOUR, EventContent("x"), EventDetails(instrument="EURUSD", timeframe="M5")
        )


def test_a_message_event_needs_no_price() -> None:
    draft = EventDraft(
        EventType.MESSAGE, FIRST_HOUR, EventContent("x"), EventDetails(instrument="EURUSD", timeframe="M5")
    )

    assert draft.details.price is None


# --- Windows and context ---


def test_window_keeps_the_newest_candles_up_to_its_depth_newest_last() -> None:
    windows = CandleWindows({Timeframe.M5: 3})
    for index in range(5):
        windows.add(bar("M5", FIRST_HOUR + M5_STEP * index, sequence=index + 1))

    kept = windows.closed(Timeframe.M5, 10)

    assert [candle.sequence for candle in kept] == [3, 4, 5]
    assert windows.latest_closed(Timeframe.M5) == kept[-1]


def test_window_returns_the_newest_count_candles() -> None:
    windows = CandleWindows({Timeframe.M5: 3})
    for index in range(3):
        windows.add(bar("M5", FIRST_HOUR + M5_STEP * index, sequence=index + 1))

    assert [candle.sequence for candle in windows.closed(Timeframe.M5, 2)] == [2, 3]
    assert windows.closed(Timeframe.M5, 0) == []


def test_empty_window_has_no_latest_candle() -> None:
    assert CandleWindows({Timeframe.H1: 2}).latest_closed(Timeframe.H1) is None


def test_window_refuses_a_candle_that_is_not_closed() -> None:
    windows = CandleWindows({Timeframe.M5: 1})

    with pytest.raises(InvalidCandleError):
        windows.add(bar("M5", FIRST_HOUR, closed=False))


def test_asking_for_an_undeclared_timeframe_is_a_domain_error() -> None:
    context = StrategyContext(CandleWindows({Timeframe.M5: 1}))

    with pytest.raises(UndeclaredTimeframeError):
        context.latest_closed(Timeframe.H1)
    with pytest.raises(UndeclaredTimeframeError):
        context.closed(Timeframe.M15, 1)


def test_adding_a_candle_of_an_undeclared_timeframe_is_a_domain_error() -> None:
    with pytest.raises(UndeclaredTimeframeError):
        CandleWindows({Timeframe.M5: 1}).add(bar("H1", FIRST_HOUR))


def test_context_main_window_includes_the_current_candle() -> None:
    driver = StrategyDriver(EveryFifthCandle())

    driver.main(FIRST_HOUR)

    assert driver.context.closed(Timeframe.M5, 1)[0].open_time == FIRST_HOUR


def test_context_shows_only_what_was_added_so_far() -> None:
    windows = CandleWindows({Timeframe.M5: 2, Timeframe.H1: 2})
    context = StrategyContext(windows)
    windows.add(hour(0, open_="1.0", close="1.1"))

    before = context.latest_closed(Timeframe.H1)
    windows.add(hour(1, open_="1.1", close="1.2"))

    assert before is not None and before.open_time == FIRST_HOUR
    latest = context.latest_closed(Timeframe.H1)
    assert latest is not None and latest.open_time == FIRST_HOUR + H1_STEP


@pytest.mark.parametrize(
    "history",
    [{Timeframe.M5: 1, Timeframe.H1: 2}, {Timeframe.H1: 1}, {Timeframe.M5: 0}],
)
def test_strategy_history_must_name_exactly_the_declared_timeframes_with_positive_depth(
    history: dict[Timeframe, int],
) -> None:
    class Plain(Strategy):
        def on_candle(self, candle: Candle, context: StrategyContext) -> list[EventDraft]:
            return []

    with pytest.raises(InvalidStrategyConfigurationError):
        Plain("plain", Timeframe.M5, (), history)


# --- every-fifth-candle ---


def test_every_fifth_candle_declares_m5_only() -> None:
    strategy = EveryFifthCandle()

    assert (strategy.id, strategy.timeframe, strategy.extra_timeframes) == (
        "every-fifth-candle",
        Timeframe.M5,
        (),
    )
    assert strategy.history == {Timeframe.M5: 1}


def test_every_fifth_candle_marks_the_fifth_with_its_number_and_the_close() -> None:
    results = run_m5(StrategyDriver(EveryFifthCandle()), 10, close="1.08123")

    assert [index + 1 for index, drafts in enumerate(results) if drafts] == [5, 10]
    marker = results[4][0]
    assert (marker.type, marker.content.text, marker.details.price) == (
        EventType.MARKER,
        "5",
        Decimal("1.08123"),
    )
    assert marker.event_time == FIRST_HOUR + M5_STEP * 4
    assert marker.details.timeframe == "M5"


# --- demo-buy and demo-sell ---


def test_demo_buy_signals_on_every_twelfth_candle_only() -> None:
    results = run_m5(StrategyDriver(DemoBuy()), 36)

    assert [index + 1 for index, drafts in enumerate(results) if drafts] == [12, 24, 36]
    assert [drafts[0].content.text for drafts in results if drafts] == ["BUY 1", "BUY 2", "BUY 3"]


def test_demo_buy_carries_price_stop_loss_and_take_profit_of_the_close() -> None:
    draft = run_m5(StrategyDriver(DemoBuy()), 12, close="1.08050")[11][0]

    assert draft.type is EventType.BUY
    assert draft.event_time == FIRST_HOUR + M5_STEP * 11
    assert draft.details.timeframe == "M5"
    assert (draft.details.price, draft.details.stop_loss, draft.details.take_profit) == (
        Decimal("1.08050"),
        Decimal("1.07834"),
        Decimal("1.08482"),
    )


def test_demo_sell_signals_on_every_twelfth_candle_with_mirrored_levels() -> None:
    results = run_m5(StrategyDriver(DemoSell()), 24, close="1.08050")

    assert [index + 1 for index, drafts in enumerate(results) if drafts] == [12, 24]
    draft = results[11][0]
    assert (draft.type, draft.content.text) == (EventType.SELL, "SELL 1")
    assert (draft.details.price, draft.details.stop_loss, draft.details.take_profit) == (
        Decimal("1.08050"),
        Decimal("1.08266"),
        Decimal("1.07618"),
    )


def test_demo_signal_levels_keep_the_decimals_of_the_close() -> None:
    draft = run_m5(StrategyDriver(DemoBuy()), 12, close="150.25")[11][0]

    assert (draft.details.stop_loss, draft.details.take_profit) == (Decimal("149.95"), Decimal("150.85"))


def test_the_count_starts_with_the_first_candle_after_the_run_started_not_with_the_warm_up() -> None:
    driver = StrategyDriver(DemoBuy())
    for index in range(30):
        driver.warm_up(bar("M5", FIRST_HOUR - M5_STEP * (30 - index), sequence=index + 1))

    results = run_m5(driver, 12)

    assert [index + 1 for index, drafts in enumerate(results) if drafts] == [12]


@pytest.mark.parametrize("strategy", [DemoBuy(), DemoSell()])
def test_demo_signal_strategies_declare_m5_only(strategy: Strategy) -> None:
    assert (strategy.timeframe, strategy.extra_timeframes, strategy.history) == (
        Timeframe.M5,
        (),
        {Timeframe.M5: 1},
    )


# --- demo-message ---


def demo_message_driver() -> StrategyDriver:
    driver = StrategyDriver(DemoMessage())
    driver.warm_up(hour(0, open_="1.03402", high="1.03511", low="1.03388", close="1.03495"))
    return driver


def test_demo_message_declares_h1_as_context() -> None:
    strategy = DemoMessage()

    assert (strategy.id, strategy.timeframe, strategy.extra_timeframes) == (
        "demo-message",
        Timeframe.M5,
        (Timeframe.H1,),
    )
    assert strategy.history == {Timeframe.M5: 1, Timeframe.H1: 2}


def test_demo_message_first_call_only_remembers_the_h1_candle_already_in_the_window() -> None:
    driver = demo_message_driver()

    assert driver.main(FIRST_HOUR + H1_STEP) == []
    assert driver.main(FIRST_HOUR + H1_STEP + M5_STEP) == []


def test_demo_message_reports_a_newly_closed_h1_candle_once_with_its_ohlc() -> None:
    driver = demo_message_driver()
    driver.main(FIRST_HOUR + H1_STEP)
    driver.extra(hour(1, open_="1.03495", high="1.03600", low="1.03450", close="1.03580"))

    [draft] = driver.main(FIRST_HOUR + H1_STEP * 2)

    assert draft.type is EventType.MESSAGE
    assert draft.content.text == "H1 closed: O 1.03495 H 1.03600 L 1.03450 C 1.03580"
    assert draft.event_time == FIRST_HOUR + H1_STEP * 2
    assert (draft.details.instrument, draft.details.timeframe, draft.details.price) == (
        "EURUSD",
        "M5",
        None,
    )
    assert driver.main(FIRST_HOUR + H1_STEP * 2 + M5_STEP) == []


def test_demo_message_reports_a_doji_hour_too() -> None:
    driver = demo_message_driver()
    driver.main(FIRST_HOUR + H1_STEP)
    driver.extra(hour(1, open_="1.03500", high="1.03600", low="1.03400", close="1.03500"))

    [draft] = driver.main(FIRST_HOUR + H1_STEP * 2)

    assert draft.content.text == "H1 closed: O 1.03500 H 1.03600 L 1.03400 C 1.03500"


def test_demo_message_reports_only_the_latest_when_a_gap_skipped_hours() -> None:
    driver = demo_message_driver()
    driver.main(FIRST_HOUR + H1_STEP)
    driver.extra(hour(5, open_="1.04000", high="1.04100", low="1.03900", close="1.04050"))

    [draft] = driver.main(FIRST_HOUR + H1_STEP * 6)

    assert draft.content.text == "H1 closed: O 1.04000 H 1.04100 L 1.03900 C 1.04050"


def test_demo_message_with_no_h1_history_reports_the_first_hour_that_arrives() -> None:
    driver = StrategyDriver(DemoMessage())
    assert driver.main(FIRST_HOUR) == []
    driver.extra(hour(0, open_="1.03402", high="1.03511", low="1.03388", close="1.03495"))

    [draft] = driver.main(FIRST_HOUR + M5_STEP)

    assert draft.content.text == "H1 closed: O 1.03402 H 1.03511 L 1.03388 C 1.03495"


def test_demo_message_does_not_see_an_h1_candle_that_has_not_arrived_yet() -> None:
    driver = demo_message_driver()
    driver.main(FIRST_HOUR + H1_STEP)

    assert driver.main(FIRST_HOUR + H1_STEP + M5_STEP) == []
    assert driver.context.latest_closed(Timeframe.H1) == driver.windows.latest_closed(Timeframe.H1)
    latest = driver.context.latest_closed(Timeframe.H1)
    assert latest is not None and latest.open_time == FIRST_HOUR


# --- demo-h1-direction ---


def direction_driver() -> StrategyDriver:
    driver = StrategyDriver(DemoH1Direction())
    driver.warm_up(hour(0, open_="1.0", close="1.1"))
    driver.main(FIRST_HOUR + H1_STEP)
    return driver


def test_demo_h1_direction_declares_h1_as_context() -> None:
    strategy = DemoH1Direction()

    assert (strategy.id, strategy.timeframe, strategy.extra_timeframes) == (
        "demo-h1-direction",
        Timeframe.M5,
        (Timeframe.H1,),
    )
    assert strategy.history == {Timeframe.M5: 1, Timeframe.H1: 2}


def test_demo_h1_direction_first_call_emits_nothing_for_the_hour_in_the_window() -> None:
    driver = StrategyDriver(DemoH1Direction())
    driver.warm_up(hour(0, open_="1.0", close="1.1"))

    assert driver.main(FIRST_HOUR + H1_STEP) == []


def test_demo_h1_direction_buys_after_an_up_hour_at_the_close_of_the_main_candle() -> None:
    driver = direction_driver()
    driver.extra(hour(1, open_="1.1", close="1.2"))

    [draft] = driver.main(FIRST_HOUR + H1_STEP * 2, close="1.08777")

    assert (draft.type, draft.content.text) == (EventType.BUY, "BUY: H1 up")
    assert draft.event_time == FIRST_HOUR + H1_STEP * 2
    assert draft.details.timeframe == "M5"
    assert (draft.details.price, draft.details.stop_loss, draft.details.take_profit) == (
        Decimal("1.08777"),
        None,
        None,
    )


def test_demo_h1_direction_sells_after_a_down_hour() -> None:
    driver = direction_driver()
    driver.extra(hour(1, open_="1.2", close="1.1"))

    [draft] = driver.main(FIRST_HOUR + H1_STEP * 2)

    assert (draft.type, draft.content.text) == (EventType.SELL, "SELL: H1 down")


def test_demo_h1_direction_does_nothing_after_a_doji_hour() -> None:
    driver = direction_driver()
    driver.extra(hour(1, open_="1.2", close="1.2"))

    assert driver.main(FIRST_HOUR + H1_STEP * 2) == []


def test_demo_h1_direction_signals_once_per_hour() -> None:
    driver = direction_driver()
    driver.extra(hour(1, open_="1.1", close="1.2"))
    driver.main(FIRST_HOUR + H1_STEP * 2)

    assert driver.main(FIRST_HOUR + H1_STEP * 2 + M5_STEP) == []


def test_demo_h1_direction_after_a_gap_judges_the_latest_hour() -> None:
    driver = direction_driver()
    driver.extra(hour(4, open_="1.3", close="1.2"))

    [draft] = driver.main(FIRST_HOUR + H1_STEP * 5)

    assert draft.type is EventType.SELL
