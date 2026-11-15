"""One passing and one failing fixture service per language, scanned end to end."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from boundaries.cli import EXIT_OK, EXIT_VIOLATIONS, Application
from boundaries.extractors import (
    GoImportExtractor,
    PythonImportExtractor,
    TypeScriptImportExtractor,
)
from boundaries.rules import ApplicationInwardRule, DomainIsolationRule
from boundaries.scanner import ServiceScanner

FIXTURES = Path(__file__).parent / "fixtures"
LANGUAGES = ["go", "python", "typescript"]

EXPECTED_FAILURES: dict[str, set[tuple[str, int]]] = {
    "go": {
        ("internal/domain/candle.go", 5),
        ("internal/domain/candle.go", 6),
        ("internal/application/usecase.go", 3),
    },
    "python": {
        ("shop/domain/candle.py", 5),
        ("shop/domain/candle.py", 6),
        ("shop/domain/candle.py", 7),
        ("shop/domain/candle.py", 8),
        ("shop/application/usecase.py", 3),
        ("shop/application/usecase.py", 4),
    },
    "typescript": {
        ("src/domain/candle.ts", 2),
        ("src/domain/candle.ts", 3),
        ("src/domain/candle.ts", 5),
        ("src/application/usecase.ts", 1),
        ("src/application/usecase.ts", 2),
    },
}


@pytest.fixture
def scanner() -> ServiceScanner:
    """Scanner wired like the command line application."""
    return ServiceScanner(
        [GoImportExtractor(), PythonImportExtractor(), TypeScriptImportExtractor()],
        [DomainIsolationRule(), ApplicationInwardRule()],
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_passing_fixture_has_no_violations(scanner: ServiceScanner, language: str) -> None:
    root = FIXTURES / language / "pass"

    violations = scanner.scan(root)

    assert violations == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_failing_fixture_reports_exactly_the_forbidden_imports(
    scanner: ServiceScanner, language: str
) -> None:
    root = FIXTURES / language / "fail"

    violations = scanner.scan(root)

    found = {(str(v.path.relative_to(root)), v.line) for v in violations}
    assert found == EXPECTED_FAILURES[language]


@pytest.mark.parametrize("language", LANGUAGES)
def test_command_line_exit_codes(language: str, capsys: pytest.CaptureFixture[str]) -> None:

    out, err = io.StringIO(), io.StringIO()
    app = Application(out, err)

    passing = app.run([str(FIXTURES / language / "pass")])
    failing = app.run([str(FIXTURES / language / "fail")])

    assert (passing, failing) == (EXIT_OK, EXIT_VIOLATIONS)
    assert "violation(s)" in out.getvalue()
    assert capsys.readouterr().out == ""
