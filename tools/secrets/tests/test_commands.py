"""Unit tests of the secret commands."""

from __future__ import annotations

from pathlib import Path

import pytest

from ta_secrets.__main__ import Application, Terminal
from ta_secrets.catalogue import APP_ACCOUNT_FILE, PROMETHEUS_WEB_FILE, SecretCatalogue
from ta_secrets.commands import GenerateSecrets, InvalidAccountInputError, SetAccountPassword
from ta_secrets.hashing import Argon2idHasher, BcryptHasher
from ta_secrets.store import SecretStore


def test_generate_creates_every_random_secret_and_the_prometheus_hash(tmp_path: Path) -> None:
    store = SecretStore(tmp_path)

    created = GenerateSecrets(store, SecretCatalogue(), BcryptHasher()).execute()

    assert set(SecretCatalogue().random_secret_names()) <= set(created)
    assert PROMETHEUS_WEB_FILE in created
    assert store.read(PROMETHEUS_WEB_FILE).startswith("basic_auth_users:")


def test_generate_never_overwrites_an_existing_file(tmp_path: Path) -> None:
    store = SecretStore(tmp_path)
    store.write("redis_admin_password", "kept")

    GenerateSecrets(store, SecretCatalogue(), BcryptHasher()).execute()

    assert store.read("redis_admin_password") == "kept"


def test_set_password_writes_user_and_argon2id_hash(tmp_path: Path) -> None:
    store = SecretStore(tmp_path)

    SetAccountPassword(store, Argon2idHasher()).execute("owner", lambda: "a-long-enough-password")

    user, _, digest = store.read(APP_ACCOUNT_FILE).partition(":")
    assert user == "owner"
    assert digest.startswith("$argon2id$v=19$m=19456,t=2,p=1$")


@pytest.mark.parametrize("user_name", ["", "a:b", " padded "])
def test_set_password_rejects_an_unusable_user_name(tmp_path: Path, user_name: str) -> None:
    with pytest.raises(InvalidAccountInputError):
        SetAccountPassword(SecretStore(tmp_path), Argon2idHasher()).execute(
            user_name, lambda: "a-long-enough-password"
        )


def test_set_password_rejects_a_short_password(tmp_path: Path) -> None:
    with pytest.raises(InvalidAccountInputError):
        SetAccountPassword(SecretStore(tmp_path), Argon2idHasher()).execute("owner", lambda: "short")


def test_check_names_a_missing_file_in_the_directory_the_caller_knows(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    application = Application(SecretStore(tmp_path), Terminal(), Path("/project/secrets/deploy/dev"))

    code = application.run(["check"])

    assert code == 1
    assert "missing secret file /project/secrets/deploy/dev/app_account" in capsys.readouterr().err
