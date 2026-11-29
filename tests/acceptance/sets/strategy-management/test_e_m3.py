"""Checks of the strategy-management set for the timeframe M3 of iteration 4: AC-I4-11, management part.

Written from acceptance-i4.md (AC-I4-11), design-i4.md ("M3 timeframe": every validation of a timeframe uses
the contract enum, including DEFAULT_STRATEGY_TIMEFRAME) and design-i3.md (DEFAULT_STRATEGY_TIMEFRAME must
equal the strategy's main timeframe, otherwise the stack does not become ready). The demo strategies run on
M5, so DEFAULT_STRATEGY_TIMEFRAME=M3 is a mismatch: strategy-management must not become ready and must say so
with the same clear log line as for any mismatch. The reference mismatch is M15, a timeframe of iteration 3
that differs from M5; the log line of M3 must be that line with the timeframe exchanged, not a line about an
unknown value.
"""

from __future__ import annotations

import json
import re

from acceptance.bridge import HostBridge
from acceptance.hostfacts import HostFacts
from acceptance.polling_http import HealthProbe

BRIDGE_TIMEOUT_S = 300.0
VARIABLE = "DEFAULT_STRATEGY_TIMEFRAME"
M3 = "M3"
OTHER_TIMEFRAME = "M15"
PLACEHOLDER = "<timeframe>"
MESSAGE_FIELD = "message"
LEVEL_FIELD = "level"
# Lines below warning (the start-up lines that print the configuration) are not the refusal.
QUIET_LEVELS = ("debug", "info", "notice")
TIMESTAMP_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?")


class StartLog:
    """The log of one start of strategy-management with a DEFAULT_STRATEGY_TIMEFRAME (sets/.../ops.sh)."""

    def __init__(self, bridge: HostBridge, facts: HostFacts, timeframe: str) -> None:
        """Start strategy-management with the timeframe and read the verdict and the log."""
        fact = f"default-timeframe-{timeframe.lower()}"
        bridge.perform("default-timeframe", BRIDGE_TIMEOUT_S, {"TIMEFRAME": timeframe, "FACT": fact})
        self.timeframe = timeframe
        self.verdict = facts.text(f"{fact}-ready.txt").strip()
        self.text = facts.text(f"{fact}.log")

    def refusal_lines(self) -> set[str]:
        """The messages at warning or above (or without a level) that name DEFAULT_STRATEGY_TIMEFRAME or the
        timeframe, timestamps removed and the timeframe replaced by a placeholder."""
        found = set()
        token = re.compile(rf"\b{re.escape(self.timeframe)}\b")
        for line in self.text.splitlines():
            message = self._refusal_message(line)
            if message is None or (VARIABLE not in message and not token.search(message)):
                continue
            found.add(token.sub(PLACEHOLDER, TIMESTAMP_PATTERN.sub("", message)))
        return found

    @staticmethod
    def _refusal_message(line: str) -> str | None:
        try:
            entry = json.loads(line)
        except ValueError:
            return line
        if not isinstance(entry, dict) or MESSAGE_FIELD not in entry:
            return line
        if str(entry.get(LEVEL_FIELD, "")).lower() in QUIET_LEVELS:
            return None
        return str(entry[MESSAGE_FIELD])


def test_AC_I4_11_default_timeframe_m3_is_a_mismatch_with_the_demo_strategy(
    bridge: HostBridge, host_facts: HostFacts, management_ready: HealthProbe
) -> None:
    """DEFAULT_STRATEGY_TIMEFRAME=M3 with a demo strategy on M5: never ready, the log line of any mismatch."""
    reference = StartLog(bridge, host_facts, OTHER_TIMEFRAME)
    assert reference.verdict == "not-ready", f"ready with {VARIABLE}={OTHER_TIMEFRAME} (main timeframe M5)"
    expected = reference.refusal_lines()
    assert expected, f"no refusal names {VARIABLE} or {OTHER_TIMEFRAME}:\n{reference.text[-800:]}"
    on_m3 = StartLog(bridge, host_facts, M3)
    assert on_m3.verdict == "not-ready", f"ready with {VARIABLE}={M3} although the main timeframe is M5"
    got = on_m3.refusal_lines()
    assert got & expected, (
        f"{VARIABLE}={M3} is not refused as a mismatch: its lines {sorted(got)[:3]}, "
        f"the mismatch line {sorted(expected)[:3]}"
    )
    assert management_ready.is_ok(), "strategy-management is not ready again with the set's configuration"
