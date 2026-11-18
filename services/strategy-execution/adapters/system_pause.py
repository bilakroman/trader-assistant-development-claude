"""Pause adapter backed by the operating system."""

from __future__ import annotations

import time

from application.pause import Pause


class SystemPause(Pause):
    """Sleeps the calling thread."""

    def wait(self, seconds: float) -> None:
        """Sleep for `seconds` seconds."""
        time.sleep(seconds)
