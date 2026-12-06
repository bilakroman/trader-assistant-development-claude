"""Checks of the strategy-outcomes set: storage and REST of events (docs/design-i4.md, "Where the existing
checks go").

The checks play strategy-execution: they publish the oracle's events of a run to strategy.events.v1 and read
what strategy-outcomes stored through its own REST API. Moved parts (the rest of each check stays in its other
sets):
- AC-I3-11, storage part: the stored events of a run equal the oracle exactly (old test:
  checks/test_i3_runs.py:: test_AC_I3_11, same comparison: EventMatcher.stored_tuple against
  ExpectedEvent.as_tuple, common fields).
- NC-I2-05, storage part: worker stopped for 10 x T during a run, every event stored exactly once afterwards
  (old test: checks/test_i2_runs.py::test_NC_I2_05; "live markers keep appearing meanwhile" stays in the
  system set).
"""

from __future__ import annotations

import time
import uuid

import pytest

from acceptance.bridge import HostBridge
from acceptance.eventfeed import ExecutorPlayer, StoredEventReader
from acceptance.i3runs import EventMatcher, StoredEventChecks
from acceptance.oracle import EVERY_FIFTH, STRATEGY_IDS, OracleMessage
from acceptance.oracleevents import OracleRunEvents
from acceptance.setconfig import SetSettings

INSTRUMENT = "EURUSD"
EVENT_TYPES = {"BUY", "SELL", "MESSAGE", "MARKER"}
STORE_TIMEOUT_S = 90.0
BRIDGE_TIMEOUT_S = 180.0
DOWN_FOR_T = 10
EVENTS_BEFORE_STOP = 10
EVENTS_WHILE_STOPPED = 10


@pytest.mark.kind("behaviour")
def test_AC_I3_11_stored_events_equal_the_oracle(
    executor: ExecutorPlayer, stored: StoredEventReader, oracle_messages: list[OracleMessage]
) -> None:
    """For each demo strategy the stored events of a run equal the oracle exactly; each event validates."""
    seen_types: set[str] = set()
    for strategy in STRATEGY_IDS:
        run_id = str(uuid.uuid4())
        run = OracleRunEvents(strategy, INSTRUMENT, oracle_messages)
        for message in run.messages(run_id):
            executor.publish(message)
        expected = [event.as_tuple() for event in run.expected]
        events = stored.at_least(
            run_id, len(expected), STORE_TIMEOUT_S, f"{len(expected)} stored events of {strategy}"
        )
        assert events, f"{strategy}: the run stored no event"
        StoredEventChecks.common_fields(events, strategy, INSTRUMENT)
        assert [EventMatcher.stored_tuple(event) for event in events] == expected, (
            f"{strategy}: the stored events do not equal the oracle"
        )
        seen_types |= {str(event["type"]) for event in events}
    assert seen_types >= EVENT_TYPES, f"event types never stored: {sorted(EVENT_TYPES - seen_types)}"


@pytest.mark.kind("behaviour")
def test_NC_I2_05_worker_stopped_every_event_stored_once(
    set_settings: SetSettings,
    executor: ExecutorPlayer,
    stored: StoredEventReader,
    oracle_messages: list[OracleMessage],
    bridge: HostBridge,
) -> None:
    """Events keep coming while the worker is down for 10 x T; afterwards each is stored exactly once."""
    run_id = str(uuid.uuid4())
    messages = OracleRunEvents(EVERY_FIFTH, INSTRUMENT, oracle_messages).messages(run_id)
    head = messages[:EVENTS_BEFORE_STOP]
    during = messages[EVENTS_BEFORE_STOP : EVENTS_BEFORE_STOP + EVENTS_WHILE_STOPPED]
    tail = messages[EVENTS_BEFORE_STOP + EVENTS_WHILE_STOPPED :]
    for message in head:
        executor.publish(message)
    stored.at_least(run_id, len(head), STORE_TIMEOUT_S, "the events published before the stop")
    down_for_s = DOWN_FOR_T * set_settings.candle_interval_s
    bridge.perform("stop-outcomes-worker", BRIDGE_TIMEOUT_S)
    stopped_at = time.monotonic()
    try:
        for message in during:
            executor.publish(message)
            time.sleep(down_for_s / (len(during) + 1))
        executor.publish(head[-1])
        remaining = down_for_s - (time.monotonic() - stopped_at)
        if remaining > 0:
            time.sleep(remaining)
    finally:
        bridge.perform("start-outcomes-worker", BRIDGE_TIMEOUT_S)
    for message in tail:
        executor.publish(message)
    published = sorted({int(message["payload"]["sequence"]) for message in messages})
    events = stored.at_least(run_id, len(published), STORE_TIMEOUT_S, "the worker to catch up")
    sequences = [int(event["sequence"]) for event in events]
    assert sequences == list(range(1, len(published) + 1)), f"stored {sequences}, published {published}"
