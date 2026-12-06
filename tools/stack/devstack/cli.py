"""Command line of tools/stack/dev-stack: `ports`, `preflight` and `services` (see tools/stack/README.md)."""

import argparse
import json
import sys
from pathlib import Path
from typing import TextIO

from devstack.ports import HostPort, PortPlan, PortPlanError
from devstack.preflight import ComposeSelection, MemInfo, MemoryBudget, PreflightError

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_MEMORY = 3
PROC_MEMINFO = Path("/proc/meminfo")
APP_ACCOUNT_FILE = "app_account"


class Application:
    """Parse the arguments and run one command; each result is an exit code and lines on stdout or stderr."""

    def __init__(self, stdin: TextIO, stdout: TextIO, stderr: TextIO, meminfo: Path) -> None:
        """Take the streams and the meminfo file, so that tests can replace them."""
        self._stdin = stdin
        self._stdout = stdout
        self._stderr = stderr
        self._meminfo = meminfo

    @classmethod
    def for_host(cls) -> "Application":
        """Build the application on the process streams and /proc/meminfo."""
        return cls(sys.stdin, sys.stdout, sys.stderr, PROC_MEMINFO)

    def run(self, arguments: list[str]) -> int:
        """Run the command the arguments name."""
        options = self._parser().parse_args(arguments)
        try:
            if options.command == "ports":
                return self._ports(options)
            if options.command == "services":
                return self._services()
            return self._preflight(options)
        except (PortPlanError, PreflightError, OSError, json.JSONDecodeError) as error:
            print(f"dev-stack: {error}", file=self._stderr)
            return EXIT_ERROR

    @staticmethod
    def _parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(prog="dev-stack")
        commands = parser.add_subparsers(dest="command", required=True)
        ports = commands.add_parser("ports", help="print NAME=PORT of the dev project")
        ports.add_argument("--offset", type=int, required=True)
        ports.add_argument("--test-offset", type=int, required=True)
        ports.add_argument("entries", nargs="+", metavar="NAME:PORT")
        preflight = commands.add_parser(
            "preflight", help="memory and secrets of a compose config read from stdin"
        )
        preflight.add_argument("--margin-mib", type=int, required=True)
        preflight.add_argument("--force", action="store_true")
        commands.add_parser(
            "services", help="the service names of a compose config read from stdin, one per line"
        )
        return parser

    def _ports(self, options: argparse.Namespace) -> int:
        entries = [HostPort.parse(entry) for entry in options.entries]
        plan = PortPlan(entries, options.offset, options.test_offset)
        print(" ".join(plan.assignments()), file=self._stdout)
        return EXIT_OK

    def _services(self) -> int:
        selection = ComposeSelection.from_config(json.load(self._stdin))
        for name in selection.names():
            print(name, file=self._stdout)
        return EXIT_OK

    def _preflight(self, options: argparse.Namespace) -> int:
        selection = ComposeSelection.from_config(json.load(self._stdin))
        memory = MemInfo.parse(self._meminfo.read_text(encoding="utf-8"))
        budget = MemoryBudget(options.margin_mib)
        print(f"dev-up: services: {', '.join(selection.names())}", file=self._stdout)
        print(
            f"dev-up: sum of the memory limits {selection.memory_limit_mib()} MiB; "
            f"MemAvailable {memory.available_mib()} MiB; margin {budget.margin_mib()} MiB",
            file=self._stdout,
        )
        self._stdout.flush()
        if not budget.fits(selection, memory):
            return self._over_budget(options.force)
        return self._secrets(selection)

    def _over_budget(self, force: bool) -> int:
        message = "dev-up: the sum exceeds MemAvailable minus the margin"
        if not force:
            print(f"{message}: not started (FORCE=1 starts anyway)", file=self._stderr)
            return EXIT_MEMORY
        print(f"{message}: starting anyway (FORCE=1)", file=self._stderr)
        return EXIT_OK

    def _secrets(self, selection: ComposeSelection) -> int:
        missing = selection.missing_secret_files()
        if not missing:
            return EXIT_OK
        print(f"dev-up: missing secret files: {', '.join(str(file) for file in missing)}", file=self._stderr)
        if any(file.name == APP_ACCOUNT_FILE for file in missing):
            print("dev-up: set the application account first: make dev-set-password", file=self._stderr)
        return EXIT_ERROR
