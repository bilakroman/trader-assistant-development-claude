"""Checks of the strategy-execution set for the timeframe M3 of iteration 4: AC-I4-11, executor part.

Written from acceptance-i4.md (AC-I4-11), design-i4.md ("M3 timeframe": the Timeframe value object accepts M3,
the five demo strategies stay on M5), design-i3.md ("Run process", rule 1: a start whose timeframe differs
from the strategy's main timeframe is rejected with `start_rejected`) and contracts/commands.md. A run on M3
with a test strategy is covered by the service's unit tests; here a `run.start` on M3 with a demo strategy
must be rejected because the main timeframe differs, exactly as a start on another timeframe the contract
knows (M15), and not as a command with an unknown timeframe (which would be dead-lettered or rejected
differently).
"""

from __future__ import annotations

import re

import pytest

from acceptance.executorset import ExecutorRun, ManagementPlayer, MarketPlayer, ReceivedStatus
from acceptance.oracle import DEMO_MESSAGE
from acceptance.polling_http import HealthProbe

INSTRUMENT = "EURUSD"
M3 = "M3"
# A timeframe of iteration 3 that differs from the demo strategies' main timeframe M5: the reference
# rejection.
OTHER_TIMEFRAME = "M15"
STATE_TIMEOUT_S = 60.0
STOPPED_WITHIN_S = 10.0
PLACEHOLDER = "<timeframe>"
ID_PLACEHOLDER = "<id>"
UUID_PATTERN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class Rejection:
    """The executor's answer to a start on one timeframe, comparable across timeframes."""

    def __init__(self, management: ManagementPlayer, strategy_id: str, timeframe: str) -> None:
        """A new run of strategy_id on timeframe."""
        self._management = management
        self._run = ExecutorRun(management, strategy_id, INSTRUMENT)
        self._strategy_id = strategy_id
        self._timeframe = timeframe

    def answer(self) -> ReceivedStatus:
        """Send run.start on the timeframe and return the first running/stopped/failed status."""
        self._management.start(self._run.run_id, self._strategy_id, INSTRUMENT, self._timeframe)
        answer = self._management.wait_for_status(
            self._run.run_id, ("failed", "running", "stopped"), STATE_TIMEOUT_S
        )
        if answer.state == "running":
            self._run.stop(STOPPED_WITHIN_S)
        return answer

    def normalised_detail(self, answer: ReceivedStatus) -> str:
        """The status detail, the requested timeframe and identifiers as placeholders (empty when none)."""
        detail = UUID_PATTERN.sub(ID_PLACEHOLDER, str(answer.body.get("detail", "")))
        return re.sub(rf"\b{re.escape(self._timeframe)}\b", PLACEHOLDER, detail)


@pytest.mark.kind("behaviour")
def test_AC_I4_11_start_on_m3_with_a_demo_strategy_is_rejected_as_a_mismatch(
    management: ManagementPlayer, market: MarketPlayer, executor_ready: HealthProbe
) -> None:
    """run.start on M3 with a demo strategy (main M5): `failed` `start_rejected`, the same as for M15."""
    market.replay_from(0)
    reference = Rejection(management, DEMO_MESSAGE, OTHER_TIMEFRAME)
    other = reference.answer()
    assert (other.state, other.reason) == ("failed", "start_rejected"), (
        f"start on {OTHER_TIMEFRAME} (the reference mismatch): {other.body}"
    )
    on_m3 = Rejection(management, DEMO_MESSAGE, M3)
    answer = on_m3.answer()
    assert (answer.state, answer.reason) == ("failed", "start_rejected"), f"start on M3: {answer.body}"
    assert on_m3.normalised_detail(answer) == reference.normalised_detail(other), (
        f"M3 is rejected for another reason than a timeframe that differs from the main one: "
        f"M3 {answer.body.get('detail')!r}, {OTHER_TIMEFRAME} {other.body.get('detail')!r}"
    )
    assert executor_ready.is_ok(), "strategy-execution is not ready after the rejected starts"
