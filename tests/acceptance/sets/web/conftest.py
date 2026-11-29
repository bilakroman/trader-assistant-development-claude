"""Fixtures of the web set: the page in headless Chromium against web, the stub gateway behind web."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from acceptance.account import ThrowawayAccount
from acceptance.browser import BrowserSession
from acceptance.contracts import ContractValidator
from acceptance.rest import GatewayApi
from acceptance.setconfig import SetSettings
from acceptance.stubclient import StubClient
from acceptance.webset import StubGateway

WEB_URL = "http://web:8080"
GATEWAY_URL = "http://gateway:8080"
GATEWAY_ROLE = "gateway"
ACCOUNT_DIR = "account"


@pytest.fixture(scope="session")
def account(set_settings: SetSettings) -> ThrowawayAccount:
    """The throwaway application account of the run (SET_ACCOUNT=1); the stub gateway accepts only it."""
    return ThrowawayAccount.from_directory(set_settings.run_dir / ACCOUNT_DIR)


@pytest.fixture
def gateway(
    stubs: dict[str, StubClient], validator: ContractValidator, account: ThrowawayAccount
) -> Iterator[StubGateway]:
    """The stub gateway with a REST session of its own; its feed is paused again after the check."""
    rest = GatewayApi(GATEWAY_URL, validator, "rest:stub-gateway")
    reply = rest.login(account)
    assert reply.status_code == 200, f"login at the stub gateway failed: {reply.body}"
    stub = StubGateway(stubs[GATEWAY_ROLE], rest)
    yield stub
    stub.pause()
    stub.upstream("listRunEvents", available=True)


@pytest.fixture
def browser(validator: ContractValidator, account: ThrowawayAccount) -> Iterator[BrowserSession]:
    """Headless Chromium for one check (one browser at a time); the harness logs in with the run's account."""
    with BrowserSession(WEB_URL, validator, account) as session:
        yield session
