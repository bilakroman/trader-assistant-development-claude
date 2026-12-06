"""NC-I4-03: `make acceptance-set SET=unknown` exits non-zero with the known sets and starts nothing."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

KNOWN = "market-data strategy-execution strategy-management strategy-outcomes gateway web system"
DOCKER_STAND_IN = '#!/bin/sh\necho "$@" >> "$DOCKER_CALLS"\n'


@pytest.mark.kind("tool")
def test_NC_I4_03_unknown_set_starts_nothing(suite_dir: Path, tmp_path: Path) -> None:
    """The runner refuses an unknown set before it calls Docker (a stand-in records every call)."""
    calls = tmp_path / "docker-calls.txt"
    stand_in = tmp_path / "bin" / "docker"
    stand_in.parent.mkdir()
    stand_in.write_text(DOCKER_STAND_IN, encoding="utf-8")
    stand_in.chmod(0o755)
    environment = {
        **os.environ,
        "PATH": f"{stand_in.parent}:{os.environ['PATH']}",
        "DOCKER_CALLS": str(calls),
    }
    for name in ("unknown", ""):
        result = subprocess.run(
            ["bash", str(suite_dir / "run-set.sh"), name], env=environment, capture_output=True, text=True
        )
        assert result.returncode != 0, result.stdout + result.stderr
        assert f"known sets: {KNOWN}" in result.stderr, result.stderr
    assert not calls.exists(), f"docker was called: {calls.read_text(encoding='utf-8')}"
    assert not (suite_dir / ".runs" / "unknown").exists()
