"""Unit tests of the environment configuration."""

from __future__ import annotations

from pathlib import Path

import pytest

from entrypoints.settings import ConfigurationError, Settings

RABBITMQ = {"RABBITMQ_USERNAME": "strategy-execution", "RABBITMQ_PASSWORD_FILE": "/run/secrets/amqp"}


def test_without_credentials_the_client_config_has_only_the_brokers() -> None:
    settings = Settings.from_environment({"KAFKA_BOOTSTRAP": "a:9092", **RABBITMQ})

    assert settings.kafka_client_config() == {"bootstrap.servers": "a:9092"}


def test_credentials_become_sasl_scram_properties(tmp_path: Path) -> None:
    password_file = tmp_path / "password"
    password_file.write_text("secret-value\n", encoding="utf-8")
    settings = Settings.from_environment(
        {"KAFKA_USERNAME": "strategy-execution", "KAFKA_PASSWORD_FILE": str(password_file), **RABBITMQ}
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
        Settings.from_environment({**environment, **RABBITMQ})


def test_an_empty_password_file_is_rejected(tmp_path: Path) -> None:
    password_file = tmp_path / "password"
    password_file.write_text("\n", encoding="utf-8")
    settings = Settings.from_environment(
        {"KAFKA_USERNAME": "x", "KAFKA_PASSWORD_FILE": str(password_file), **RABBITMQ}
    )

    with pytest.raises(ConfigurationError):
        settings.kafka_client_config()


def test_defaults_of_the_executor() -> None:
    settings = Settings.from_environment(RABBITMQ)

    assert (settings.rabbitmq_host, settings.rabbitmq_port) == ("rabbitmq", 5672)
    assert settings.max_live_runs == 1


def test_rabbitmq_host_may_carry_a_port() -> None:
    settings = Settings.from_environment(
        {**RABBITMQ, "RABBITMQ_URL_HOST": "broker:5673", "MAX_LIVE_RUNS": "3"}
    )

    assert (settings.rabbitmq_host, settings.rabbitmq_port, settings.max_live_runs) == ("broker", 5673, 3)


@pytest.mark.parametrize(
    "environment",
    [
        {},
        {"RABBITMQ_USERNAME": "x"},
        {**RABBITMQ, "RABBITMQ_URL_HOST": "broker:abc"},
        {**RABBITMQ, "RABBITMQ_URL_HOST": ":5672"},
        {**RABBITMQ, "MAX_LIVE_RUNS": "0"},
        {**RABBITMQ, "MAX_LIVE_RUNS": "many"},
    ],
)
def test_invalid_executor_settings_are_rejected(environment: dict[str, str]) -> None:
    with pytest.raises(ConfigurationError):
        Settings.from_environment(environment)


def test_the_rabbitmq_password_is_read_from_its_file(tmp_path: Path) -> None:
    password_file = tmp_path / "amqp"
    password_file.write_text("amqp-secret\n", encoding="utf-8")
    settings = Settings.from_environment({**RABBITMQ, "RABBITMQ_PASSWORD_FILE": str(password_file)})

    assert settings.rabbitmq_password() == "amqp-secret"


def test_an_empty_rabbitmq_password_file_is_rejected(tmp_path: Path) -> None:
    password_file = tmp_path / "amqp"
    password_file.write_text("", encoding="utf-8")
    settings = Settings.from_environment({**RABBITMQ, "RABBITMQ_PASSWORD_FILE": str(password_file)})

    with pytest.raises(ConfigurationError):
        settings.rabbitmq_password()


def test_market_data_url_defaults_to_the_compose_service() -> None:
    assert Settings.from_environment(RABBITMQ).market_data_url == "http://market-data:8080"


def test_market_data_url_is_read_from_the_environment() -> None:
    settings = Settings.from_environment({**RABBITMQ, "MARKET_DATA_URL": "http://stub:9000"})

    assert settings.market_data_url == "http://stub:9000"


def test_market_data_url_must_be_http() -> None:
    with pytest.raises(ConfigurationError):
        Settings.from_environment({**RABBITMQ, "MARKET_DATA_URL": "https://market-data"})
