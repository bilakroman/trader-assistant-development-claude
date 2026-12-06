"""Checks of the strategy-management set: the broker away during a start (NC-I2-07, management part).

NC-I2-07 (acceptance.md): "Stop `rabbitmq` right after pressing `run-start`, start it again after 5 s. The
run reaches `running` after the broker returns, or `failed` with `start_timeout` if it returned after 60 s; it
never stays `starting`." The checks play strategy-execution on RabbitMQ (commands.md); the executor part (the
executor answers `running` after the broker returns) is in the strategy-execution set, the whole path with the
page in the system set.

- The broker returns within the start timeout: the `run.start` of the outbox is delivered after it returns,
  the executor's `running` is applied, the run is `running` (never `failed`). RabbitMQ needs most of
  the 60 s to stop and boot again (cpus 0.5 in deploy/compose.yaml), and the clients need a few seconds to
  reconnect after it is back: `running` is required when the broker was back at least RECONNECT_MARGIN_S
  before the timeout; closer to the timeout (the boundary) both outcomes of the document are accepted,
  `failed` only as `start_timeout` after 60 s, and the run never stays `starting`.
- The executor never answers: the run is `starting` until the start timeout (RUN_START_TIMEOUT_SECONDS, 60 s,
  commands.md) has passed, then `failed` `start_timeout`, and a `run.stop` is sent; it never stays `starting`.
"""

from __future__ import annotations

import time
from datetime import datetime

import pytest

from acceptance.bridge import HostBridge
from acceptance.managementset import RUN_START, RUN_STOP, ExecutorRabbitPlayer, ManagementRuns, RunDriver
from acceptance.polling import Poller

INSTRUMENT = "EURUSD"
BROKER_DOWN_S = 5.0
START_TIMEOUT_S = 60.0
# Reconnection of strategy-management and the executor after the broker is reachable again.
RECONNECT_MARGIN_S = 10.0
# The run must have left `starting` by then (the system set's budget for the same condition).
LEAVES_STARTING_WITHIN_S = 130.0
COMMAND_AFTER_BROKER_S = 60.0
STATE_TIMEOUT_S = 30.0
STATE_POLL_S = 1.0
BRIDGE_TIMEOUT_S = 300.0
ACCEPTED = 202


def _seconds_between(earlier: str, later: str) -> float:
    return (datetime.fromisoformat(later) - datetime.fromisoformat(earlier)).total_seconds()


@pytest.mark.kind("behaviour")
def test_NC_I2_07_broker_back_within_the_start_timeout_the_run_reaches_running(
    runs: ManagementRuns, executor: ExecutorRabbitPlayer, driver: RunDriver, bridge: HostBridge
) -> None:
    """rabbitmq stopped right after the start, back after 5 s: the command follows, the run runs."""
    driver.finish_active()
    posted = time.monotonic()
    reply = runs.start(INSTRUMENT)
    assert reply.status_code == ACCEPTED, f"{reply.status_code} {reply.body}"
    run_id = str(reply.body["run_id"])
    try:
        bridge.perform("stop-rabbitmq", BRIDGE_TIMEOUT_S)
        time.sleep(BROKER_DOWN_S)
    finally:
        bridge.perform("start-rabbitmq", BRIDGE_TIMEOUT_S)
    back_after = time.monotonic() - posted
    command = executor.wait_for_command(run_id, RUN_START, COMMAND_AFTER_BROKER_S, posted)
    executor.report(run_id, "running", command_id=command.command_id)
    settled = runs.wait_for_state(run_id, ("running", "failed"), STATE_TIMEOUT_S)
    if back_after <= START_TIMEOUT_S - RECONNECT_MARGIN_S:
        assert settled["state"] == "running", (
            f"the broker was back {back_after:.0f} s after the start, but the run is {settled}"
        )
    elif settled["state"] == "failed":
        assert settled.get("state_reason") == "start_timeout", settled
        waited = _seconds_between(str(settled["created_at"]), str(settled["updated_at"]))
        assert waited >= START_TIMEOUT_S, (
            f"the run failed with start_timeout after {waited:.1f} s, before 60 s"
        )
    driver.finish_active()


@pytest.mark.kind("behaviour")
def test_NC_I2_07_no_answer_fails_the_run_with_start_timeout_after_the_timeout(
    runs: ManagementRuns, executor: ExecutorRabbitPlayer, driver: RunDriver
) -> None:
    """No `running` from the executor: `start_timeout` after 60 s, then a run.stop; never stays starting."""
    driver.finish_active()
    posted = time.monotonic()
    reply = runs.start(INSTRUMENT)
    assert reply.status_code == ACCEPTED, f"{reply.status_code} {reply.body}"
    run_id = str(reply.body["run_id"])
    executor.wait_for_command(run_id, RUN_START, STATE_TIMEOUT_S, posted)
    failed = Poller(STATE_POLL_S).until(
        lambda: run if (run := runs.get(run_id))["state"] != "starting" else None,
        LEAVES_STARTING_WITHIN_S,
        f"run {run_id} to leave starting",
    )
    assert (failed["state"], failed.get("state_reason")) == ("failed", "start_timeout"), failed
    waited = _seconds_between(str(failed["created_at"]), str(failed["updated_at"]))
    assert waited >= START_TIMEOUT_S, f"the run failed with start_timeout after {waited:.1f} s, before 60 s"
    executor.wait_for_command(run_id, RUN_STOP, STATE_TIMEOUT_S, posted)
