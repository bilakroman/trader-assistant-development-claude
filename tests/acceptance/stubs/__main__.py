"""Start one stub: python -m stubs --role market-data|strategy-management|strategy-outcomes|gateway [--port
8080].

Environment: CONTRACTS_DIR (default /contracts), FIXTURE_DIR (default /fixtures), STUB_RECORD_DIR (where the
recorded requests are appended; unset: memory only), STUB_INSTRUMENT (default EURUSD), STUB_STRATEGY_ID and
STUB_STRATEGY_TIMEFRAME (the run a start creates; defaults of deploy/.env.example), STUB_ACCOUNT_DIR (the
account the stub gateway accepts; unset or missing files: any account), STUB_IDLE_TIMEOUT_SECONDS (default
7200).
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from aiohttp import web

from stubs.books import CandleBook, EventBook, RunBook, SessionBook
from stubs.openapi import ContractDocument
from stubs.recorder import RequestRecorder
from stubs.roles import GatewayRole, MarketDataRole, StrategyManagementRole, StrategyOutcomesRole, StubRole
from stubs.server import StubServer

ROLES = ("market-data", "strategy-management", "strategy-outcomes", "gateway")
DEFAULT_PORT = 8080
LISTEN_HOST = "0.0.0.0"  # noqa: S104 - the stub listens on its container network like the service it replaces


class StubFactory:
    """Builds the server of a role from the environment."""

    def __init__(self, environment: Mapping[str, str]) -> None:
        """Read the settings from environment."""
        self._contracts = Path(environment.get("CONTRACTS_DIR", "/contracts"))
        self._fixtures = Path(environment.get("FIXTURE_DIR", "/fixtures"))
        record_dir = environment.get("STUB_RECORD_DIR", "")
        self._record_dir = Path(record_dir) if record_dir else None
        self._instrument = environment.get("STUB_INSTRUMENT", "EURUSD")
        self._strategy_id = environment.get("STUB_STRATEGY_ID", "every-fifth-candle")
        self._timeframe = environment.get("STUB_STRATEGY_TIMEFRAME", "M5")
        self._account_dir = Path(environment.get("STUB_ACCOUNT_DIR", "/run-data/account"))
        self._idle_timeout = int(environment.get("STUB_IDLE_TIMEOUT_SECONDS", "7200"))

    def server(self, role_name: str) -> StubServer:
        """The server of role_name."""
        contract = ContractDocument(
            self._contracts / "openapi" / f"{role_name}.openapi.yaml", self._contracts / "schemas"
        )
        return StubServer(self._role(role_name), contract, RequestRecorder(role_name, self._record_dir))

    def _role(self, role_name: str) -> StubRole:
        if role_name == "market-data":
            return MarketDataRole(CandleBook(self._fixtures, self._instrument))
        if role_name == "strategy-management":
            return StrategyManagementRole(RunBook(self._instrument, self._strategy_id, self._timeframe))
        if role_name == "strategy-outcomes":
            return StrategyOutcomesRole(EventBook(self._fixtures, self._instrument))
        return GatewayRole(
            SessionBook(self._account_dir, self._idle_timeout),
            CandleBook(self._fixtures, self._instrument),
            RunBook(self._instrument, self._strategy_id, self._timeframe),
            EventBook(self._fixtures, self._instrument),
        )


class StubCli:
    """Command line of the stub program."""

    def run(self, arguments: Sequence[str]) -> int:
        """Serve until SIGTERM or SIGINT (aiohttp stops gracefully)."""
        parser = argparse.ArgumentParser(prog="stubs")
        parser.add_argument("--role", required=True, choices=ROLES)
        parser.add_argument("--port", type=int, default=DEFAULT_PORT)
        options = parser.parse_args(arguments)
        server = StubFactory(os.environ).server(options.role)
        web.run_app(server.application(), host=LISTEN_HOST, port=options.port, print=None, access_log=None)
        return 0


if __name__ == "__main__":
    raise SystemExit(StubCli().run(sys.argv[1:]))
