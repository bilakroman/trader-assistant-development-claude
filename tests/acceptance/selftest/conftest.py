"""Fixtures of the selftest: suite directory, documents, selection policy (no Docker, no stack)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from acceptance.selection import SelectionPolicy

SUITE_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def suite_dir() -> Path:
    """tests/acceptance."""
    return SUITE_DIR


@pytest.fixture(scope="session")
def docs_dir() -> Path:
    """The protected documents (DOCS_DIR, default: docs/ of the repository)."""
    return Path(os.environ.get("DOCS_DIR", str(SUITE_DIR.parents[1] / "docs")))


@pytest.fixture(scope="session")
def policy(suite_dir: Path) -> SelectionPolicy:
    """The list of project elements."""
    return SelectionPolicy.from_file(suite_dir.parents[1] / "tools" / "elements" / "elements.toml")
