"""Checks of the strategy-management set: requests the REST API refuses.

Moved (old tests through the gateway, now at strategy-management directly):
- NC-I2-02: a start without `instrument`, with an extra field `timeframe`, and for `GBPUSD` (not served by the
  stack) answers 400 `VALIDATION_FAILED`, 400 `VALIDATION_FAILED`, 404 `NOT_FOUND`; no run is created and no
  command is sent (old test: checks/test_i2_access.py::test_NC_I2_02).
- NC-I2-03: a stop of a run that does not exist answers 404 `NOT_FOUND` (old test:
  checks/test_i2_access.py::test_NC_I2_03).
"""

from __future__ import annotations

import time
import uuid

import pytest

from acceptance.managementset import ExecutorRabbitPlayer, ManagementRuns, RunDriver

QUIET_S = 3.0


@pytest.mark.kind("behaviour")
def test_NC_I2_02_invalid_start_requests_are_refused(
    runs: ManagementRuns, executor: ExecutorRabbitPlayer, driver: RunDriver
) -> None:
    """Without instrument or with an extra field: 400; an instrument the stack does not serve: 404."""
    driver.finish_active()
    before = runs.latest()
    sent = time.monotonic()
    try:
        missing = runs.post_start({})
        extra = runs.post_start({"instrument": "EURUSD", "timeframe": "M1"})
        unserved = runs.post_start({"instrument": "GBPUSD"})
        assert (missing.status_code, missing.body.get("code")) == (400, "VALIDATION_FAILED"), missing.body
        assert (extra.status_code, extra.body.get("code")) == (400, "VALIDATION_FAILED"), extra.body
        assert (unserved.status_code, unserved.body.get("code")) == (404, "NOT_FOUND"), unserved.body
        assert runs.latest() == before, "a refused start created a run"
        time.sleep(QUIET_S)
        sent_commands = [c.body for c in executor.commands() if c.received_at >= sent]
        assert not sent_commands, f"a refused start sent commands: {sent_commands}"
    finally:
        driver.finish_active()


@pytest.mark.kind("behaviour")
def test_NC_I2_03_stop_of_an_unknown_run_is_not_found(runs: ManagementRuns) -> None:
    """Stopping a run that does not exist is 404 NOT_FOUND."""
    reply = runs.stop(str(uuid.uuid4()))
    assert (reply.status_code, reply.body.get("code")) == (404, "NOT_FOUND"), (
        f"{reply.status_code} {reply.body}"
    )
