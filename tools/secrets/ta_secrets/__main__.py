"""Command line: `generate` or `set-password`, working on the directory in SECRETS_DIR."""

from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path

from ta_secrets.catalogue import SecretCatalogue
from ta_secrets.commands import GenerateSecrets, InvalidAccountInputError, SetAccountPassword
from ta_secrets.hashing import Argon2idHasher, BcryptHasher
from ta_secrets.store import SecretStore

DEFAULT_DIRECTORY = "/secrets"


class Terminal:
    """Reads answers from a terminal (hidden for passwords) or, without one, from standard input lines."""

    def ask(self, prompt: str) -> str:
        """A visible answer."""
        if sys.stdin.isatty():
            return input(prompt).strip()
        return sys.stdin.readline().rstrip("\n")

    def ask_hidden(self, prompt: str) -> str:
        """A hidden answer."""
        if sys.stdin.isatty():
            return getpass.getpass(prompt)
        return sys.stdin.readline().rstrip("\n")

    def ask_password_twice(self) -> str:
        """A password that was typed twice identically."""
        first = self.ask_hidden("Password: ")
        second = self.ask_hidden("Repeat password: ")
        if first != second:
            raise InvalidAccountInputError("the two passwords differ")
        return first


class Application:
    """Dispatches the command line."""

    def __init__(self, store: SecretStore, terminal: Terminal, display_directory: Path) -> None:
        """display_directory is the directory as the caller knows it: it names the files in messages."""
        self._store = store
        self._display_directory = display_directory
        self._terminal = terminal

    def run(self, arguments: list[str]) -> int:
        """Exit code of the command."""
        if arguments == ["generate"]:
            created = GenerateSecrets(self._store, SecretCatalogue(), BcryptHasher()).execute()
            print(f"created {len(created)} secret file(s)" + "".join(f"\n  {name}" for name in created))
            return 0
        if arguments == ["set-password"]:
            return self._set_password()
        if arguments == ["check"]:
            return self._check()
        print("usage: ta_secrets generate | set-password | check", file=sys.stderr)
        return 2

    def _check(self) -> int:
        missing = [name for name in SecretCatalogue().required_names() if not self._store.exists(name)]
        for name in missing:
            print(f"missing secret file {self._display_directory / name}", file=sys.stderr)
        if not missing:
            return 0
        print("run `make secrets` and `make set-password` first", file=sys.stderr)
        return 1

    def _set_password(self) -> int:
        user_name = self._terminal.ask("User name: ")
        try:
            SetAccountPassword(self._store, Argon2idHasher()).execute(
                user_name, self._terminal.ask_password_twice
            )
        except InvalidAccountInputError as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        print(f"account '{user_name}' written")
        return 0


if __name__ == "__main__":
    directory = Path(os.environ.get("SECRETS_DIR", DEFAULT_DIRECTORY))
    display_directory = Path(os.environ.get("SECRETS_DISPLAY_DIR", str(directory)))
    sys.exit(Application(SecretStore(directory), Terminal(), display_directory).run(sys.argv[1:]))
