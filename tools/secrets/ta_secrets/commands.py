"""The two commands of the tool."""

from __future__ import annotations

from collections.abc import Callable

from ta_secrets.catalogue import (
    APP_ACCOUNT_FILE,
    PROMETHEUS_ADMIN_USER,
    PROMETHEUS_PASSWORD_FILE,
    PROMETHEUS_WEB_FILE,
    SecretCatalogue,
)
from ta_secrets.hashing import Argon2idHasher, BcryptHasher
from ta_secrets.store import SecretStore

MIN_PASSWORD_LENGTH = 12


class InvalidAccountInputError(Exception):
    """The user name or password entered for the application account is unusable."""


class GenerateSecrets:
    """Creates every missing secret file; never overwrites."""

    def __init__(self, store: SecretStore, catalogue: SecretCatalogue, hasher: BcryptHasher) -> None:
        self._store = store
        self._catalogue = catalogue
        self._hasher = hasher

    def execute(self) -> list[str]:
        """Names of the files created by this call."""
        created = [
            name
            for name in self._catalogue.random_secret_names()
            if self._store.create_random_if_missing(name)
        ]
        if not self._store.exists(PROMETHEUS_WEB_FILE):
            digest = self._hasher.hash(self._store.read(PROMETHEUS_PASSWORD_FILE))
            self._store.write(
                PROMETHEUS_WEB_FILE,
                f"basic_auth_users:\n  {PROMETHEUS_ADMIN_USER}: '{digest}'\n",
            )
            created.append(PROMETHEUS_WEB_FILE)
        return created


class SetAccountPassword:
    """Writes `app_account` as `<user>:<argon2id hash>` from values the caller read."""

    def __init__(self, store: SecretStore, hasher: Argon2idHasher) -> None:
        self._store = store
        self._hasher = hasher

    def execute(self, user_name: str, read_password: Callable[[], str]) -> None:
        """Hash the password returned by `read_password` (asked twice by the caller)."""
        if not user_name or ":" in user_name or user_name != user_name.strip():
            raise InvalidAccountInputError("user name must be non-empty, without ':' or surrounding blanks")
        password = read_password()
        if len(password) < MIN_PASSWORD_LENGTH:
            raise InvalidAccountInputError(f"password must have at least {MIN_PASSWORD_LENGTH} characters")
        self._store.write(APP_ACCOUNT_FILE, f"{user_name}:{self._hasher.hash(password)}\n")
