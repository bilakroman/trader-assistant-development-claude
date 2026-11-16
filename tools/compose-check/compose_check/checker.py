"""The rules of `make compose-check`."""

from __future__ import annotations

from typing import Any

from compose_check.table import LOOPBACK, ContainerSpec, ContainersTable

NO_NEW_PRIVILEGES = "no-new-privileges:true"
DOCKER_SOCKET = "docker.sock"
ROOT_USERS = frozenset({"", "0", "root"})


class ComposeChecker:
    """Returns the violations found in a `docker compose config --format json` document."""

    def __init__(self, table: ContainersTable) -> None:
        self._table = table

    def check(self, config: dict[str, Any]) -> list[str]:
        """Human-readable violations; empty when the configuration conforms."""
        violations: list[str] = []
        for name, service in sorted(config.get("services", {}).items()):
            violations.extend(self._check_service(name, service))
        return violations

    def _check_service(self, name: str, service: dict[str, Any]) -> list[str]:
        if self._table.is_exempt(service.get("profiles") or []):
            return []
        spec = self._table.spec_for(name)
        if spec is None:
            return [f"{name}: not in the containers table"]
        problems = [
            *self._limits(name, service, spec),
            *self._hardening(name, service),
            *self._networks(name, service, spec),
            *self._ports(name, service, spec),
            *self._volumes(name, service),
        ]
        if not spec.one_shot:
            problems.extend(self._health(name, service))
        return problems

    def _limits(self, name: str, service: dict[str, Any], spec: ContainerSpec) -> list[str]:
        problems = []
        if int(service.get("mem_limit", 0)) != spec.memory_bytes:
            problems.append(
                f"{name}: memory limit must be {spec.memory_mib} MiB, found {service.get('mem_limit')}"
            )
        if float(service.get("cpus", 0)) != spec.cpus:
            problems.append(f"{name}: cpu limit must be {spec.cpus}, found {service.get('cpus')}")
        return problems

    def _hardening(self, name: str, service: dict[str, Any]) -> list[str]:
        problems = []
        if NO_NEW_PRIVILEGES not in (service.get("security_opt") or []):
            problems.append(f"{name}: security_opt must contain {NO_NEW_PRIVILEGES}")
        user = str(service.get("user", "")).split(":")[0]
        if user in ROOT_USERS:
            problems.append(f"{name}: must run as a non-root user (set `user:`)")
        return problems

    def _health(self, name: str, service: dict[str, Any]) -> list[str]:
        health = service.get("healthcheck") or {}
        if not health.get("test") or health.get("disable"):
            return [f"{name}: long-running service needs a health check"]
        return []

    def _networks(self, name: str, service: dict[str, Any], spec: ContainerSpec) -> list[str]:
        found = frozenset((service.get("networks") or {}).keys())
        if found != spec.networks:
            return [f"{name}: networks must be {sorted(spec.networks)}, found {sorted(found)}"]
        return []

    def _ports(self, name: str, service: dict[str, Any], spec: ContainerSpec) -> list[str]:
        problems = []
        found = set()
        for port in service.get("ports") or []:
            published = (int(port["published"]), int(port["target"]))
            found.add(published)
            if port.get("host_ip") != LOOPBACK:
                problems.append(f"{name}: port {published[0]} must be published on {LOOPBACK} only")
        unexpected = found - spec.published
        if unexpected:
            problems.append(f"{name}: ports not in the containers table: {sorted(unexpected)}")
        return problems

    def _volumes(self, name: str, service: dict[str, Any]) -> list[str]:
        return [
            f"{name}: mounts the Docker socket"
            for volume in service.get("volumes") or []
            if DOCKER_SOCKET in str(volume.get("source", ""))
        ]
