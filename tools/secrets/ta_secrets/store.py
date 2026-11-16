"""Reads and writes secret files in one directory."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

RANDOM_BYTES = 32
# Containers run as other users, so the files are world-readable; the directory is 0700 and
# only the Docker daemon, which runs as root, reaches them.
FILE_MODE = 0o644


class SecretStore:
    """A directory of secret files."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def exists(self, name: str) -> bool:
        """Whether the file is present."""
        return (self._directory / name).is_file()

    def read(self, name: str) -> str:
        """Content of a file without surrounding whitespace."""
        return (self._directory / name).read_text(encoding="utf-8").strip()

    def write(self, name: str, content: str) -> None:
        """Create or replace a file, never leaving a partial file behind."""
        target = self._directory / name
        temporary = self._directory / f".{name}.tmp"
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(content)
        temporary.chmod(FILE_MODE)
        temporary.replace(target)

    def create_random_if_missing(self, name: str) -> bool:
        """Write a URL-safe random value unless the file exists; True when it was created."""
        if self.exists(name):
            return False
        self.write(name, secrets.token_urlsafe(RANDOM_BYTES))
        return True
