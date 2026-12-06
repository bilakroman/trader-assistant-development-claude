"""Tests of the command line entry: whole stack and one service."""

from __future__ import annotations

import json
from typing import Any

import pytest

from compose_check.__main__ import EXIT_UNKNOWN_SERVICE, EXIT_VIOLATIONS, Application

MIB = 1024 * 1024
WRONG_LIMIT = 999 * MIB


def conforming(mem_limit: int = 64 * MIB) -> dict[str, Any]:
    redis = {
        "mem_limit": str(mem_limit),
        "cpus": 0.25,
        "user": "999:1000",
        "security_opt": ["no-new-privileges:true"],
        "networks": {"backend": None},
        "healthcheck": {"test": ["CMD", "true"]},
        "ports": [{"host_ip": "127.0.0.1", "published": "6379", "target": 6379}],
    }
    web = {
        **redis,
        "mem_limit": str(48 * MIB),
        "networks": {"frontend": None},
        "ports": [{"host_ip": "127.0.0.1", "published": "8080", "target": 8080}],
    }
    return {"name": "ta", "services": {"redis": redis, "web": web}}


def run(config: dict[str, Any], service: str | None = None) -> int:
    return Application().run(json.dumps(config), service=service)


def test_conforming_configuration_passes_both_modes() -> None:
    assert run(conforming()) == 0
    assert run(conforming(), "redis") == 0


def test_a_problem_of_another_service_does_not_fail_the_service_mode() -> None:
    config = conforming(WRONG_LIMIT)
    assert run(config, "web") == 0


def test_the_broken_service_fails_and_names_the_limit(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(conforming(WRONG_LIMIT), "redis") == EXIT_VIOLATIONS
    assert "redis: memory limit must be 64 MiB" in capsys.readouterr().err


def test_the_whole_stack_fails_on_the_wrong_limit() -> None:
    assert run(conforming(WRONG_LIMIT)) == EXIT_VIOLATIONS


def test_the_sum_of_the_limits_is_not_checked() -> None:
    config = conforming()
    del config["services"]["web"]
    assert run(config) == 0


def test_unknown_service_exits_2_and_lists_the_services(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(conforming(), "nope") == EXIT_UNKNOWN_SERVICE
    assert "services: redis, web" in capsys.readouterr().err
