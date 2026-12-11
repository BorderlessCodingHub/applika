"""Logout ends one session; the last one gives the Borderless grant back
(ADR-0026 §10), on the real stack against the fake Borderless.

While another applika session of the user is open, Borderless is not told.
When a logout (``GET /auth/logout``), a device revocation or an account
deletion leaves no open session, the refresh token is forgotten, the Redis
access token goes, and Borderless is asked once to revoke the refresh
token, after the answer. The Borderless browser
session is never touched. The fake runs in its container, over HTTP
(``fake_auth``).
"""

import logging

from httpx import AsyncClient
from sqlalchemy import select

from app.config.settings import ACCESS_COOKIE_NAME, REFRESH_COOKIE_NAME
from app.core.crypto import decrypt_borderless_token
from app.domain.models import BorderlessAccountModel
from tests import borderless_flow as flow
from tests.base_db_setup import base_data
from tests.conftest import BORDERLESS_CONFIG
from tests.fake_auth import FakeAuth
from tests.integration.conftest import BOUND_SUB
from tests.sessions_seed import open_session

USER_ID = base_data()['user'].id
ACCESS_KEY = f'applika:borderless:access:{USER_ID}'


def _cookie(token: str) -> dict[str, str]:
    """The ``__access`` cookie, the only REST credential (ADR-0028)."""
    return {ACCESS_COOKIE_NAME: token}


async def _revokes(fake: FakeAuth) -> list[dict]:
    return (await fake.log())['revokes']


def _decrypted(ciphertext: str | None) -> str:
    token = decrypt_borderless_token(ciphertext or '')
    assert token is not None
    return token


def _seed_tokens() -> list[str]:
    """The refresh tokens the fake holds from ``accounts.json``."""
    return [
        a['seedRefreshToken']
        for a in BORDERLESS_CONFIG['accounts']
        if a.get('seedRefreshToken')
    ]


async def _token(db_session) -> str | None:
    binding = await db_session.scalar(
        select(BorderlessAccountModel).where(
            BorderlessAccountModel.user_id == USER_ID
        )
    )
    assert binding is not None
    await db_session.refresh(binding)
    return binding.encrypted_refresh_token


async def test_logout_with_another_session_open_tells_borderless_nothing(
    real_client: AsyncClient,
    async_engine,
    db_session,
    redis_client,
    bound_user,
    fake_auth: FakeAuth,
):
    web = await open_session(async_engine, redis_client, USER_ID)
    # Another browser of the same user.
    await open_session(async_engine, redis_client, USER_ID)
    await redis_client.set(ACCESS_KEY, 'encrypted', ex=3600)

    response = await real_client.get(
        '/auth/logout', cookies={REFRESH_COOKIE_NAME: web.refresh_token}
    )

    assert response.status_code == 200
    assert await _revokes(fake_auth) == []
    assert await _token(db_session) is not None
    assert await redis_client.exists(ACCESS_KEY) == 1


async def test_logout_of_the_last_session_revokes_the_grant_once(
    real_client: AsyncClient,
    async_engine,
    db_session,
    redis_client,
    bound_user,
    fake_auth: FakeAuth,
):
    web = await open_session(async_engine, redis_client, USER_ID)
    await redis_client.set(ACCESS_KEY, 'encrypted', ex=3600)

    response = await real_client.get(
        '/auth/logout', cookies={REFRESH_COOKIE_NAME: web.refresh_token}
    )

    assert response.status_code == 200
    assert await _revokes(fake_auth) == [
        {'sub': BOUND_SUB, 'token_type_hint': 'refresh_token', 'known': True}
    ]
    assert await _token(db_session) is None
    assert await redis_client.exists(ACCESS_KEY) == 0


async def test_logout_keeps_the_borderless_browser_session(
    real_client: AsyncClient,
    redis_client,
    bound_user,
    fake_auth: FakeAuth,
):
    async with flow.fake_browser(fake_auth) as browser:
        signed_in = await flow.borderless_sign_in(
            real_client, browser, BOUND_SUB
        )
        assert signed_in.status_code == 307
        await real_client.get('/auth/logout')
        assert len(await _revokes(fake_auth)) == 1

        # Signing in again is one click: Borderless's session is intact.
        begin = await real_client.get('/auth/borderless/login')
        back = await browser.get(begin.headers['location'])
    assert back.status_code == 303
    assert 'code=' in back.headers['location']


