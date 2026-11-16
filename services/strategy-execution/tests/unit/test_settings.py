"""Unit tests of the environment configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from entrypoints.settings import ConfigurationError, Settings


def test_without_credentials_the_client_config_has_only_the_brokers() -> None:
    settings = Settings.from_environment({"KAFKA_BOOTSTRAP": "a:9092"})

    assert settings.kafka_client_config() == {"bootstrap.servers": "a:9092"}


def test_credentials_become_sasl_scram_properties(tmp_path: Path) -> None:
    password_file = tmp_path / "password"
    password_file.write_text("secret-value\n", encoding="utf-8")
    settings = Settings.from_environment(
        {"KAFKA_USERNAME": "strategy-execution", "KAFKA_PASSWORD_FILE": str(password_file)}
    )

    config = settings.kafka_client_config()

    assert config["security.protocol"] == "SASL_PLAINTEXT"
    assert config["sasl.mechanism"] == "SCRAM-SHA-512"
    assert config["sasl.username"] == "strategy-execution"
    assert config["sasl.password"] == "secret-value"


@pytest.mark.parametrize(
    "environment",
    [{"KAFKA_USERNAME": "x"}, {"KAFKA_PASSWORD_FILE": "/run/secrets/x"}],
)
def test_username_and_password_file_must_come_together(environment: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError):
        Settings.from_environment(environment)


def test_an_empty_password_file_is_rejected(tmp_path: Path) -> None:
    password_file = tmp_path / "password"
    password_file.write_text("\n", encoding="utf-8")
    settings = Settings.from_environment({"KAFKA_USERNAME": "x", "KAFKA_PASSWORD_FILE": str(password_file)})

    with pytest.raises(ConfigurationError):
        settings.kafka_client_config()
