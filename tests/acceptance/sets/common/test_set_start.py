"""Checks of every set that run first: the forced-failure switch of the runner (AC-I4-05)."""

from __future__ import annotations

from acceptance.setconfig import SetSettings


def test_AC_I4_05_forced_failure_switch(set_settings: SetSettings) -> None:
    """ACCEPTANCE_FORCE_FAIL=1 (a switch of run-set.sh used only by AC-I4-05) makes this check fail."""
    assert not set_settings.force_fail, (
        "forced failure: ACCEPTANCE_FORCE_FAIL=1 makes this check fail on purpose (AC-I4-05); "
        "the runner must exit non-zero and still remove its project"
    )