async def test_revoking_the_last_device_revokes_the_grant(
    real_client: AsyncClient,
    async_engine,
    db_session,
    redis_client,
    bound_user,
    fake_auth: FakeAuth,
):
    current = await open_session(async_engine, redis_client, USER_ID)
    other = await open_session(async_engine, redis_client, USER_ID)

    # Another device: the current one is still open, nothing told.
    first = await real_client.delete(
        f'/users/me/sessions/{other.session_id}',
        cookies=_cookie(current.access_token),
    )
    assert first.status_code == 204
    assert await _revokes(fake_auth) == []

    # This device, the last one.
    last = await real_client.delete(
        f'/users/me/sessions/{current.session_id}',
        cookies=_cookie(current.access_token),
    )
    assert last.status_code == 204
    assert len(await _revokes(fake_auth)) == 1
    assert await _token(db_session) is None


async def test_deleting_the_account_revokes_the_grant(
    real_client: AsyncClient,
    async_engine,
    db_session,
    redis_client,
    bound_user,
    fake_auth: FakeAuth,
):
    current = await open_session(async_engine, redis_client, USER_ID)
    await open_session(
        async_engine,
        redis_client,
        USER_ID,
        client_type='cli',
        sign_in_method='cli_browser',
    )
    await redis_client.set(ACCESS_KEY, 'encrypted', ex=3600)

    response = await real_client.delete(
        '/users/me', cookies=_cookie(current.access_token)
    )

    assert response.status_code == 204
    assert await _revokes(fake_auth) == [
        {'sub': BOUND_SUB, 'token_type_hint': 'refresh_token', 'known': True}
    ]
    assert await redis_client.exists(ACCESS_KEY) == 0
    remaining = await db_session.scalars(select(BorderlessAccountModel))
    assert list(remaining) == []


async def test_a_failing_revoke_never_fails_the_logout(
    real_client: AsyncClient,
    async_engine,
    db_session,
    redis_client,
    bound_user,
    fake_auth: FakeAuth,
    monkeypatch,
):
    web = await open_session(async_engine, redis_client, USER_ID)
    calls: list[str] = []

    async def failing_post(*args, **kwargs):
        calls.append('revoke')
        raise OSError('borderless down')

    monkeypatch.setattr(fake_auth.oidc_client().http, 'post', failing_post)

    response = await real_client.get(
        '/auth/logout', cookies={REFRESH_COOKIE_NAME: web.refresh_token}
    )

    assert response.status_code == 200
    assert calls == ['revoke']
    assert await _token(db_session) is None


async def test_refresh_refusal_and_revoke_log_no_token_or_secret(
    real_client: AsyncClient,
    async_engine,
    db_session,
    redis_client,
    bound_user,
    fake_auth: FakeAuth,
    caplog,
):
    web = await open_session(async_engine, redis_client, USER_ID)
    other = await open_session(async_engine, redis_client, USER_ID)
    # Every refresh token the fake issued in this test, as applika held
    # them: the bound one, then the one its refresh rotated in.
    issued = [_decrypted(bound_user.encrypted_refresh_token)]
    with caplog.at_level(logging.DEBUG):
        # A refresh (rotates), a refusal (grant ended), a logout (revoke).
        await real_client.get(
            '/auth/refresh', cookies={REFRESH_COOKIE_NAME: web.refresh_token}
        )
        issued.append(_decrypted(await _token(db_session)))
        await redis_client.delete(ACCESS_KEY)
        await fake_auth.revoke_grants(BOUND_SUB)
        await real_client.get(
            '/auth/refresh', cookies={REFRESH_COOKIE_NAME: web.refresh_token}
        )
        await real_client.get(
            '/auth/logout', cookies={REFRESH_COOKIE_NAME: other.refresh_token}
        )

    text = '\n'.join(
        f'{r.getMessage()} {getattr(r, "extra_data", "")}'
        for r in caplog.records
        if r.name == 'app' or r.name.startswith('app.')
    )
    assert 'invalid_grant' in text  # the OAuth error is logged ...
    assert issued[0] != issued[1]
    for token in issued:
        assert await fake_auth.token_known(token)
    for secret in (
        *issued,
        *_seed_tokens(),
        BORDERLESS_CONFIG['client']['client_secret'],
        web.refresh_token,
        other.refresh_token,
    ):
        assert secret not in text  # ... never a token or the secret
    assert 'eyJ' not in text
