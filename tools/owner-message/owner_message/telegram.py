"""The Bot API of Telegram over the standard library.

The token is a part of the request address, and the errors of ``urllib`` and ``http.client`` can carry that
address: no exception of theirs is printed or chained, only a cause built here.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from http.client import HTTPException

from owner_message.model import Credentials, Message, SendError

API_URL = "https://api.telegram.org"
TIMEOUT_S = 30.0


class TelegramSender:
    """One ``sendMessage`` request, no retry."""

    def __init__(self, api_url: str = API_URL, timeout_s: float = TIMEOUT_S) -> None:
        """Send to the Bot API at ``api_url``."""
        self._api_url = api_url
        self._timeout_s = timeout_s

    def send(self, message: Message, credentials: Credentials) -> None:
        """Send the message or raise SendError with a cause that holds no secret."""
        body = urllib.parse.urlencode({"chat_id": credentials.chat_id, "text": message.rendered()}).encode()
        try:
            request = urllib.request.Request(f"{self._api_url}/bot{credentials.token}/sendMessage", data=body)
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
                answer = response.read()
        except urllib.error.HTTPError as error:
            description = credentials.scrub(self._error_description(error))
            raise SendError(f"HTTP {error.code}: {description}") from None
        except urllib.error.URLError as error:
            raise SendError(f"cannot reach the Bot API: {credentials.scrub(str(error.reason))}") from None
        except (OSError, HTTPException, ValueError) as error:
            raise SendError(f"the request failed: {type(error).__name__}") from None
        if not self._accepted(answer):
            raise SendError(f"the Bot API refused: {credentials.scrub(self._description(answer))}")

    def _error_description(self, error: urllib.error.HTTPError) -> str:
        try:
            answer = error.read()
        except (OSError, HTTPException) as failure:
            return f"the answer was cut off: {type(failure).__name__}"
        return self._description(answer)

    @staticmethod
    def _accepted(answer: bytes) -> bool:
        try:
            parsed = json.loads(answer)
        except ValueError:
            return False
        return isinstance(parsed, dict) and parsed.get("ok") is True

    @staticmethod
    def _description(answer: bytes) -> str:
        try:
            parsed = json.loads(answer)
        except ValueError:
            return "unreadable answer"
        if not isinstance(parsed, dict):
            return "unreadable answer"
        return str(parsed.get("description", "no description"))
