"""Unit tests of the domain layer."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from domain.closed_candle_gate import ClosedCandleGate
from domain.errors import InvalidRunTransitionError, InvalidStrategyConfigurationError
from domain.event_draft import EventType
from domain.every_fifth_candle import EveryFifthCandle
from domain.run import Run, RunState
from tests.support import candle

RUN_ID = uuid.UUID("3fa85f64-5717-4562-b3fc-2c963f66afa6")


def new_run() -> Run:
    return Run(RUN_ID, "every-fifth-candle", "EURUSD", "M1", {})


def state_name(run: Run) -> str:
    return run.state.value


def test_marker_on_candles_5_10_15_and_no_other() -> None:
    strategy = EveryFifthCandle()

    marked = [i + 1 for i in range(15) if strategy.on_candle(candle(i))]

    assert marked == [5, 10, 15]


def test_marker_has_event_time_content_and_details_of_the_candle() -> None:
    strategy = EveryFifthCandle()
    drafts = [strategy.on_candle(candle(i)) for i in range(5)]

    draft = drafts[4][0]

    assert draft.type is EventType.MARKER
    assert draft.event_time == candle(4).open_time
    assert draft.content.text == "5"
    assert (draft.details.instrument, draft.details.timeframe) == ("EURUSD", "M1")
    assert draft.details.price == Decimal("1.08054")
    assert isinstance(draft.details.price, Decimal)


def test_interval_must_be_positive() -> None:
    with pytest.raises(InvalidStrategyConfigurationError):
        EveryFifthCandle(n=0)


def test_custom_interval() -> None:
    strategy = EveryFifthCandle(n=2)

    assert [bool(strategy.on_candle(candle(i))) for i in range(4)] == [False, True, False, True]


def test_gate_admits_a_closed_candle_once() -> None:
    gate = ClosedCandleGate()

    assert gate.admit(candle(0)) is True
    assert gate.admit(candle(0)) is False


def test_gate_ignores_updated_candles() -> None:
    gate = ClosedCandleGate()

    assert gate.admit(candle(0, closed=False, sequence=1)) is False
    assert gate.admit(candle(0, closed=True, sequence=2)) is True


def test_gate_drops_out_of_order_sequence() -> None:
    gate = ClosedCandleGate()
    gate.admit(candle(1, sequence=5))

    assert gate.admit(candle(0, sequence=3)) is False


def test_run_assigns_consecutive_sequence_and_deterministic_event_id() -> None:
    run = new_run()
    run.start()
    draft = EveryFifthCandle(n=1).on_candle(candle(0))[0]

    first, second = run.assign(draft), run.assign(draft)

    assert (first.sequence, second.sequence) == (1, 2)
    assert first.event_id == uuid.uuid5(RUN_ID, "1")
    assert second.event_id == uuid.uuid5(RUN_ID, "2")
    assert first.run_id == RUN_ID


def test_run_cannot_assign_before_start() -> None:
    draft = EveryFifthCandle(n=1).on_candle(candle(0))[0]

    with pytest.raises(InvalidRunTransitionError):
        new_run().assign(draft)


def test_run_life_cycle() -> None:
    run = new_run()
    assert state_name(run) == "created"
    run.start()
    assert state_name(run) == "running"
    run.stop()
    assert state_name(run) == "stopped"
    with pytest.raises(InvalidRunTransitionError):
        run.start()


def test_run_fail_and_read_only_parameters() -> None:
    run = Run(RUN_ID, "every-fifth-candle", "EURUSD", "M1", {"n": "5"})
    run.start()

    run.fail()

    assert run.state is RunState.FAILED
    assert dict(run.parameters) == {"n": "5"}
    assert (run.strategy_id, run.instrument, run.timeframe) == ("every-fifth-candle", "EURUSD", "M1")
    with pytest.raises(InvalidRunTransitionError):
        run.fail()
