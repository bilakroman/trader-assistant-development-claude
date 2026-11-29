"""The throwaway account and the throwaway secrets of the test stack (never the owner's)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from acceptance.config import Settings

USERNAME_FILE = "username"
PASSWORD_FILE = "password"
SECRETS_DIR_VARIABLE = "SECRETS_DIR"


@dataclass(frozen=True)
class ThrowawayAccount:
    """The application account that run.sh created for this run with `make set-password`."""

    username: str
    password: str

    @classmethod
    def from_directory(cls, directory: Path) -> ThrowawayAccount:
        """Read the account written by the orchestrator."""
        return cls(
            (directory / USERNAME_FILE).read_text(encoding="utf-8").strip(),
            (directory / PASSWORD_FILE).read_text(encoding="utf-8").strip(),
        )

    @classmethod
    def from_environment(cls) -> ThrowawayAccount:
        """The account of the current run."""
        return cls.from_directory(Settings.from_environment().account_dir)

    @property
    def wrong_password(self) -> str:
        """A password that is certainly not the right one."""
        return f"not-{self.password}-wrong"


class SecretFiles:
    """Read access to the test stack's secret files; run.sh generated every one of them for this run."""

    def __init__(self, directory: Path) -> None:
        """Use directory as the secrets directory of the test stack."""
        self._directory = directory

    @classmethod
    def from_environment(cls) -> SecretFiles:
        """The secrets of the current run (SECRETS_DIR, set for the iteration 3 suite and for every set)."""
        return cls(Path(os.environ[SECRETS_DIR_VARIABLE]))

    def read(self, name: str) -> str:
        """Content of a secret file without its trailing newline."""
        return (self._directory / name).read_text(encoding="utf-8").strip()
