from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import pytest
import pytest_asyncio
import redis.asyncio as redis
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from testcontainers.core.container import DockerContainer
from testcontainers.redis import RedisContainer

from app.application.dto.user import UserDTO
from app.config.db import get_session
from app.config.redis import get_redis
from app.domain.models import BorderlessAccountModel, UserModel
from app.main import app as main_app
from app.presentation.dependencies import (
    get_borderless_access_store,
    get_borderless_oidc_client,
    get_current_user,
)
from tests.base_db_setup import base_data
from tests.conftest import bind_borderless
from tests.fake_auth import FakeAuth, base_url, start_fake_auth

SECOND_USER_ID = 3
# The base user's account on the fake Borderless (``bound_user``).
BOUND_SUB = 'bl-user'
BOUND_EMAIL = 'test@user.com'


@asynccontextmanager
async def as_user(user_id: int, username: str, is_admin: bool = False):
    """Temporarily swap ``get_current_user`` to answer as another seeded
    user - for tests that need a second user's point of view (visibility
    across users, ADR-0014) without a dedicated fixture per case."""

    async def override():
        return UserDTO(
            id=user_id,
            username=username,
            email=f'{username}@user.com',
            is_admin=is_admin,
            created_at=datetime.now(timezone.utc),
        )

    previous = main_app.dependency_overrides.get(get_current_user)
    main_app.dependency_overrides[get_current_user] = override
    try:
        yield
    finally:
        if previous is not None:
            main_app.dependency_overrides[get_current_user] = previous
        else:
            main_app.dependency_overrides.pop(get_current_user, None)


@pytest_asyncio.fixture
async def second_user(async_engine: AsyncEngine) -> UserModel:
    """A second seeded user, for visibility-across-users tests. Not part of
    ``base_data`` (most tests never need it), inserted only when a test asks
    for this fixture."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    maker = async_sessionmaker(bind=async_engine, expire_on_commit=False)
    async with maker() as session:
        user = UserModel(
            id=SECOND_USER_ID,
            username='seconduser',
            email='second@user.com',
        )
        session.add(user)
        await session.commit()
    return user


@pytest_asyncio.fixture(autouse=True)
async def reset_pk_sequences(db_session: AsyncSession):
    """Reset PostgreSQL PK sequences after base_data inserts explicit IDs.

    When fixtures seed rows with explicit IDs (e.g. CompanyModel(id=1)),
    the sequence is not advanced. The next auto-generated INSERT would try
    to reuse id=1 and hit a unique constraint violation. This fixture
    resets every sequence to MAX(id) of its table so auto-increments work.
    """
    tables = [
        'users',
        'companies',
        'platforms',
        'steps_definition',
        'applications',
        'timeline_events',
        'cycles',
        'quinzenal_reports',
        'user_feedbacks',
        'base_cvs',
        'tailored_cvs',
    ]
    for table in tables:
        await db_session.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f'GREATEST(COALESCE((SELECT MAX(id) FROM {table}), 1), 1))'
            )
        )
    await db_session.commit()


@pytest_asyncio.fixture
async def redis_container():
    container = RedisContainer('redis:7.2-alpine')
    container.start()
    yield container
    container.stop()


@pytest_asyncio.fixture
async def redis_client(redis_container):
    redis_url = (
        f'redis://{redis_container.get_container_host_ip()}:'
        f'{redis_container.get_exposed_port(6379)}/0'
    )
    client = redis.from_url(redis_url, decode_responses=True)
    await client.flushdb()

    async def override_get_redis():
        return client

    main_app.dependency_overrides[get_redis] = override_get_redis
    # With a real Redis, the Borderless access tokens live in it too.
    main_app.dependency_overrides.pop(get_borderless_access_store, None)
    yield client
    await client.flushdb()
    await client.aclose()
    main_app.dependency_overrides.pop(get_redis, None)


@pytest_asyncio.fixture
async def real_client(async_engine: AsyncEngine, db_session, redis_client):
    """A client with the REAL ``get_current_user``: every
    signed-in request goes through the session check on ``redis_client``.
    Sign in with ``tests/sessions_seed.py``."""
    maker = async_sessionmaker(bind=async_engine, expire_on_commit=False)

    async def override_get_session():
        async with maker() as session:
            yield session

    main_app.dependency_overrides[get_session] = override_get_session
    main_app.dependency_overrides.pop(get_current_user, None)
    async with AsyncClient(
        transport=ASGITransport(app=main_app), base_url='http://test/api'
    ) as client:
        yield client
    main_app.dependency_overrides.pop(get_session, None)


@pytest.fixture(scope='session')
def fake_auth_container() -> Iterator[DockerContainer]:
    """The fake Borderless (ADR-0030): its image built from ``fake-auth/``
    and one container started for the whole session, on the issuer
    ``http://borderless.test/api/auth``. Without Docker it fails, as
    ``db_container`` does."""
    container = start_fake_auth()
    yield container
    container.stop()


@pytest_asyncio.fixture
async def fake_auth(
    fake_auth_container: DockerContainer, _fake_external_services
) -> AsyncIterator[FakeAuth]:
    """The fake Borderless for one test, over HTTP: reset first (accounts
    back to ``accounts.json``, no grant, session or log, the clock back),
    and the app's Borderless client on it (after the autouse default,
    which reaches nobody)."""
    fake = FakeAuth(base_url(fake_auth_container))
    await fake.reset()
    client = fake.oidc_client()
    main_app.dependency_overrides[get_borderless_oidc_client] = lambda: client
    yield fake
    await fake.aclose()


@pytest_asyncio.fixture
async def bound_user(db_session, fake_auth: FakeAuth):
    """The base user bound to the fake Borderless account ``bl-user``
    (PSP), whose refresh token the fake knows: a sign-in as ``bl-user``
    opens the base user, and refreshes read the membership from the
    fake."""
    return await bind_borderless(
        db_session,
        1,
        borderless_id=BOUND_SUB,
        email=BOUND_EMAIL,
        fake=fake_auth,
    )


@pytest_asyncio.fixture
async def reports_badge(
    db_session, fake_auth: FakeAuth, access_store
) -> BorderlessAccountModel:
    """ADR-0026: reports are for BASE and PSP members. The ``async_client``
    user gets an active binding whose refresh token the fake Borderless
    knows (PSP), a live ``borderless_psp`` badge and a live access token in
    the store, so the gate calls nobody."""
    user_id = base_data()['user'].id
    binding = await bind_borderless(db_session, user_id, fake=fake_auth)
    await access_store.put(user_id, 'access-token', 3600)
    return binding
