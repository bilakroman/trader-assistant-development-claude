"""Installs the status line: a copy of the tool outside the working copy and the statusLine user setting."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from usage_limit.model import UsageLimitError

LAUNCHER = "usage-limit"
PACKAGE = "usage_limit"
SETTINGS_FILE = "settings.json"
STATUS_LINE_KEY = "statusLine"
IGNORED = shutil.ignore_patterns("__pycache__", "*.pyc")


class StatusLineInstaller:
    """Copies the tool into the Claude configuration directory and points the status line at the copy.

    The copy keeps the status line working while the working copy is on a branch without the tool.
    """

    def __init__(self, source: Path, config_dir: Path, refresh_seconds: int) -> None:
        """Install the tool directory `source` into `config_dir`; refresh the line every `refresh_seconds`."""
        self._source = source
        self._target = config_dir / LAUNCHER
        self._settings = config_dir / SETTINGS_FILE
        self._refresh_seconds = refresh_seconds

    def install(self) -> str:
        """Install or update; return the status line command."""
        command = f"{self._target / LAUNCHER} statusline"
        settings = self._read_settings()
        self._ensure_not_foreign(settings.get(STATUS_LINE_KEY), command)
        self._copy_tool()
        settings[STATUS_LINE_KEY] = {
            "type": "command",
            "command": command,
            "refreshInterval": self._refresh_seconds,
        }
        self._settings.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
        return command

    def _read_settings(self) -> dict[str, Any]:
        if not self._settings.exists():
            return {}
        try:
            settings = json.loads(self._settings.read_text(encoding="utf-8"))
        except ValueError as error:
            raise UsageLimitError(f"{self._settings} is not valid JSON: {error}") from error
        if not isinstance(settings, dict):
            raise UsageLimitError(f"{self._settings} does not hold a JSON object")
        return settings

    def _ensure_not_foreign(self, current: object, command: str) -> None:
        if current is None:
            return
        if isinstance(current, dict) and current.get("command") == command:
            return
        raise UsageLimitError(
            f"{self._settings} already has another status line: {json.dumps(current)}; remove it first"
        )

    def _copy_tool(self) -> None:
        self._target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self._source / LAUNCHER, self._target / LAUNCHER)
        package = self._target / PACKAGE
        if package.exists():
            shutil.rmtree(package)
        shutil.copytree(self._source / PACKAGE, package, ignore=IGNORED)
