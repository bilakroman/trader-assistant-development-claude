"""A path given on its own is one service when it carries a service marker file."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from boundaries.cli import SERVICE_MARKERS, Application


@pytest.mark.parametrize("marker", SERVICE_MARKERS)
def test_directory_with_marker_is_one_service(tmp_path: Path, marker: str) -> None:
    """Arrange a directory with sub-directories and one marker; act; expect exactly one service."""
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / marker).write_text("")
    out = io.StringIO()

    Application(out, io.StringIO()).run([str(tmp_path)])

    assert "1 service(s), 0 violation(s)" in out.getvalue()


def test_composer_manifest_marks_a_php_service() -> None:
    """The PHP service strategy-management is recognised by composer.json."""
    assert "composer.json" in SERVICE_MARKERS
