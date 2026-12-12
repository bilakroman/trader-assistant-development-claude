"""Command line of tools/stack/dev-stack: ports, preflight, services, restart, registry (see README.md)."""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import TextIO

from devstack.ports import HostPort, PortPlan, PortPlanError
from devstack.preflight import DEV_LOG_DRIVER, ComposeSelection, MemInfo, MemoryBudget, PreflightError
from devstack.registry import (
    ProcfsProbe,
    Registry,
    RegistryError,
    ServiceBusyError,
    SystemClock,
)
from devstack.restart import RestartPlan

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_MEMORY = 3
EXIT_BUSY = 4
AGENT_PROCESS_NAMES = ("claude",)
PROC_MEMINFO = Path("/proc/meminfo")
APP_ACCOUNT_FILE = "app_account"


class Application:
    """Parse the arguments and run one command; each result is an exit code and lines on stdout or stderr."""

    def __init__(
        self,
        stdin: TextIO,
        stdout: TextIO,
        stderr: TextIO,
        meminfo: Path,
        registry: Registry,
        probe: ProcfsProbe,
    ) -> None:
        """Take the streams, the meminfo file, the registry and the probe, so that tests can replace them."""
        self._stdin = stdin
        self._stdout = stdout
        self._stderr = stderr
        self._meminfo = meminfo
        self._registry = registry
        self._probe = probe

    @classmethod
    def for_host(cls) -> "Application":
        """Build the application on the process streams, /proc and the registry directory of the host."""
        probe = ProcfsProbe()
        registry = Registry(cls.registry_directory(dict(os.environ)), probe, SystemClock())
        return cls(sys.stdin, sys.stdout, sys.stderr, PROC_MEMINFO, registry, probe)

    @staticmethod
    def registry_directory(environment: dict[str, str]) -> Path:
        """DEV_REGISTRY_DIR, else $XDG_STATE_HOME/ta-dev, else ~/.local/state/ta-dev (outside git)."""
        if environment.get("DEV_REGISTRY_DIR"):
            return Path(environment["DEV_REGISTRY_DIR"])
        state = environment.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
        return Path(state) / "ta-dev"

    def run(self, arguments: list[str]) -> int:
        """Run the command the arguments name."""
        options = self._parser().parse_args(arguments)
        try:
            if options.command == "ports":
                return self._ports(options)
            if options.command == "services":
                return self._services()
            if options.command == "registry":
                return self._registry_command(options)
            if options.command == "restart":
                return self._restart(options)
            return self._preflight(options)
        except (PortPlanError, PreflightError, RegistryError, OSError, json.JSONDecodeError) as error:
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
        preflight.add_argument(
            "--running", default="", help="the running services, separated by white space: not counted"
        )
        restart = commands.add_parser("restart", help="the named services that dev-up recreates, on one line")
        restart.add_argument(
            "--existing", required=True, help="the services that have a container, separated by white space"
        )
        restart.add_argument("services", nargs="*", metavar="SERVICE", help="the services named by SERVICES=")
        commands.add_parser(
            "services", help="the service names of a compose config read from stdin, one per line"
        )
        registry = commands.add_parser("registry", help="the users of the dev stack (agent, service, time)")
        actions = registry.add_subparsers(dest="action", required=True)
        claim = actions.add_parser(
            "claim", help="take the application services among SERVICE... for an agent"
        )
        claim.add_argument("--agent", required=True)
        claim.add_argument(
            "--pid", type=int, help="the process of the agent; default: its nearest 'claude' ancestor"
        )
        claim.add_argument("services", nargs="+", metavar="SERVICE")
        release = actions.add_parser("release", help="remove the entries of an agent")
        release.add_argument("--agent", required=True)
        others = actions.add_parser(
            "others", help="exit 4 and list them when agents other than --agent hold services"
        )
        others.add_argument("--agent", required=True)
        actions.add_parser("status", help="remove the entries of ended agents, list the others")
        actions.add_parser(
            "empty", help="remove the entries of ended agents; exit 0 when none is left, else 1"
        )
        actions.add_parser("clear", help="remove every entry (the stack is down)")
        return parser

    def _registry_command(self, options: argparse.Namespace) -> int:
        action = options.action
        if action == "claim":
            return self._claim(options)
        if action == "release":
            self._registry.release(options.agent)
            return EXIT_OK
        if action == "clear":
            self._registry.clear()
            return EXIT_OK
        if action == "others":
            return self._others(options.agent)
        removed = self._registry.prune()
        for entry in removed:
            print(
                f"dev registry: removed the entry of ended agent '{entry.agent}' ({entry.service})",
                file=self._stderr,
            )
        entries = self._registry.entries()
        if action == "empty":
            return EXIT_ERROR if entries else EXIT_OK
        self._print_entries()
        return EXIT_OK

    def _print_entries(self) -> None:
        entries = self._registry.entries()
        print("dev registry: agent, service, since, pid", file=self._stdout)
        for entry in entries:
            print(
                f"dev registry: {entry.agent}, {entry.service}, {entry.since}, {entry.pid}", file=self._stdout
            )
        if not entries:
            print("dev registry: no agent holds a service", file=self._stdout)

    def _claim(self, options: argparse.Namespace) -> int:
        pid = options.pid or self._probe.agent_ancestor(os.getpid(), AGENT_PROCESS_NAMES)
        if pid is None:
            raise RegistryError(
                "the process of the agent is unknown: set AGENT_PID=<pid of the agent's process>"
            )
        try:
            self._registry.claim(options.agent, pid, options.services)
        except ServiceBusyError as error:
            print(f"dev registry: {error}", file=self._stderr)
            return EXIT_BUSY
        return EXIT_OK

    def _others(self, agent: str) -> int:
        entries = self._registry.held_by_others(agent)
        for entry in entries:
            print(
                f"dev registry: held by agent '{entry.agent}': {entry.service} (pid {entry.pid})",
                file=self._stderr,
            )
        return EXIT_BUSY if entries else EXIT_OK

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

    def _restart(self, options: argparse.Namespace) -> int:
        plan = RestartPlan(options.existing.split())
        print(" ".join(plan.recreated(options.services)), file=self._stdout)
        return EXIT_OK

    def _preflight(self, options: argparse.Namespace) -> int:
        selection = ComposeSelection.from_config(json.load(self._stdin))
        memory = MemInfo.parse(self._meminfo.read_text(encoding="utf-8"))
        budget = MemoryBudget(options.margin_mib)
        print(f"dev-up: services: {', '.join(selection.names())}", file=self._stdout)
        running = sorted(set(options.running.split()) & set(selection.names()))
        if running:
            print(f"dev-up: already running, not counted: {', '.join(running)}", file=self._stdout)
        requested = selection.without(running)
        print(
            f"dev-up: sum of the memory limits {requested.memory_limit_mib()} MiB; "
            f"MemAvailable {memory.available_mib()} MiB; margin {budget.margin_mib()} MiB",
            file=self._stdout,
        )
        self._stdout.flush()
        if not budget.fits(requested, memory):
            return self._over_budget(options.force)
        return self._secrets(selection) or self._log_driver(selection)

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

    def _log_driver(self, selection: ComposeSelection) -> int:
        wrong = selection.services_without_log_driver(DEV_LOG_DRIVER)
        if not wrong:
            return EXIT_OK
        print(
            f"dev-up: log driver of {', '.join(wrong)} is not '{DEV_LOG_DRIVER}' "
            "(add the service to deploy/compose.dev.yaml: without a gelf listener docker logs loses lines)",
            file=self._stderr,
        )
        return EXIT_ERROR
