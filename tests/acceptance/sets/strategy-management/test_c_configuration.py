"""Checks of the strategy-management set: configuration errors.

Moved:
- NC-I3-04: with `DEFAULT_STRATEGY_ID=unknown-strategy` strategy-management never becomes ready (watched 40 s,
  as in the iteration 3 suite) and its log names every known strategy id (old test:
  checks/test_i3_import.py::test_NC_I3_04 with lib-i3.sh `nc04_scenario`). Afterwards the service runs again
  with the set's configuration.
"""

from __future__ import annotations

from acceptance.bridge import HostBridge
from acceptance.hostfacts import HostFacts
from acceptance.oracle import STRATEGY_IDS
from acceptance.polling_http import HealthProbe

BRIDGE_TIMEOUT_S = 300.0


def test_NC_I3_04_unknown_default_strategy_is_never_ready(
    bridge: HostBridge, host_facts: HostFacts, management_ready: HealthProbe
) -> None:
    """An unknown DEFAULT_STRATEGY_ID: no readiness, and the log lists the known ids."""
    bridge.perform("unknown-strategy", BRIDGE_TIMEOUT_S)
    verdict = host_facts.text("unknown-strategy-ready.txt").strip()
    assert verdict == "not-ready", f"strategy-management became ready with an unknown strategy id ({verdict})"
    logs = host_facts.text("unknown-strategy.log")
    for known in STRATEGY_IDS:
        assert known in logs, f"the log does not list {known}:\n{logs[-800:]}"
    assert management_ready.is_ok(), "strategy-management is not ready again with the set's configuration"
