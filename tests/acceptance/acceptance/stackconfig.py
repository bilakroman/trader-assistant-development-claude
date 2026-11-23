"""The configuration of the test stack that the orchestrator applied last (tests/acceptance/.run/stack.env)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_RATE = 5
DEFAULT_STRATEGY = "every-fifth-candle"
DEFAULT_INSTRUMENT = "EURUSD"


@dataclass(frozen=True)
class StackConfig:
    """Variables of the stack that differ from deploy/.env.example."""

    values: dict[str, str]

    @classmethod
    def read(cls, path: Path) -> StackConfig:
        """Parse KEY=VALUE lines; an absent file means the defaults."""
        values: dict[str, str] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if "=" in line and not line.startswith("#"):
                    key, value = line.split("=", 1)
                    values[key.strip()] = value.strip()
        return cls(values)

    @property
    def mode(self) -> str:
        """generator or replay."""
        return self.values.get("MARKET_DATA_MODE", "generator")

    @property
    def instrument(self) -> str:
        """The instrument of the stack."""
        return self.values.get("MARKET_INSTRUMENT", DEFAULT_INSTRUMENT)

    @property
    def rate(self) -> int:
        """Replay candles per second."""
        return int(self.values.get("REPLAY_CANDLES_PER_SECOND", str(DEFAULT_RATE)))

    @property
    def strategy(self) -> str:
        """The strategy of the stack."""
        return self.values.get("DEFAULT_STRATEGY_ID", DEFAULT_STRATEGY)

    @property
    def tick_seconds(self) -> float:
        """T of docs/acceptance-i3.md: the time of one replayed candle."""
        return 1.0 / self.rate if self.rate > 0 else 0.0
