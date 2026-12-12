"""Command line: input from the environment, one result line, an exit code."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

from owner_message.files import SecretFiles
from owner_message.model import CredentialsError, Message, RefusedInputError, SendError
from owner_message.ports import CredentialsSource, Sender
from owner_message.telegram import TelegramSender

LABEL_VARIABLE = "OWNER_MESSAGE_LABEL"
TEXT_VARIABLE = "OWNER_MESSAGE_TEXT"
SECRETS_DIR_VARIABLE = "OWNER_MESSAGE_SECRETS_DIR"

EXIT_SENT = 0
EXIT_SEND_FAILED = 1
EXIT_REFUSED_INPUT = 2
EXIT_CREDENTIALS = 3


class Application:
    """Send the message given by the environment."""

    def __init__(
        self,
        environment: Mapping[str, str],
        credentials: CredentialsSource,
        sender: Sender,
        out: TextIO,
        err: TextIO,
    ) -> None:
        """Wire the collaborators."""
        self._environment = environment
        self._credentials = credentials
        self._sender = sender
        self._out = out
        self._err = err

    @classmethod
    def for_host(cls, out: TextIO, err: TextIO) -> "Application":
        """Build with the real files and the real Bot API."""
        secrets = SecretFiles(Path(os.environ.get(SECRETS_DIR_VARIABLE, "")))
        return cls(os.environ, secrets, TelegramSender(), out, err)

    def run(self) -> int:
        """Send one message and return the exit code."""
        try:
            message = Message.parse(
                self._environment.get(LABEL_VARIABLE, ""), self._environment.get(TEXT_VARIABLE, "")
            )
            self._sender.send(message, self._credentials.load())
        except RefusedInputError as error:
            return self._fail("refused", error, EXIT_REFUSED_INPUT)
        except CredentialsError as error:
            return self._fail("no credentials", error, EXIT_CREDENTIALS)
        except SendError as error:
            return self._fail("not sent", error, EXIT_SEND_FAILED)
        self._out.write(f"owner-message: sent [{message.label.value}]\n")
        return EXIT_SENT

    def _fail(self, kind: str, error: Exception, code: int) -> int:
        self._err.write(f"owner-message: {kind}: {error}\n")
        return code
