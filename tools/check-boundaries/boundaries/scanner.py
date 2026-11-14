"""Walks a service directory and applies the import rules to its source files."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

from boundaries.extractors import ImportExtractor, ServiceContext
from boundaries.model import SourceFile, Violation, strip_source_root
from boundaries.rules import ImportRule

SKIPPED_DIRECTORIES = frozenset(
    {"node_modules", "vendor", "dist", "build", ".venv", "venv", "__pycache__", ".git", "coverage"}
)


class ServiceScanner:
    """Checks every source file of one service against the rules."""

    def __init__(self, extractors: Sequence[ImportExtractor], rules: Sequence[ImportRule]) -> None:
        """Take the extractors (one per language) and the rules to apply."""
        self._extractors = extractors
        self._rules = rules

    def scan(self, service_root: Path) -> list[Violation]:
        """Return the violations of the service rooted at `service_root`."""
        context = ServiceContext(service_root)
        violations: list[Violation] = []
        for path in self._source_files(service_root):
            extractor = self._extractor_for(path)
            if extractor is None:
                continue
            violations.extend(self._check_file(service_root, path, extractor, context))
        return violations

    def _check_file(
        self, root: Path, path: Path, extractor: ImportExtractor, context: ServiceContext
    ) -> list[Violation]:
        relative = path.relative_to(root)
        source = SourceFile(path, strip_source_root(relative.parent.parts))
        rules = [rule for rule in self._rules if rule.applies_to(source)]
        if not rules:
            return []
        try:
            refs = extractor.extract(source, path.read_text(encoding="utf-8"), context)
        except SyntaxError as error:
            return [Violation(path, error.lineno or 1, f"cannot parse file: {error.msg}")]
        found = (rule.check(source, ref) for ref in refs for rule in rules)
        return [violation for violation in found if violation is not None]

    def _extractor_for(self, path: Path) -> ImportExtractor | None:
        for extractor in self._extractors:
            if path.suffix in extractor.suffixes:
                return extractor
        return None

    def _source_files(self, root: Path) -> Iterator[Path]:
        for path in sorted(root.rglob("*")):
            relative_parts = path.relative_to(root).parts
            if SKIPPED_DIRECTORIES.intersection(relative_parts[:-1]) or not path.is_file():
                continue
            yield path
