"""Checks of the strategy-management set for the timeframe M3 of iteration 4: AC-I4-11, management part.

Written from acceptance-i4.md (AC-I4-11), design-i4.md ("M3 timeframe": every validation of a timeframe uses
the contract enum, including DEFAULT_STRATEGY_TIMEFRAME) and the owner's decision on CR-T-I4-09-1
(2026-11-29): strategy-management does not compare DEFAULT_STRATEGY_TIMEFRAME with the strategy's main
timeframe at its own start; that check is strategy-execution's at run start (`start_rejected`). So
DEFAULT_STRATEGY_TIMEFRAME=M3 is a valid value and strategy-management becomes ready with it, while a value
outside the contract enum (M2) is still refused: never ready, with a clear log line naming the variable.
"""

from __future__ import annotations

import json

import pytest

from acceptance.bridge import HostBridge
from acceptance.hostfacts import HostFacts
from acceptance.polling_http import HealthProbe

BRIDGE_TIMEOUT_S = 300.0
VARIABLE = "DEFAULT_STRATEGY_TIMEFRAME"
M3 = "M3"
# A value outside the contract enum of 1.3.0: still refused.
UNKNOWN_TIMEFRAME = "M2"
LEVEL_FIELD = "level"
# Lines below warning (the start-up lines that print the configuration) are not the refusal.
QUIET_LEVELS = ("debug", "info", "notice")


class StartLog:
    """The log of one start of strategy-management with a DEFAULT_STRATEGY_TIMEFRAME (sets/.../ops.sh)."""

    def __init__(self, bridge: HostBridge, facts: HostFacts, timeframe: str) -> None:
        """Start strategy-management with the timeframe and read the verdict and the log."""
        fact = f"default-timeframe-{timeframe.lower()}"
        bridge.perform("default-timeframe", BRIDGE_TIMEOUT_S, {"TIMEFRAME": timeframe, "FACT": fact})
        self.timeframe = timeframe
        self.verdict = facts.text(f"{fact}-ready.txt").strip()
        self.text = facts.text(f"{fact}.log")

    def refusal_lines(self) -> list[str]:
        """The log lines at warning or above (or without a level) that name DEFAULT_STRATEGY_TIMEFRAME in any
        field (the service may put the reason into `message` or into an `exception` field)."""
        return [line for line in self.text.splitlines() if VARIABLE in line and self._is_refusal(line)]

    @staticmethod
    def _is_refusal(line: str) -> bool:
        try:
            entry = json.loads(line)
        except ValueError:
            return True
        if not isinstance(entry, dict):
            return True
        return str(entry.get(LEVEL_FIELD, "")).lower() not in QUIET_LEVELS


@pytest.mark.kind("behaviour")
def test_AC_I4_11_default_timeframe_m3_is_accepted_and_an_unknown_value_refused(
    bridge: HostBridge, host_facts: HostFacts, management_ready: HealthProbe
) -> None:
    """DEFAULT_STRATEGY_TIMEFRAME=M2: never ready, a refusal naming the variable; =M3: ready."""
    unknown = StartLog(bridge, host_facts, UNKNOWN_TIMEFRAME)
    assert unknown.verdict == "not-ready", (
        f"ready with {VARIABLE}={UNKNOWN_TIMEFRAME}, a value outside the enum"
    )
    assert unknown.refusal_lines(), (
        f"no refusal line names {VARIABLE} for {UNKNOWN_TIMEFRAME}:\n{unknown.text[-800:]}"
    )
    on_m3 = StartLog(bridge, host_facts, M3)
    assert on_m3.verdict == "ready", (
        f"not ready with {VARIABLE}={M3}, a value of the contract enum; refusal lines: "
        f"{sorted(on_m3.refusal_lines())[:3]}"
    )
    assert management_ready.is_ok(), "strategy-management is not ready again with the set's configuration"
