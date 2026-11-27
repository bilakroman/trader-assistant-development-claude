"""Settings of a set run (tests/acceptance/run-set.sh), from the environment of the acceptance container."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

MS_PER_S = 1000.0
FORCE_FAIL_ON = "1"


@dataclass(frozen=True)
class SetSettings:
    """What the checks of one set need to know about their run."""

    set_name: str
    run_dir: Path
    contracts_dir: Path
    secrets_dir: Path
    fixture_dir: Path
    kafka_bootstrap: str
    candle_interval_ms: int
    force_fail: bool
    stub_urls: Mapping[str, str]

    @classmethod
    def from_environment(cls, environment: Mapping[str, str] | None = None) -> SetSettings:
        """Read the settings; a missing variable is an error of the run, not of a check."""
        env = os.environ if environment is None else environment
        return cls(
            set_name=env["ACCEPTANCE_SET"],
            run_dir=Path(env["ACCEPTANCE_RUN_DIR"]),
            contracts_dir=Path(env.get("CONTRACTS_DIR", "/contracts")),
            secrets_dir=Path(env.get("SECRETS_DIR", "/run-data/secrets")),
            fixture_dir=Path(env.get("FIXTURE_DIR", "/fixtures")),
            kafka_bootstrap=env.get("KAFKA_BOOTSTRAP", "kafka:9092"),
            candle_interval_ms=int(env.get("SET_CANDLE_INTERVAL_MS", "2000")),
            force_fail=env.get("ACCEPTANCE_FORCE_FAIL", "0") == FORCE_FAIL_ON,
            stub_urls=cls._stub_urls(env.get("SET_STUB_URLS", "")),
        )

    @property
    def candle_interval_s(self) -> float:
        """T of the acceptance documents in seconds."""
        return self.candle_interval_ms / MS_PER_S

    @property
    def data_dir(self) -> Path:
        """Observations and the validation ledger of the run."""
        return self.run_dir / "data"

    @property
    def facts_dir(self) -> Path:
        """Facts the runner collected on the host."""
        return self.run_dir / "facts"

    @property
    def bridge_dir(self) -> Path:
        """Request and done files of the host bridge."""
        return self.run_dir / "bridge"

    @staticmethod
    def _stub_urls(text: str) -> dict[str, str]:
        """`role=url,role=url` -> {role: url}."""
        pairs = (item.split("=", 1) for item in text.split(",") if "=" in item)
        return {role.strip(): url.strip() for role, url in pairs}
