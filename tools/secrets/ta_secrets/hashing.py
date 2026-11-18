"""Password hashes: Argon2id for the application account, bcrypt for Prometheus."""

from __future__ import annotations

import bcrypt
from argon2 import PasswordHasher, Type

# OWASP minimum for Argon2id (docs/design.md, "Secrets").
ARGON2_MEMORY_KIB = 19 * 1024
ARGON2_TIME_COST = 2
ARGON2_PARALLELISM = 1


class Argon2idHasher:
    """Produces PHC strings of the form `$argon2id$...`."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher(
            time_cost=ARGON2_TIME_COST,
            memory_cost=ARGON2_MEMORY_KIB,
            parallelism=ARGON2_PARALLELISM,
            type=Type.ID,
        )

    def hash(self, password: str) -> str:
        """PHC string of the password."""
        return str(self._hasher.hash(password))


class BcryptHasher:
    """Produces bcrypt hashes in the form Prometheus' web configuration accepts."""

    def hash(self, password: str) -> str:
        """Bcrypt hash of the password."""
        return str(bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii"))
