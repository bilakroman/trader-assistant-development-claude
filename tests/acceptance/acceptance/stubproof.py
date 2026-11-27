"""NC-I4-04: a stub refuses a violating request, records it, and the check that sent it fails with the
violation.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from acceptance.contracts import ContractKind, ContractValidator
from acceptance.stubclient import StubClient, ViolatingRequests

HTTP_ERROR_FLOOR = 400
PROBE_RUN_DIR = "/tmp/nc-i4-04-probe"
PROBE_TIMEOUT_S = 120
GUARD_MESSAGE = "contract violation received by a stub"
QUOTED_VIOLATION_CHARS = 60


class StubViolationProof:
    """The two halves of NC-I4-04 against one stub."""

    def __init__(self, client: StubClient, base_url: str, validator: ContractValidator) -> None:
        """Prove it on the stub of client, reachable at base_url."""
        self._client = client
        self._base_url = base_url
        self._validator = validator

    def refused_and_recorded(self) -> str:
        """Send the role's violating request: the answer is an error and the stub records the violation."""
        request = ViolatingRequests.of(self._client.role)
        before = self._client.request_count()
        reply = request.send(self._base_url)
        assert reply.status_code >= HTTP_ERROR_FLOOR, (
            f"stub {self._client.role} answered a violating request with {reply.status_code}: "
            f"{reply.text[:300]}"
        )
        self._validator.validate(ContractKind.PROBLEM, reply.json(), f"stub:{self._client.role}")
        assert reply.json()["code"] == "VALIDATION_FAILED", reply.text
        recorded = self._client.violations(before)
        assert recorded and request.broken_rule in recorded[0].describe(), (
            f"stub {self._client.role} did not record the violation: {recorded}"
        )
        return recorded[0].describe()

    def owning_check_fails(self, probe: Path, code_dir: Path, set_name: str, violation: str) -> None:
        """Run the probe check in its own pytest session: it must fail with the violation in its message."""
        environment = {
            **os.environ,
            "ACCEPTANCE_RUN_DIR": PROBE_RUN_DIR,
            "SET_STUB_URLS": f"{self._client.role}={self._base_url}",
            "PROBE_ROLE": self._client.role,
            "ACCEPTANCE_SET": set_name,
        }
        command = [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "--confcutdir",
            str(probe.parents[2]),
            "--import-mode=importlib",
            "-o",
            "addopts=",
            "-q",
            str(probe),
        ]
        result = subprocess.run(
            command, cwd=code_dir, env=environment, capture_output=True, text=True, timeout=PROBE_TIMEOUT_S
        )
        output = result.stdout + result.stderr
        assert result.returncode != 0, (
            f"the probe check passed although its request broke the contract:\n{output}"
        )
        quoted = violation.split(": ", 1)[-1][:QUOTED_VIOLATION_CHARS]
        assert GUARD_MESSAGE in output and quoted in output, (
            f"the probe check did not fail with the contract violation in its message:\n{output[-2000:]}"
        )
