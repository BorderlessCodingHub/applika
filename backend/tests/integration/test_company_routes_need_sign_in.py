"""Every stage report and company metrics route needs a signed-in user
(ADR-0033: open to every signed-in user, not to anyone).

The ``interview_reports`` gate used to be these routers' only sign-in check;
its removal left four routes that read no user answering anonymous callers.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.config.db import get_session
from app.main import app as main_app
from tests.integration.company_reports_seed import COMPANY_ID

NOT_AUTHENTICATED = {'detail': 'Not authenticated', 'code': 'AUTH-1001'}


@pytest_asyncio.fixture
async def raw_client(async_engine: AsyncEngine):
    """No auth override at all: the real 401 path."""
    maker = async_sessionmaker(bind=async_engine, expire_on_commit=False)

    async def override_get_session():
        async with maker() as session:
            yield session

    main_app.dependency_overrides[get_session] = override_get_session
    async with AsyncClient(
        transport=ASGITransport(app=main_app), base_url='http://test/api'
    ) as client:
        yield client
    main_app.dependency_overrides.pop(get_session, None)


@pytest.mark.parametrize(
    ('method', 'path'),
    [
        ('GET', '/report-stage-types'),
        ('GET', f'/companies/{COMPANY_ID}/profile'),
        ('GET', f'/companies/{COMPANY_ID}/reports'),
        ('POST', f'/stage-reports/{"x" * 22}/flags'),
        ('PUT', '/applications/1/timeline/2/report'),
        ('GET', '/companies/top'),
        ('GET', f'/companies/{COMPANY_ID}/metrics'),
    ],
)
async def test_an_anonymous_caller_is_401(
    raw_client: AsyncClient, method: str, path: str
):
    response = await raw_client.request(method, path, json={})

    assert response.status_code == 401, (method, path, response.text)
    assert response.json() == NOT_AUTHENTICATED
