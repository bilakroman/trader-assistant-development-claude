"""Checks of the strategy-management set: the run life cycle (REST, commands, statuses, strategy.runs.v1).

The checks play strategy-execution on RabbitMQ (commands.md): they take the commands strategy-management sends
and answer them with statuses. Moved parts (the rest of each check stays in its other sets):
- AC-I2-06, REST and command part: a start creates a run on `M5` (D-047) with the strategy of the stack, sends
  `run.start`, and the run is `running` within 10 s once the executor confirms; strategy.runs.v1 shows
  `starting` then `running`; a second start answers 409 `CONFLICT` and sends no command (old test:
  checks/test_i2_runs.py::test_AC_I2_06; the executor part is in the strategy-execution set, the page part in
  web).
- AC-I2-07, REST and command part: a stop moves the run to `stopping`, sends `run.stop`, and the run is
  `stopped` (`user_request`) within 10 s once the executor confirms; nothing more happens to the stopped run
  during 6 x T; the next start is another run (old test: checks/test_i2_runs.py::test_AC_I2_07).
- AC-I2-09, management part: `make down && make up` of the set's stack with an active run keeps the run as it
  was (never resumed, never changed by the restart itself); the `executor.started` of the restarted executor
  stops it with `executor_restarted`; a run the executor reported `stopped` `shutdown` keeps that reason (old
  test: checks/test_i2_runs.py::test_AC_I2_09; the executor part is in the strategy-execution set, candles,
  page and stored events across the restart of the whole stack in the system set).
"""

from __future__ import annotations

import time

import httpx
import pytest

from acceptance.bridge import HostBridge
from acceptance.managementset import (
    RUN_START,
    RUN_STOP,
    ExecutorRabbitPlayer,
    ManagementRuns,
    RunDriver,
    RunMessageStream,
)
from acceptance.setconfig import SetSettings

INSTRUMENT = "EURUSD"
# The set runs with the configuration of deploy/.env.example: DEFAULT_STRATEGY_ID=every-fifth-candle, on M5.
STRATEGY = "every-fifth-candle"
MAIN_TIMEFRAME = "M5"
LIVE = "live"
RUNNING_WITHIN_S = 10.0
STOPPED_WITHIN_S = 10.0
RESTART_STATE_TIMEOUT_S = 60.0
MESSAGE_TIMEOUT_S = 30.0
QUIET_S = 5.0
QUIET_FOR_T = 6
BRIDGE_TIMEOUT_S = 420.0
ACCEPTED = httpx.codes.ACCEPTED


def _remaining(deadline: float) -> float:
    return max(deadline - time.monotonic(), 0.0)


@pytest.mark.kind("behaviour")
def test_AC_I2_06_start_runs_on_m5_and_a_second_start_conflicts(
    runs: ManagementRuns, executor: ExecutorRabbitPlayer, run_messages: RunMessageStream, driver: RunDriver
) -> None:
    """A start creates a run on M5 that is running within 10 s once confirmed; a second start is 409."""
    driver.finish_active()
    posted = time.monotonic()
    deadline = posted + RUNNING_WITHIN_S
    reply = runs.start(INSTRUMENT)
    assert reply.status_code == ACCEPTED, f"{reply.status_code} {reply.body}"
    created = reply.body
    run_id = str(created["run_id"])
    assert (created["state"], created["state_version"]) == ("starting", 1), created
    assert (created["strategy_id"], created["instrument"], created["timeframe"], created["mode"]) == (
        STRATEGY,
        INSTRUMENT,
        MAIN_TIMEFRAME,
        LIVE,
    ), f"the run is not {STRATEGY} {INSTRUMENT} {MAIN_TIMEFRAME} {LIVE} (D-047): {created}"

    command = executor.wait_for_command(run_id, RUN_START, _remaining(deadline), posted)
    assert {
        key: command.body[key] for key in ("strategy_id", "instrument", "timeframe", "mode", "producer")
    } == {
        "strategy_id": STRATEGY,
        "instrument": INSTRUMENT,
        "timeframe": MAIN_TIMEFRAME,
        "mode": LIVE,
        "producer": "strategy-management",
    }, command.body
    executor.report(run_id, "running", command_id=command.command_id)
    running = runs.wait_for_state(run_id, ("running",), _remaining(deadline))
    assert time.monotonic() - posted <= RUNNING_WITHIN_S, "the run needed more than 10 s to run"
    assert running["timeframe"] == MAIN_TIMEFRAME, f"the run's timeframe is {running['timeframe']} (D-047)"
    assert "started_at" in running, running

    run_messages.wait_for_state(run_id, "running", MESSAGE_TIMEOUT_S)
    assert run_messages.states(run_id) == ["starting", "running"], run_messages.states(run_id)
    assert all(p["timeframe"] == MAIN_TIMEFRAME for p in run_messages.changes(run_id))

    second = runs.start(INSTRUMENT)
    assert (second.status_code, second.body.get("code")) == (409, "CONFLICT"), second.body
    latest = runs.latest()
    assert latest is not None and (latest["run_id"], latest["state"]) == (run_id, "running"), latest
    time.sleep(QUIET_S)
    others = [c.body for c in executor.commands() if c.received_at >= posted and c.run_id != run_id]
    assert not others, f"commands for another run while {run_id} is active: {others}"
    assert [c.type for c in executor.commands_of(run_id, posted)] == [RUN_START], "more than one run.start"


