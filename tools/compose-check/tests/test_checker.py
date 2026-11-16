"""Unit tests of the compose rules."""

from __future__ import annotations

from typing import Any

from compose_check.checker import ComposeChecker
from compose_check.table import ContainersTable

MIB = 1024 * 1024


def redis_service(**overrides: object) -> dict[str, Any]:
    service: dict[str, Any] = {
        "mem_limit": str(64 * MIB),
        "cpus": 0.25,
        "user": "999:1000",
        "security_opt": ["no-new-privileges:true"],
        "networks": {"backend": None},
        "healthcheck": {"test": ["CMD", "true"]},
        "ports": [{"host_ip": "127.0.0.1", "published": "6379", "target": 6379}],
    }
    service.update(overrides)
    return service


def violations(service: dict[str, Any]) -> list[str]:
    return ComposeChecker(ContainersTable()).check({"services": {"redis": service}})


def test_a_conforming_service_has_no_violations() -> None:
    assert violations(redis_service()) == []


def test_wrong_memory_limit_is_reported() -> None:
    assert any("memory limit" in v for v in violations(redis_service(mem_limit=str(128 * MIB))))


def test_root_user_is_reported() -> None:
    assert any("non-root" in v for v in violations(redis_service(user="0:0")))


def test_port_published_on_all_interfaces_is_reported() -> None:
    port = {"host_ip": "0.0.0.0", "published": "6379", "target": 6379}
    assert any("127.0.0.1" in v for v in violations(redis_service(ports=[port])))


def test_unlisted_port_is_reported() -> None:
    port = {"host_ip": "127.0.0.1", "published": "9999", "target": 9999}
    assert any("not in the containers table" in v for v in violations(redis_service(ports=[port])))


def test_docker_socket_mount_is_reported() -> None:
    volume = {"type": "bind", "source": "/var/run/docker.sock", "target": "/s"}
    assert any("Docker socket" in v for v in violations(redis_service(volumes=[volume])))


def test_missing_health_check_is_reported() -> None:
    assert any("health check" in v for v in violations(redis_service(healthcheck=None)))


def test_unknown_service_is_reported() -> None:
    result = ComposeChecker(ContainersTable()).check({"services": {"mystery": {}}})
    assert result == ["mystery: not in the containers table"]
