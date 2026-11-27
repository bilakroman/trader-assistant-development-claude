"""Probe of NC-I4-04, run in its own pytest session by sets/common/test_set_end.py, never collected by a set
run.

The probe sends a violating request to the stub named by PROBE_ROLE and asserts nothing itself: the contract
guard of sets/conftest.py must make it fail with the violation in its message.
"""

from __future__ import annotations

import os

from acceptance.setconfig import SetSettings
from acceptance.stubclient import ViolatingRequests


def test_probe_check_that_sends_a_violating_request(set_settings: SetSettings) -> None:
    """A check whose request breaks the contract of a stub."""
    role = os.environ["PROBE_ROLE"]
    ViolatingRequests.of(role).send(set_settings.stub_urls[role])
