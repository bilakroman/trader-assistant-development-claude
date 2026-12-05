"""Command line application: `python -m boundaries <services-dir-or-service-dir>...`."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from boundaries.extractors import (
    GoImportExtractor,
    ImportExtractor,
    PythonImportExtractor,
    TypeScriptImportExtractor,
)
from boundaries.rules import ApplicationInwardRule, DomainIsolationRule
from boundaries.scanner import ServiceScanner

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_USAGE = 2
SERVICE_MARKERS = ("go.mod", "pyproject.toml", "package.json", "composer.json", "README.md")


class Application:
    """Resolves the service roots from arguments, scans them and reports."""

    def __init__(self, out: TextIO, err: TextIO) -> None:
        """Take the streams to report to."""
        extractors: list[ImportExtractor] = [
            GoImportExtractor(),
            PythonImportExtractor(),
            TypeScriptImportExtractor(),
        ]
        self._scanner = ServiceScanner(extractors, [DomainIsolationRule(), ApplicationInwardRule()])
        self._out = out
        self._err = err

    def run(self, arguments: Sequence[str]) -> int:
        """Check the given paths; return the process exit code."""
        if not arguments:
            self._err.write("usage: python -m boundaries PATH...\n")
            return EXIT_USAGE
        roots = [root for argument in arguments for root in self._service_roots(Path(argument))]
        if not roots:
            self._out.write("check-boundaries: nothing to do (no services found)\n")
            return EXIT_OK
        violations = [v for root in roots for v in self._scanner.scan(root)]
        for violation in violations:
            self._out.write(f"{violation}\n")
        self._out.write(f"check-boundaries: {len(roots)} service(s), {len(violations)} violation(s)\n")
        return EXIT_VIOLATIONS if violations else EXIT_OK

    @staticmethod
    def _service_roots(path: Path) -> list[Path]:
        """Return the path itself if it is a service, otherwise its child directories."""
        if not path.is_dir():
            return []
        if any((path / marker).exists() for marker in SERVICE_MARKERS):
            return [path]
        return sorted(child for child in path.iterdir() if child.is_dir() and not child.name.startswith("."))
