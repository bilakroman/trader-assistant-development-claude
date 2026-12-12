"""Credentials read from the files of the work secrets."""

from pathlib import Path

from owner_message.model import Credentials, CredentialsError

TOKEN_FILE = "telegram_bot_token"
CHAT_ID_FILE = "telegram_chat_id"


class SecretFiles:
    """The two files in one directory."""

    def __init__(self, directory: Path) -> None:
        """Read from ``directory``."""
        self._directory = directory

    def load(self) -> Credentials:
        """Read the token and the chat id."""
        return Credentials(token=self._read(TOKEN_FILE), chat_id=self._read(CHAT_ID_FILE))

    def _read(self, name: str) -> str:
        path = self._directory / name
        try:
            value = path.read_text(encoding="utf-8").strip()
        except OSError as error:
            raise CredentialsError(f"cannot read {path}: {error.strerror}") from None
        except UnicodeDecodeError:
            raise CredentialsError(f"{path} is not a text file") from None
        if not value:
            raise CredentialsError(f"{path} is empty")
        return value
