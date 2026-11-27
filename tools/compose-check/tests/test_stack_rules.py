"""Unit tests of the stack-wide rules."""

from __future__ import annotations

from typing import Any

from compose_check.stack_rules import DerivedNamesRule, ImageNameRule, MemorySumRule, PortVariablesRule
from compose_check.table import ContainersTable

MIB = 1024 * 1024
OFFSET = 10000
GELF = {"driver": "gelf", "options": {"gelf-address": "udp://127.0.0.1:12201"}}
GELF_SHIFTED = {"driver": "gelf", "options": {"gelf-address": "udp://127.0.0.1:22201"}}


def redis(published: int, logging: dict[str, Any]) -> dict[str, Any]:
    return {
        "services": {"redis": {"ports": [{"published": str(published), "target": 6379}], "logging": logging}}
    }


def test_derived_names_pass() -> None:
    config = {
        "name": "ta",
        "services": {"redis": {}},
        "volumes": {"data": {"name": "ta_data"}},
        "networks": {},
    }
    assert DerivedNamesRule().check(config) == []


def test_hard_coded_container_name_is_reported() -> None:
    config = {"name": "ta", "services": {"redis": {"container_name": "redis"}}}
    assert any("container_name" in v for v in DerivedNamesRule().check(config))


def test_hard_coded_volume_name_is_reported() -> None:
    config = {"name": "ta", "services": {}, "volumes": {"data": {"name": "shared-data"}}}
    assert any("volumes data" in v for v in DerivedNamesRule().check(config))


def test_ports_following_their_variables_pass() -> None:
    rule = PortVariablesRule(ContainersTable(), OFFSET)
    assert rule.check(redis(6379, GELF), redis(16379, GELF_SHIFTED)) == []


def test_hard_coded_port_is_reported() -> None:
    rule = PortVariablesRule(ContainersTable(), OFFSET)
    assert any("host ports" in v for v in rule.check(redis(6379, GELF), redis(6379, GELF_SHIFTED)))


def test_hard_coded_gelf_address_is_reported() -> None:
    rule = PortVariablesRule(ContainersTable(), OFFSET)
    assert any("gelf-address" in v for v in rule.check(redis(6379, GELF), redis(16379, GELF)))


def test_memory_sum_of_the_table_is_the_documented_total() -> None:
    table = ContainersTable()
    services = {
        name: {"mem_limit": str(spec.memory_bytes)}
        for name in (
            "postgres",
            "redis",
            "rabbitmq",
            "kafka",
            "market-data",
            "strategy-execution",
            "strategy-management",
            "strategy-management-worker",
            "gateway",
            "web",
            "strategy-outcomes",
            "strategy-outcomes-worker",
            "prometheus",
            "loki",
            "alloy",
            "grafana",
        )
        if (spec := table.spec_for(name)) is not None
    }
    assert MemorySumRule(table).check({"services": services}) == []


def test_wrong_memory_sum_is_reported() -> None:
    result = MemorySumRule(ContainersTable()).check({"services": {"redis": {"mem_limit": str(64 * MIB)}}})
    assert any("sum of memory limits" in v for v in result)


def built(image: str | None = None) -> dict[str, Any]:
    service: dict[str, Any] = {"build": {"context": "../services/gateway"}}
    if image is not None:
        service["image"] = image
    return {"services": {"gateway": service}}


def test_built_service_with_its_image_name_passes() -> None:
    assert ImageNameRule().check(built("trader-assistant/gateway:local")) == []


def test_built_service_without_image_is_reported() -> None:
    assert any("no image" in v for v in ImageNameRule().check(built()))


def test_built_service_with_foreign_image_is_reported() -> None:
    foreign = "trader-assistant-gateway:latest"
    assert any(foreign in v for v in ImageNameRule().check(built(foreign)))
