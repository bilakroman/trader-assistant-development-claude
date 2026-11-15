"""Plain HTTP probes of health endpoints inside the compose network."""

from __future__ import annotations

import httpx

PROBE_TIMEOUT_S = 3.0


class HealthProbe:
    """Asks a health endpoint whether the service answers 200."""

    def __init__(self, url: str) -> None:
        """Probe the given absolute URL."""
        self._url = url

    def is_ok(self) -> bool:
        """True only for a 200 answer; refused or timed-out connections count as not ok."""
        try:
            return httpx.get(self._url, timeout=PROBE_TIMEOUT_S).status_code == httpx.codes.OK
        except httpx.HTTPError:
            return False