@pytest.mark.kind("behaviour")
def test_AC_I2_07_stop_then_the_next_start_is_another_run(
    set_settings: SetSettings,
    runs: ManagementRuns,
    executor: ExecutorRabbitPlayer,
    run_messages: RunMessageStream,
    driver: RunDriver,
) -> None:
    """Stop: stopping, then stopped within 10 s; nothing more happens to the run; the next run is new."""
    latest = runs.latest()
    old = latest if latest is not None and latest["state"] == "running" else driver.running()
    old_id = str(old["run_id"])
    requested = time.monotonic()
    deadline = requested + STOPPED_WITHIN_S
    reply = runs.stop(old_id)
    assert reply.status_code == ACCEPTED, f"{reply.status_code} {reply.body}"
    assert reply.body["state"] == "stopping", reply.body

    command = executor.wait_for_command(old_id, RUN_STOP, _remaining(deadline), requested)
    executor.report(old_id, "stopped", "user_request", command.command_id)
    stopped = runs.wait_for_state(old_id, ("stopped",), _remaining(deadline))
    assert time.monotonic() - requested <= STOPPED_WITHIN_S, "the run needed more than 10 s to stop"
    assert stopped["state_reason"] == "user_request", stopped
    assert "stopped_at" in stopped, stopped

    run_messages.wait_for_state(old_id, "stopped", MESSAGE_TIMEOUT_S)
    stopped_seen = time.monotonic()
    versions = len(run_messages.changes(old_id))
    assert run_messages.states(old_id) == ["starting", "running", "stopping", "stopped"], run_messages.states(
        old_id
    )
    time.sleep(QUIET_FOR_T * set_settings.candle_interval_s)
    late = executor.commands_of(old_id, stopped_seen)
    assert not late, f"commands for the stopped run after 'stopped': {[c.body for c in late]}"
    assert len(run_messages.changes(old_id)) == versions, "the stopped run changed again"
    again = runs.stop(old_id)
    assert (again.status_code, again.body["state"], again.body["state_version"]) == (
        ACCEPTED,
        "stopped",
        stopped["state_version"],
    ), f"a repeated stop changed the stopped run: {again.body}"

    started = time.monotonic()
    new = runs.start(INSTRUMENT)
    assert new.status_code == ACCEPTED, f"{new.status_code} {new.body}"
    new_id = str(new.body["run_id"])
    assert new_id != old_id, "the next start returned the stopped run"
    assert (new.body["state"], new.body["state_version"]) == ("starting", 1), new.body
    executor.wait_for_command(new_id, RUN_START, RUNNING_WITHIN_S, started)
    latest_after = runs.latest()
    assert latest_after is not None and latest_after["run_id"] == new_id, latest_after
    # Ended before its start timeout (60 s) could fail it, so that the next check starts from no active run.
    driver.finish_active()


@pytest.mark.kind("behaviour")
def test_AC_I2_09_restart_keeps_the_run_until_the_executor_announces_its_start(
    runs: ManagementRuns,
    executor: ExecutorRabbitPlayer,
    run_messages: RunMessageStream,
    driver: RunDriver,
    bridge: HostBridge,
) -> None:
    """Across make down && make up the run stays; executor.started stops it (or shutdown did)."""
    run = driver.running()
    run_id = str(run["run_id"])
    bridge.perform("restart-set", BRIDGE_TIMEOUT_S)
    after = runs.get(run_id)
    assert (after["state"], after["state_version"]) == ("running", run["state_version"]), (
        f"the restart of strategy-management changed the run: {after}"
    )

    announced = time.monotonic()
    executor.announce_started()
    stopped = runs.wait_for_state(run_id, ("stopped",), RESTART_STATE_TIMEOUT_S)
    assert stopped["state_reason"] == "executor_restarted", stopped
    last = run_messages.wait_for_state(run_id, "stopped", MESSAGE_TIMEOUT_S)
    assert last["state_reason"] == "executor_restarted", last
    time.sleep(QUIET_S)
    resumed = [c.body for c in executor.commands_of(run_id, announced) if c.type == RUN_START]
    assert not resumed, f"the run was resumed: {resumed}"
    latest = runs.latest()
    assert latest is not None and (latest["run_id"], latest["state"]) == (run_id, "stopped"), latest

    shut = driver.running()
    shut_id = str(shut["run_id"])
    executor.report(shut_id, "stopped", "shutdown")
    reported = runs.wait_for_state(shut_id, ("stopped",), RESTART_STATE_TIMEOUT_S)
    assert reported["state_reason"] == "shutdown", reported
    executor.announce_started()
    time.sleep(QUIET_S)
    kept = runs.get(shut_id)
    assert (kept["state"], kept.get("state_reason"), kept["state_version"]) == (
        "stopped",
        "shutdown",
        reported["state_version"],
    ), f"executor.started changed a run that was already stopped: {kept}"
