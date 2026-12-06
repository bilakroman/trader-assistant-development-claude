"""AC-I2-15, a step of the iteration gate: `make acceptance-measure` (tests/acceptance/measure-check.sh).

The host script measured the stack with `make measure` while a run was active; this check judges its facts
(acceptance/measurecheck.py) with the conditions of the iteration 3 suite's test.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from acceptance.hostfacts import HostFacts
from acceptance.measurecheck import MeasureVerdict


@pytest.mark.kind("tool")
def test_AC_I2_15_limits_of_design_and_no_container_above_its_memory() -> None:
    """After 10 minutes with an active run every container has its limits and stays within its memory."""
    problems = MeasureVerdict(HostFacts(Path(os.environ["MEASURE_FACTS_DIR"]))).problems()
    assert not problems, "AC-I2-15:\n" + "\n".join(problems)
