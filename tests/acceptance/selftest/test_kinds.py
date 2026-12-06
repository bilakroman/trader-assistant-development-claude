"""AC-I6-14, NC-I6-05: every test and every row of CATALOG.md has a kind of the list; the self-check prints
the counts per kind and names a test without a marker, a row without a kind and a kind outside the list."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from acceptance.kinds import KINDS, KindMarkerReader, KindScan
from acceptance.setcatalog import CatalogCli, CheckTestScan

COUNT_LINE = re.compile(r"^catalog: kind (\w+): (\d+) tests, (\d+) rows$", re.MULTILINE)
KIND_COLUMN = 3
UNMARKED_TEST = "def test_without_kind() -> None:\n    pass\n"


def _copy_suite(suite_dir: Path, target: Path) -> None:
    for directory in CatalogCli.TEST_DIRECTORIES:
        shutil.copytree(
            suite_dir / directory, target / directory, ignore=shutil.ignore_patterns("__pycache__")
        )
    shutil.copy(suite_dir / "CATALOG.md", target / "CATALOG.md")


def _set_kind(catalog: Path, check_id: str, kind: str) -> None:
    lines = catalog.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        if line.startswith(f"| {check_id} |"):
            cells = line.strip().strip("|").split(" | ")
            cells[KIND_COLUMN] = kind
            lines[index] = "| " + " | ".join(cell.strip() for cell in cells) + " |"
    catalog.write_text("\n".join(lines) + "\n", encoding="utf-8")


@pytest.mark.kind("tool")
def test_AC_I6_14_real_files_pass_and_the_counts_per_kind_are_printed(
    suite_dir: Path, docs_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The real tests and CATALOG.md pass; one count line per kind, the test counts add up to every test."""
    code = CatalogCli(suite_dir, docs_dir).run(["check"])
    output = capsys.readouterr().out
    counts = {kind: int(tests) for kind, tests, _ in COUNT_LINE.findall(output)}
    scan = KindScan(suite_dir, CatalogCli.TEST_DIRECTORIES, KindMarkerReader())
    assert code == 0, output
    assert list(counts) == list(KINDS), output
    assert sum(counts.values()) == len(scan.by_test) > 0, output


@pytest.mark.kind("tool")
def test_AC_I6_14_marker_reader_reads_the_source_only() -> None:
    """One literal marker gives the kind; none, two, a variable or another decorator are told apart."""
    source = (
        "import pytest\n"
        '@pytest.mark.kind("behaviour")\n'
        "def test_one() -> None: ...\n"
        "@pytest.mark.usefixtures('x')\n"
        "def test_none() -> None: ...\n"
        '@pytest.mark.kind("prod")\n@pytest.mark.kind("tool")\n'
        "def test_two() -> None: ...\n"
        "KIND = 'tool'\n@pytest.mark.kind(KIND)\n"
        "def test_variable() -> None: ...\n"
        '@pytest.mark.kind("tool")\n'
        "def helper() -> None: ...\n"
    )
    found = KindMarkerReader().read(source)
    assert found == {
        "test_one": ("behaviour",),
        "test_none": (),
        "test_two": ("prod", "tool"),
        "test_variable": ("",),
    }


@pytest.mark.kind("tool")
def test_AC_I6_14_kind_of_a_row_with_tests_of_several_kinds(tmp_path: Path) -> None:
    """A row whose tests have several kinds shows each kind with the places of its tests."""
    for place, kind in (("web", "behaviour"), ("gateway", "behaviour"), ("system", "prod")):
        (tmp_path / "sets" / place).mkdir(parents=True)
        (tmp_path / "sets" / place / "test_x.py").write_text(
            f'import pytest\n@pytest.mark.kind("{kind}")\ndef test_AC_I2_03_x() -> None: ...\n',
            encoding="utf-8",
        )
    scan = CheckTestScan(tmp_path, ("sets",))
    assert scan.kind_cell("AC-I2-03") == "behaviour: gateway, web<br>prod: system"


@pytest.mark.kind("tool")
def test_NC_I6_05_copy_with_three_defects_fails_and_names_them(
    suite_dir: Path, docs_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A test without a marker, a row without a kind and a row of the kind `other`: exit 1, each named."""
    _copy_suite(suite_dir, tmp_path)
    (tmp_path / "sets" / "web" / "test_without_kind.py").write_text(UNMARKED_TEST, encoding="utf-8")
    _set_kind(tmp_path / "CATALOG.md", "AC-I2-18", "")
    _set_kind(tmp_path / "CATALOG.md", "AC-I3-17", "other")
    code = CatalogCli(tmp_path, docs_dir).run(["check"])
    output = capsys.readouterr().out
    assert code == 1, output
    assert "catalog: test sets/web/test_without_kind.py::test_without_kind has no kind marker" in output, (
        output
    )
    assert "catalog: AC-I2-18: the row has no kind" in output, output
    assert "catalog: AC-I3-17: the kind 'other' is not one of" in output, output


@pytest.mark.kind("tool")
def test_NC_I6_05_test_of_another_kind_and_a_contradicting_row_fail(
    suite_dir: Path, docs_dir: Path, tmp_path: Path
) -> None:
    """A test marked `other` and a hand-written Kind that differs from the kinds of the row's tests fail."""
    _copy_suite(suite_dir, tmp_path)
    (tmp_path / "sets" / "web" / "test_other_kind.py").write_text(
        'import pytest\n@pytest.mark.kind("other")\ndef test_other_kind() -> None: ...\n', encoding="utf-8"
    )
    _set_kind(tmp_path / "CATALOG.md", "AC-I1-02", "prod")
    problems = CatalogCli(tmp_path, docs_dir).check().problems()
    assert any("test_other_kind has the kind 'other'" in problem for problem in problems), problems
    assert any(
        problem.startswith("AC-I1-02: the Kind 'prod' differs from the kinds of its tests 'behaviour'")
        for problem in problems
    ), problems
