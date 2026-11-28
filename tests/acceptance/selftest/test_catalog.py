"""AC-I4-06: the catalog self-check finds a missing id, an unknown id in a test, and a stale Tests column."""

from __future__ import annotations

import shutil
from pathlib import Path

from acceptance.setcatalog import AcceptanceIds, CatalogCheck, CatalogCli, CatalogFile, CheckTestScan

DOCUMENTS = ("acceptance.md", "acceptance-i3.md", "acceptance-i4.md", "design-i4.md")


def test_AC_I4_06_catalog_is_complete(suite_dir: Path, docs_dir: Path) -> None:
    """CATALOG.md lists every id of the acceptance documents with its set and tests or gate step."""
    problems = CatalogCli(suite_dir, docs_dir).check().problems()
    assert problems == [], "\n".join(problems)


def test_AC_I4_06_missing_id_fails(suite_dir: Path, docs_dir: Path, tmp_path: Path) -> None:
    """A temporary copy of the catalog with one id removed fails the self-check."""
    copy = tmp_path / "CATALOG.md"
    lines = (suite_dir / "CATALOG.md").read_text(encoding="utf-8").splitlines()
    copy.write_text(
        "\n".join(line for line in lines if not line.startswith("| NC-I2-05 |")) + "\n", encoding="utf-8"
    )
    check = CatalogCheck(
        AcceptanceIds.of(docs_dir / name for name in DOCUMENTS),
        CatalogFile(copy),
        CheckTestScan(suite_dir, ("sets", "selftest")),
    )
    assert "id NC-I2-05 has no row in CATALOG.md" in check.problems()


def test_AC_I4_06_test_with_unknown_id_fails(suite_dir: Path, docs_dir: Path, tmp_path: Path) -> None:
    """A test that names an id the documents do not have fails the self-check."""
    shutil.copytree(suite_dir / "sets", tmp_path / "sets")
    (tmp_path / "sets" / "web" / "test_unknown.py").write_text(
        "def test_AC_I9_99_unknown() -> None:\n    pass\n"
    )
    check = CatalogCheck(
        AcceptanceIds.of(docs_dir / name for name in DOCUMENTS),
        CatalogFile(suite_dir / "CATALOG.md"),
        CheckTestScan(tmp_path, ("sets",)),
    )
    problems = check.problems()
    assert any("names the unknown id AC-I9-99" in problem for problem in problems), problems


def test_AC_I4_06_not_moved_marker_is_refused(suite_dir: Path, docs_dir: Path, tmp_path: Path) -> None:
    """The iteration 3 suite is gone: a row marked `not moved yet` fails the self-check."""
    copy = tmp_path / "CATALOG.md"
    lines = (suite_dir / "CATALOG.md").read_text(encoding="utf-8").splitlines()
    copy.write_text(
        "\n".join(
            line.replace(" | owner, manual |", " | not moved yet |", 1)
            if line.startswith("| AC-I3-17 |")
            else line
            for line in lines
        )
        + "\n",
        encoding="utf-8",
    )
    check = CatalogCheck(
        AcceptanceIds.of(docs_dir / name for name in DOCUMENTS),
        CatalogFile(copy),
        CheckTestScan(suite_dir, ("sets", "selftest")),
    )
    assert "AC-I3-17: marked 'not moved yet' but the iteration 3 suite is gone" in check.problems()
