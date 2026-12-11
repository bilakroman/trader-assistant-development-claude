"""Checks of the strategy-execution set: failures of a run and of the executor's surroundings.

Moved parts (the rest of each check stays in its other sets):
- AC-I3-09, run part: the stream is rewound while a run is active -> `failed` with `data_rewound`, the
  executor stays ready, a new run can be started and works (old test: checks/test_i3_runs.py::test_AC_I3_09).
- NC-I3-06, executor part: a run whose strategy needs a timeframe market-data does not serve (the stub serves
  M1, M5, M15 as with MARKET_TIMEFRAMES=M1,M5,M15) -> `failed` with `start_rejected`, the executor stays ready
  (old test: checks/test_i3_runs.py::test_NC_I3_06).
- NC-I2-06: a malformed command lands in run.dead-letter, the executor logs an error and processes the next
  valid command (old test: checks/test_i2_runs.py::test_NC_I2_06; the log is read from the container instead
  of Loki).
- NC-I1-05, NC-I2-04, NC-I3-07 (one scenario, the strictest condition, design-i4 rule 3 of the move): the run
  process is killed -> `failed` with `process_exited` within 10 s, the process is not restarted, the executor
  stays ready, a new start works (old tests: checks/test_i2_runs.py::test_NC_I2_04,
  checks/test_i3_runs.py::test_NC_I3_07).
- NC-I2-07, executor part: rabbitmq stopped right after the start command and started 5 s later -> the run
  answers `running` after the broker returned (old test: checks/test_i2_runs.py::test_NC_I2_07).
- AC-I2-09, executor part: the executor is stopped and started with an active run -> the run is reported
  `stopped` with `shutdown` (if at all), `executor.started` is announced, no run process remains (old test:
  checks/test_i2_runs.py::test_AC_I2_09). Runs last: it restarts the executor.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass

import pytest

from acceptance.account import SecretFiles
from acceptance.bridge import HostBridge
from acceptance.executorset import ExecutorRun, ManagementPlayer, MarketPlayer, RunEventStream, RunExpectation
from acceptance.hostfacts import HostFacts
from acceptance.oracle import DEMO_MESSAGE, EVERY_FIFTH
from acceptance.polling import Poller
from acceptance.polling_http import HealthProbe
from acceptance.rabbit import DEAD_LETTER_QUEUE, MALFORMED_COMMAND, RabbitManagement

INSTRUMENT = "EURUSD"
RUNNING_WITHIN_S = 10.0
STOPPED_WITHIN_S = 10.0
STATE_TIMEOUT_S = 60.0
KILL_TIMEOUT_S = 10.0
NEW_RUN_TIMEOUT_S = 30.0
EVENTS_TIMEOUT_S = 150.0
BRIDGE_TIMEOUT_S = 180.0
DEAD_LETTER_TIMEOUT_S = 30.0
LOG_TIMEOUT_S = 60.0
BROKER_DOWN_S = 5.0
START_SETTLE_S = 130.0
NOT_RESTARTED_AFTER_S = 5.0
HALF_WAY = 0.5
REWOUND_M5 = 1
EVENT_EVERY = 5
RUN_M5 = 10
NEW_RUN_M5 = 30
UNSERVED_SETUP = ("M1", "M5", "M15")
ALL_TIMEFRAMES = ("M1", "M3", "M5", "M15", "H1")
RABBITMQ_MANAGEMENT_URL = "http://rabbitmq:15672"
ADMIN_ACCOUNT = "admin"
ADMIN_SECRET = "rabbitmq_admin_password"
ERROR_LEVEL = "error"
LOG_SEPARATOR = "| "


@pytest.mark.kind("behaviour")
def test_AC_I3_09_rewound_stream_fails_the_run_with_data_rewound(
    management: ManagementPlayer, market: MarketPlayer, events: RunEventStream, executor_ready: HealthProbe
) -> None:
    """The replay starts again while a run is active: the run fails with data_rewound; a new run works."""
    feed = market.feed
    market.replay_from(0)
    first, last = feed.messages[0].candle.open_time, feed.last_m1_before(feed.end)
    assert last is not None
    half = feed.boundary_after(first + (last - first) * HALF_WAY)
    run = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    run.start_running(RUNNING_WITHIN_S)
    market.advance_to(half)
    expected = [event.as_tuple() for event in RunExpectation(feed, EVERY_FIFTH).events(0, half)]
    before = events.settled(run.run_id, len(expected), EVENTS_TIMEOUT_S)
    assert RunExpectation.published(before) == expected, "the events before the rewind differ from the oracle"
    rewound_at = time.monotonic()
    market.replay_from(0)
    market.advance_to(feed.boundary_after_closed_main(0, REWOUND_M5))
    failed = management.wait_for_status(
        run.run_id, ("failed", "stopped", "running"), STATE_TIMEOUT_S, rewound_at
    )
    assert (failed.state, failed.reason) == ("failed", "data_rewound"), f"after the rewind: {failed.body}"
    assert executor_ready.is_ok(), "strategy-execution is not ready after the rewind"
    again = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    start = feed.position
    again.start_running(STATE_TIMEOUT_S)
    try:
        end = feed.boundary_after_closed_main(start, NEW_RUN_M5)
        market.advance_to(end)
        expected_new = [event.as_tuple() for event in RunExpectation(feed, EVERY_FIFTH).events(start, end)]
        published = events.settled(again.run_id, len(expected_new), EVENTS_TIMEOUT_S)
        assert RunExpectation.published(published) == expected_new, (
            "the new run's events differ from the oracle"
        )
    finally:
        again.stop(STOPPED_WITHIN_S)


@pytest.mark.kind("behaviour")
def test_NC_I3_06_unserved_timeframe_rejects_the_start(
    management: ManagementPlayer, market: MarketPlayer, executor_ready: HealthProbe
) -> None:
    """demo-message needs H1, market-data serves M1, M5, M15: failed with start_rejected, executor ready."""
    market.replay_from(0)
    market.serve_only(UNSERVED_SETUP)
    try:
        run = ExecutorRun(management, DEMO_MESSAGE, INSTRUMENT)
        run.start()
        answer = management.wait_for_status(
            run.run_id, ("failed", "running", "stopped"), STATE_TIMEOUT_S, run.sent_at
        )
        if answer.state != "failed":
            run.stop(STOPPED_WITHIN_S)
        assert (answer.state, answer.reason) == ("failed", "start_rejected"), f"run: {answer.body}"
        assert executor_ready.is_ok(), "strategy-execution is not ready"
    finally:
        market.serve_only(ALL_TIMEFRAMES)


@pytest.mark.kind("behaviour")
def test_NC_I2_06_malformed_command_is_dead_lettered_and_logged(
    management: ManagementPlayer,
    market: MarketPlayer,
    bridge: HostBridge,
    host_facts: HostFacts,
    secret_files: SecretFiles,
) -> None:
    """A malformed command is dead-lettered and logged as an error; the next valid command is processed."""
    admin = RabbitManagement(RABBITMQ_MANAGEMENT_URL, ADMIN_ACCOUNT, secret_files.read(ADMIN_SECRET))
    bridge.perform("executor-logs", BRIDGE_TIMEOUT_S, {"FACT": "nc06-before"})
    errors_before = ExecutorLog(host_facts.text("nc06-before.log")).error_lines()
    marker = uuid.uuid4().hex
    management.send_raw(f"{MALFORMED_COMMAND} {marker}".encode())

    def dead_lettered() -> bool | None:
        messages = admin.queue_messages(DEAD_LETTER_QUEUE, requeue=True)
        return True if any(marker in str(m["payload"]) for m in messages) else None

    Poller(1.0).until(dead_lettered, DEAD_LETTER_TIMEOUT_S, "the malformed command in run.dead-letter")

    def logged() -> bool | None:
        bridge.perform("executor-logs", BRIDGE_TIMEOUT_S, {"FACT": "nc06-after"})
        return True if ExecutorLog(host_facts.text("nc06-after.log")).error_lines() > errors_before else None

    Poller(2.0).until(logged, LOG_TIMEOUT_S, "an error line of strategy-execution")
    market.replay_from(0)
    run = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    run.start_running(NEW_RUN_TIMEOUT_S)
    run.stop(STOPPED_WITHIN_S)


@dataclass(frozen=True)
class KilledRun:
    """What the kill scenario observed (NC-I1-05, NC-I2-04, NC-I3-07)."""

    failed_state: str
    failed_reason: str
    failed_within_s: float
    ready_after_kill: bool
    run_processes_after: str
    running_after_failure: bool
    new_run_state: str
    new_run_first_sequence: int | None

    def assert_strictest(self) -> None:
        """The strictest condition of the three checks."""
        assert (self.failed_state, self.failed_reason) == ("failed", "process_exited"), (
            f"the killed run is {self.failed_state} with {self.failed_reason}"
        )
        assert self.failed_within_s <= KILL_TIMEOUT_S, f"failed after {self.failed_within_s:.1f} s"
        assert self.ready_after_kill, "strategy-execution is not ready after the kill"
        assert not self.run_processes_after.strip(), (
            f"a run process was restarted: {self.run_processes_after}"
        )
        assert not self.running_after_failure, "the killed run was reported running again"
        assert self.new_run_state == "running", f"a new start answered {self.new_run_state}"
        assert self.new_run_first_sequence == 1, f"the new run's first event: {self.new_run_first_sequence}"


@pytest.fixture(scope="module")
def killed_run(
    management: ManagementPlayer,
    market: MarketPlayer,
    events: RunEventStream,
    bridge: HostBridge,
    host_facts: HostFacts,
    executor_ready: HealthProbe,
) -> KilledRun:
    """Kill the run process of an active run with events, then start a new run (the scenario runs once)."""
    feed = market.feed
    market.replay_from(0)
    run = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    run.start_running(RUNNING_WITHIN_S)
    market.advance_to(feed.boundary_after_closed_main(0, RUN_M5))
    events.settled(run.run_id, RUN_M5 // EVENT_EVERY, EVENTS_TIMEOUT_S)
    bridge.perform("kill-run-process", BRIDGE_TIMEOUT_S)
    killed_at = time.monotonic()
    failed = management.wait_for_status(run.run_id, ("failed", "stopped"), KILL_TIMEOUT_S, run.sent_at)
    ready = executor_ready.is_ok()
    time.sleep(NOT_RESTARTED_AFTER_S)
    bridge.perform("executor-processes", BRIDGE_TIMEOUT_S, {"FACT": "after-kill"})
    processes = host_facts.text("after-kill.runs")
    running_again = any(
        s.state == "running" and s.received_at > failed.received_at for s in management.of_run(run.run_id)
    )
    new = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    new.start()
    answer = management.wait_for_status(
        new.run_id, ("running", "failed", "stopped"), NEW_RUN_TIMEOUT_S, new.sent_at
    )
    first_sequence = None
    try:
        if answer.state == "running":
            market.advance_to(feed.boundary_after_closed_main(feed.position, EVENT_EVERY))
            published = events.settled(new.run_id, 1, EVENTS_TIMEOUT_S)
            first_sequence = int(published[0]["sequence"]) if published else None
    finally:
        new.stop(STOPPED_WITHIN_S)
    return KilledRun(
        failed.state,
        failed.reason,
        failed.received_at - killed_at,
        ready,
        processes,
        running_again,
        answer.state,
        first_sequence,
    )


@pytest.mark.kind("behaviour")
def test_NC_I2_04_killed_run_process_fails_the_run(killed_run: KilledRun) -> None:
    """failed with process_exited within 10 s; not restarted; the executor stays ready; a new start works."""
    killed_run.assert_strictest()


@pytest.mark.kind("behaviour")
def test_NC_I1_05_killed_run_process_is_not_restarted(killed_run: KilledRun) -> None:
    """Same scenario as NC-I2-04 (merged, strictest condition): the process is not restarted."""
    killed_run.assert_strictest()


@pytest.mark.kind("behaviour")
def test_NC_I3_07_killed_run_process_during_the_data(killed_run: KilledRun) -> None:
    """Same scenario as NC-I2-04 (merged, strictest condition), with candles flowing to the run."""
    killed_run.assert_strictest()


@pytest.mark.kind("behaviour")
def test_NC_I2_07_broker_down_after_start_run_answers_running(
    management: ManagementPlayer, market: MarketPlayer, bridge: HostBridge
) -> None:
    """rabbitmq stops right after run.start and returns after 5 s: the run answers running."""
    market.replay_from(0)
    run = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    run.start()
    try:
        bridge.perform("stop-rabbitmq", BRIDGE_TIMEOUT_S)
        time.sleep(BROKER_DOWN_S)
    finally:
        bridge.perform("start-rabbitmq", BRIDGE_TIMEOUT_S)
    answer = management.wait_for_status(
        run.run_id, ("running", "failed", "stopped"), START_SETTLE_S, run.sent_at
    )
    run.stop(STOPPED_WITHIN_S)
    assert answer.state == "running", f"after the broker returned the run answered {answer.body}"


@pytest.mark.kind("behaviour")
def test_AC_I2_09_executor_restart_with_an_active_run(
    management: ManagementPlayer,
    market: MarketPlayer,
    events: RunEventStream,
    bridge: HostBridge,
    host_facts: HostFacts,
) -> None:
    """Executor stopped and started: the run is stopped with shutdown, executor.started is announced."""
    feed = market.feed
    market.replay_from(0)
    run = ExecutorRun(management, EVERY_FIFTH, INSTRUMENT)
    run.start_running(RUNNING_WITHIN_S)
    market.advance_to(feed.boundary_after_closed_main(0, RUN_M5))
    events.settled(run.run_id, RUN_M5 // EVENT_EVERY, EVENTS_TIMEOUT_S)
    since = time.monotonic()
    bridge.perform("stop-executor", BRIDGE_TIMEOUT_S)
    bridge.perform("start-executor", BRIDGE_TIMEOUT_S)
    management.wait_for_executor_started(since, STATE_TIMEOUT_S)
    after = [s for s in management.of_run(run.run_id) if s.received_at >= since]
    assert all((s.state, s.reason) == ("stopped", "shutdown") for s in after), (
        f"statuses of the run after the stop: {[s.body for s in after]}"
    )
    bridge.perform("executor-processes", BRIDGE_TIMEOUT_S, {"FACT": "after-restart"})
    assert not host_facts.text("after-restart.runs").strip(), "a run process runs after the restart"


class ExecutorLog:
    """The log lines of strategy-execution as `docker compose logs` prints them (JSON after the prefix)."""

    def __init__(self, text: str) -> None:
        """Parse text."""
        self._text = text

    def error_lines(self) -> int:
        """How many JSON lines have level error."""
        count = 0
        for line in self._text.splitlines():
            _prefix, separator, rest = line.partition(LOG_SEPARATOR)
            if not separator:
                continue
            try:
                entry = json.loads(rest)
            except ValueError:
                continue
            if isinstance(entry, dict) and str(entry.get("level", "")).lower() == ERROR_LEVEL:
                count += 1
        return count
