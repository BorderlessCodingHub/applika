import pytest
from fastapi.testclient import TestClient

from fake_auth.app import create_app
from fake_auth.provider import FakeBorderless
from tests.flow import BASE, CONFIG, ISSUER


@pytest.fixture
def fake() -> FakeBorderless:
    return FakeBorderless(CONFIG, ISSUER, access_ttl=3600)


@pytest.fixture
def client(fake: FakeBorderless) -> TestClient:
    """A browser and an API client of the fake at once: it keeps cookies
    and never follows a redirect, as applika's client never does."""
    return TestClient(create_app(fake), base_url=BASE, follow_redirects=False)
