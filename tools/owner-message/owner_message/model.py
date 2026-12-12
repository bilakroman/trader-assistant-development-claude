"""The message, the credentials of the bot and the errors of the tool."""

import re
from dataclasses import dataclass, field
from enum import Enum

MAX_MESSAGE_CHARS = 4096
"""Limit of the Bot API for the text of one message."""

_TOKEN = re.compile(r"[A-Za-z0-9:_-]+")
_CHAT_ID = re.compile(r"-?[0-9]+|@[A-Za-z0-9_]+")


class OwnerMessageError(Exception):
    """A failure of the tool; its text never holds the token or the chat id."""


class RefusedInputError(OwnerMessageError):
    """The label or the text is not acceptable; nothing was sent."""


class CredentialsError(OwnerMessageError):
    """The token or the chat id cannot be used; nothing was sent."""


class SendError(OwnerMessageError):
    """The message was not accepted by the Bot API."""


class Label(Enum):
    """Why the owner is needed (AGENTS.md, "Telling the owner")."""

    DECISION = "Решение"
    INTERRUPTION = "Прерывание"
    PAUSE = "Пауза"


@dataclass(frozen=True)
class Message:
    """A labelled message."""

    label: Label
    text: str

    def __post_init__(self) -> None:
        """Refuse a text that is empty, not UTF-8 or too long."""
        if not self.text.strip():
            raise RefusedInputError("the text is empty")
        try:
            self.text.encode("utf-8")
        except UnicodeEncodeError:
            raise RefusedInputError("the text is not valid UTF-8") from None
        if len(self.rendered()) > MAX_MESSAGE_CHARS:
            raise RefusedInputError(f"the message is longer than {MAX_MESSAGE_CHARS} characters")

    @classmethod
    def parse(cls, label: str, text: str) -> "Message":
        """Build a message from the raw label and text."""
        try:
            parsed = Label(label)
        except ValueError:
            allowed = ", ".join(item.value for item in Label)
            raise RefusedInputError(f"unknown label; use one of: {allowed}") from None
        return cls(parsed, text)

    def rendered(self) -> str:
        """Return the text that is sent."""
        return f"[{self.label.value}] {self.text}"


@dataclass(frozen=True)
class Credentials:
    """Token of the bot and id of the owner's chat; never shown by ``repr``."""

    token: str = field(repr=False)
    chat_id: str = field(repr=False)

    def __post_init__(self) -> None:
        """Refuse values that cannot be a token or a chat id."""
        if not _TOKEN.fullmatch(self.token):
            raise CredentialsError("the token has characters that a bot token cannot have")
        if not _CHAT_ID.fullmatch(self.chat_id):
            raise CredentialsError("the chat id is neither a number nor an @name")

    def scrub(self, text: str) -> str:
        """Return ``text`` with the token and the chat id hidden."""
        return text.replace(self.token, "<hidden>").replace(self.chat_id, "<hidden>")
