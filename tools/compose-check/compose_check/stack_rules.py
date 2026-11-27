"""Stack-wide rules of docs/design-i3.md and design-i4.md: names, ports, memory sum and image names."""

from __future__ import annotations

import re
from typing import Any

from compose_check.table import MIB, ContainersTable

GELF_DRIVER = "gelf"
GELF_ADDRESS_OPTION = "gelf-address"
GELF_DEFAULT_PORT = 12201
BUILT_IMAGE_PATTERN = re.compile(r"trader-assistant/[a-z0-9][a-z0-9._-]*:local")


class ImageNameRule:
    """Every built service names its image trader-assistant/<name>:local, shared by all Compose projects."""

    def check(self, config: dict[str, Any]) -> list[str]:
        """Violations: a built service without a `trader-assistant/<name>:local` image."""
        problems = []
        for name, service in sorted(config.get("services", {}).items()):
            if "build" not in service:
                continue
            image = service.get("image")
            if not isinstance(image, str) or not BUILT_IMAGE_PATTERN.fullmatch(image):
                problems.append(
                    f"{name}: built service must name its image trader-assistant/<name>:local, "
                    f"found {image or 'no image'}"
                )
        return problems


class DerivedNamesRule:
    """No container, volume or network name is hard-coded: all derive from the project name."""

    def check(self, config: dict[str, Any]) -> list[str]:
        """Violations of rule 6, first half."""
        project = str(config.get("name", ""))
        problems = [
            f"{name}: container_name is hard-coded; names must derive from the project name"
            for name, service in sorted(config.get("services", {}).items())
            if service.get("container_name")
        ]
        for section in ("volumes", "networks"):
            for key, definition in sorted((config.get(section) or {}).items()):
                if not str((definition or {}).get("name", "")).startswith(f"{project}_"):
                    problems.append(f"{section} {key}: name is hard-coded; it must start with '{project}_'")
        return problems


class PortVariablesRule:
    """Host ports come from variables with the working defaults (checked on a render with shifted ports)."""

    def __init__(self, table: ContainersTable, offset: int) -> None:
        self._table = table
        self._offset = offset

    def check(self, defaults: dict[str, Any], shifted: dict[str, Any]) -> list[str]:
        """Violations of rule 6, second half: the default render against the one shifted by the offset."""
        problems: list[str] = []
        for name, service in sorted(shifted.get("services", {}).items()):
            spec = self._table.spec_for(name)
            if spec is None:
                continue
            expected = {(published + self._offset, target) for published, target in spec.published}
            found = {(int(port["published"]), int(port["target"])) for port in service.get("ports") or []}
            if found != expected:
                problems.append(
                    f"{name}: host ports must follow their variables "
                    f"(expected {sorted(expected)}, found {sorted(found)})"
                )
        problems.extend(self._gelf(defaults, 0))
        problems.extend(self._gelf(shifted, self._offset))
        return problems

    def _gelf(self, config: dict[str, Any], offset: int) -> list[str]:
        expected = f"udp://127.0.0.1:{GELF_DEFAULT_PORT + offset}"
        problems = []
        for name, service in sorted(config.get("services", {}).items()):
            logging = service.get("logging") or {}
            if logging.get("driver") != GELF_DRIVER:
                continue
            address = (logging.get("options") or {}).get(GELF_ADDRESS_OPTION)
            if address != expected:
                problems.append(f"{name}: gelf-address must be {expected} (GELF_PORT), found {address}")
        return problems


class MemorySumRule:
    """The long-running containers of the permanent stack add up to the documented total."""

    def __init__(self, table: ContainersTable) -> None:
        self._table = table

    def check(self, config: dict[str, Any]) -> list[str]:
        """A violation when the sum of the limits differs from the documented total."""
        total = 0
        for name, service in config.get("services", {}).items():
            spec = self._table.spec_for(name)
            if spec is None or spec.one_shot or service.get("profiles"):
                continue
            total += int(service.get("mem_limit", 0))
        expected_mib = self._table.PERMANENT_STACK_MEMORY_MIB
        if total != expected_mib * MIB:
            return [f"sum of memory limits must be {expected_mib} MiB, found {total // MIB} MiB"]
        return []
