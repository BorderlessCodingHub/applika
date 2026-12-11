"""The fake Borderless the integration tests drive (ADR-0030 §2-§4): one
container testcontainers builds from ``fake-auth/`` and starts itself,
reached over HTTP on the issuer ``http://borderless.test/api/auth``,
through its ``/__fake`` controls. Without Docker it does not start, as the
database container does not."""

import httpx
import pytest
from docker.errors import DockerException
from testcontainers.core.container import DockerContainer

from tests.conftest import BORDERLESS_CONFIG
from tests.fake_auth import (
    FAKE_AUTH_DIR,
    IMAGE_TAG,
    ISSUER,
    FakeAuth,
    FakeAuthError,
    base_url,
    start_fake_auth,
)

SEEDED = 'e2e-borderless-user'


async def test_the_run_builds_the_fake_from_its_project_and_starts_it(
    fake_auth_container: DockerContainer,
):
    assert (FAKE_AUTH_DIR / 'Dockerfile').is_file()
    wrapped = fake_auth_container.get_wrapped_container()
    assert IMAGE_TAG in wrapped.image.tags
    async with httpx.AsyncClient(
        base_url=base_url(fake_auth_container)
    ) as http:
        health = await http.get('/health')
    assert health.json() == {'status': 'ok'}


async def test_applika_reaches_the_fake_over_http_on_its_issuer(
    fake_auth: FakeAuth,
):
    discovery = await fake_auth.oidc_client().discovery()

    assert discovery.issuer == ISSUER
    assert discovery.token_endpoint == f'{ISSUER}/oauth2/token'
    assert discovery.jwks_uri == f'{ISSUER}/jwks'


async def test_the_browser_keeps_the_fake_session_on_the_issuer_host(
    fake_auth: FakeAuth,
):
    client = BORDERLESS_CONFIG['client']
    params = {
        'response_type': 'code',
        'client_id': client['client_id'],
        'redirect_uri': client['redirect_uris'][0],
        'scope': 'openid profile email offline_access',
        'state': 's',
        'nonce': 'n',
        'code_challenge': 'c' * 43,
        'code_challenge_method': 'S256',
    }
    async with fake_auth.browser() as browser:
        answer = await browser.post(
            f'{ISSUER}/oauth2/authorize', data={**params, 'account': SEEDED}
        )
        [cookie] = list(browser.cookies.jar)

    assert answer.status_code == 303
    assert answer.headers['location'].startswith(client['redirect_uris'][0])
    assert (cookie.name, cookie.domain) == (
        'fake_bl_session',
        'borderless.test',
    )


async def test_the_controls_answer_over_http(fake_auth: FakeAuth):
    added = await fake_auth.add_account('bl-new', 'new@example.com')
    token = await fake_auth.issue_refresh_token('bl-new')
    changed = await fake_auth.set_account('bl-new', membership='BASE')

    assert added['sub'] == 'bl-new'
    assert changed['membership'] == 'BASE'
    assert 'password' not in changed
    assert set(await fake_auth.accounts()) >= {SEEDED, 'bl-new'}
    assert await fake_auth.token_known(token) is True
    assert await fake_auth.token_known('never-issued') is False
    assert await fake_auth.revoke_grants('bl-new') == 1
    assert (await fake_auth.log())['control_revokes'] == [
        {'sub': 'bl-new', 'count': 1}
    ]
    with pytest.raises(FakeAuthError, match='409'):
        await fake_auth.issue_refresh_token(SEEDED, token)

    await fake_auth.reset()
    assert 'bl-new' not in await fake_auth.accounts()
    assert await fake_auth.token_known(token) is False


async def test_the_seed_tokens_are_known_after_a_reset(fake_auth: FakeAuth):
    for account in BORDERLESS_CONFIG['accounts']:
        if seed := account.get('seedRefreshToken'):
            assert await fake_auth.token_known(seed) is True


def test_without_docker_the_fake_does_not_start(monkeypatch):
    monkeypatch.setenv('DOCKER_HOST', 'unix:///nonexistent/docker.sock')
    with pytest.raises(DockerException):
        start_fake_auth()
