"""What the tool needs from the outside."""

from typing import Protocol

from owner_message.model import Credentials, Message


class CredentialsSource(Protocol):
    """Where the token and the chat id come from."""

    def load(self) -> Credentials:
        """Read the credentials or raise CredentialsError."""
        ...


class Sender(Protocol):
    """The channel to the owner."""

    def send(self, message: Message, credentials: Credentials) -> None:
        """Send once or raise SendError."""
        ...
