"""Checks of the strategy-outcomes set for the timeframe M3 of iteration 4: AC-I4-11, outcomes part.

Written from acceptance-i4.md (AC-I4-11: events with `details.timeframe` M3 are stored and returned),
design-i4.md ("M3 timeframe": every validation of a timeframe uses the contract enum) and the contracts of set
1.3.0. The check plays strategy-execution of a run on M3: the oracle's events of demo-buy and
every-fifth-candle (prices, stop loss, take profit and markers), each placed on the M3 candle whose interval
contains its candle (an event_time aligned to three minutes, as a run on M3 produces), published to
strategy.events.v1.
"""

from __future__ import annotations

import uuid

import pytest

from acceptance.eventfeed import ExecutorPlayer, StoredEventReader
from acceptance.i3runs import EventMatcher
from acceptance.jsontypes import JsonObject
from acceptance.oracle import DEMO_BUY, EVERY_FIFTH, M3, Alignment, OracleMessage, format_utc, parse_utc
from acceptance.oracleevents import OracleRunEvents

INSTRUMENT = "EURUSD"
STORE_TIMEOUT_S = 90.0
STRATEGIES = (DEMO_BUY, EVERY_FIFTH)
IDENTITY_FIELDS = ("event_id", "run_id", "strategy_id")


class M3Run:
    """The oracle's events of a demo strategy as a run on M3 publishes them."""

    def __init__(self, strategy_id: str, oracle_messages: list[OracleMessage]) -> None:
        """A new run id; the events of strategy_id moved onto M3."""
        self.run_id = str(uuid.uuid4())
        self.payloads = [
            self._on_m3(payload)
            for payload in OracleRunEvents(strategy_id, INSTRUMENT, oracle_messages).payloads(self.run_id)
        ]

    def messages(self) -> list[JsonObject]:
        """The stream messages of the events."""
        return [OracleRunEvents.message_of(payload) for payload in self.payloads]

    @staticmethod
    def compared(event: JsonObject) -> tuple[object, ...]:
        """Identity, instrument and the fields of the iteration 3 comparison (prices as decimals)."""
        identity = tuple(event.get(name) for name in IDENTITY_FIELDS)
        return (*identity, event["details"]["instrument"], *EventMatcher.stored_tuple(event))

    @staticmethod
    def _on_m3(payload: JsonObject) -> JsonObject:
        details = {**payload["details"], "timeframe": M3}
        event_time = format_utc(Alignment.start(parse_utc(str(payload["event_time"])), M3))
        return {**payload, "event_time": event_time, "details": details}


@pytest.mark.kind("behaviour")
def test_AC_I4_11_events_on_m3_are_stored_and_returned(
    executor: ExecutorPlayer, stored: StoredEventReader, oracle_messages: list[OracleMessage]
) -> None:
    """Events with details.timeframe M3 are stored and returned unchanged, in sequence order, validated."""
    for strategy in STRATEGIES:
        run = M3Run(strategy, oracle_messages)
        assert run.payloads, f"{strategy}: the oracle has no event"
        for message in run.messages():
            executor.publish(message)
        events = stored.at_least(
            run.run_id,
            len(run.payloads),
            STORE_TIMEOUT_S,
            f"{len(run.payloads)} stored M3 events of {strategy}",
        )
        assert [event["details"]["timeframe"] for event in events] == [M3] * len(run.payloads), (
            f"{strategy}: stored timeframes {sorted({str(e['details']['timeframe']) for e in events})}"
        )
        got = [M3Run.compared(event) for event in events]
        sent = [M3Run.compared(payload) for payload in run.payloads]
        assert got == sent, f"{strategy}: the stored M3 events differ from the published ones"
