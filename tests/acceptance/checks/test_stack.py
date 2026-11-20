"""Iteration 1 check AC-I1-07 that still applies in iteration 2 (AC-I2-17)."""

from __future__ import annotations

from acceptance.contracts import ValidationLedger
from acceptance.hostfacts import HostFacts

EXPECTED_VALIDATED_SOURCES = (
    "kafka:market.candles.v1",
    "kafka:strategy.events.v1",
    "ws:browser-received",
    "ws:browser-sent",
    "rest:browser",
    "rest:web",
)


def test_AC_I1_07(host_facts: HostFacts, ledger: ValidationLedger) -> None:
    """Every Kafka message, WebSocket frame and REST response observed validated; validate.py exits 0."""
    contracts = host_facts.operation("contracts")
    assert contracts.exit_code == 0, f"make contracts exited with {contracts.exit_code}"
    summary = ledger.summary()
    assert not summary.invalid, f"{len(summary.invalid)} invalid payloads, first: {summary.invalid[0]}"
    for source in EXPECTED_VALIDATED_SOURCES:
        observed = sum(count for name, count in summary.valid_by_source.items() if name.startswith(source))
        assert observed > 0, f"no validated payloads from {source}: {dict(summary.valid_by_source)}"
