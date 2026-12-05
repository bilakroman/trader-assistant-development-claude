"""Command line: `elements [--changed-from FILE|-] [--base REF] [--list FILE] [--format text|json|github]`."""

from __future__ import annotations

import argparse
import io
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from plan_elements.element_list import ElementListLoader
from plan_elements.errors import ChangedPathsError, ElementListError
from plan_elements.git import CommandRunner, GitPaths, StreamPaths
from plan_elements.plan import Plan
from plan_elements.render import GithubRenderer, JsonRenderer, PlanRenderer, TextRenderer

EXIT_OK = 0
EXIT_ERROR = 2
DEFAULT_BASE = "origin/main"
DEFAULT_LIST = Path(__file__).resolve().parent.parent / "elements.toml"
STDIN_MARKER = "-"
FORMATS = ("text", "json", "github")


class Application:
    """Reads the list and the changed paths and prints the plan; runs nothing."""

    def __init__(self, stdin: TextIO, out: TextIO, err: TextIO, runner: CommandRunner) -> None:
        """Take the streams and the runner of git commands."""
        self._stdin = stdin
        self._out = out
        self._err = err
        self._runner = runner

    def run(self, arguments: Sequence[str]) -> int:
        """Print the plan; return the process exit code."""
        options = self._parser().parse_args(arguments)
        renderers: dict[str, PlanRenderer] = {
            "text": TextRenderer(),
            "json": JsonRenderer(),
            "github": GithubRenderer(),
        }
        try:
            element_list = ElementListLoader().load(Path(options.list))
            paths = self._source(options).collect()
        except (ElementListError, ChangedPathsError, OSError) as error:
            self._err.write(f"elements: {error}\n")
            return EXIT_ERROR
        plan = Plan(element_list.vocabulary, tuple(element_list.assign(path) for path in paths))
        for line in renderers[options.format].render(plan):
            self._out.write(f"{line}\n")
        return EXIT_OK

    def _source(self, options: argparse.Namespace) -> StreamPaths | GitPaths:
        if options.changed_from is None:
            return GitPaths(self._runner, options.base)
        if options.changed_from == STDIN_MARKER:
            return StreamPaths(self._stdin)
        return StreamPaths(io.StringIO(Path(options.changed_from).read_text(encoding="utf-8")))

    @staticmethod
    def _parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(prog="elements", description="Plan the checks of a change.")
        parser.add_argument("--base", default=DEFAULT_BASE, help="git base reference (default %(default)s)")
        parser.add_argument("--changed-from", help="file with changed paths, one per line; - is stdin")
        parser.add_argument("--list", default=str(DEFAULT_LIST), help="the list of elements")
        parser.add_argument("--format", choices=FORMATS, default="text")
        return parser
