"""The fake Borderless of the backend integration tests, over HTTP
(ADR-0030 §2-§4).

testcontainers builds the image of the ``fake-auth`` project from its own
``Dockerfile`` (layer-cached after the first build) and starts one
container per test session (``fake_auth_container``,
``tests/integration/conftest.py``); ``fake_auth`` resets it before each
test that uses it. Nothing here imports the fake's code: the backend reads
one file of it, the end-to-end accounts (``fake-auth/data/accounts.json``:
the synthetic client and the e2e seed's refresh tokens), and builds its
image. Backend unit tests never come here: they answer with canned replies
(``tests/borderless_canned.py``).

The container's issuer is ``http://borderless.test/api/auth``, a host that
never resolves: ``FakeAuthTransport`` sends each request for it to the
container's mapped port, while the client keeps the issuer's URL, so every
URL the fake writes (discovery, redirects) is the issuer's and cookies key
on ``borderless.test``.
"""

import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from testcontainers.core.container import DockerContainer
from testcontainers.core.image import DockerImage
from testcontainers.core.wait_strategies import HttpWaitStrategy

from app.application.services.borderless_oidc import BorderlessOidcClient

FAKE_AUTH_DIR = Path(__file__).parents[2] / 'fake-auth'
# The one file of fake-auth the backend reads.
ACCOUNTS: dict[str, Any] = json.loads(
    (FAKE_AUTH_DIR / 'data' / 'accounts.json').read_text()
)
ISSUER_HOST = 'borderless.test'
ISSUER = f'http://{ISSUER_HOST}/api/auth'
IMAGE_TAG = 'applika-fake-auth:test'
PORT = 8081
STARTUP_TIMEOUT_SECONDS = 30


def start_fake_auth() -> DockerContainer:
    """Build the fake's image from ``fake-auth/`` and start it on the
    issuer ``ISSUER`` (the e2e page: no ``--page``). Answers once
    ``/health`` is 200, within 30 s. Without Docker it raises, as the
    database container does."""
    image = DockerImage(path=FAKE_AUTH_DIR, tag=IMAGE_TAG, clean_up=False)
    image.build()
    # Closes the build's Docker client; clean_up=False keeps the image, so
    # the next run reuses its layers.
    image.remove()
    container = (
        DockerContainer(IMAGE_TAG)
        .with_exposed_ports(PORT)
        .with_command(['--issuer', ISSUER])
        .waiting_for(
            HttpWaitStrategy(PORT, '/health')
            .for_status_code(200)
            .with_startup_timeout(STARTUP_TIMEOUT_SECONDS)
        )
    )
    return container.start()


def base_url(container: DockerContainer) -> str:
    """Where the test process reaches the started container."""
    host = container.get_container_host_ip()
    return f'http://{host}:{container.get_exposed_port(PORT)}'


class FakeAuthError(Exception):
    """A ``/__fake`` control refused (its answer never carries a token)."""


class FakeAuthTransport(httpx.AsyncBaseTransport):
    """Sends every request for ``borderless.test`` to the container. The
    request the client keeps, and its cookie jar reads, still names the
    issuer's host; any other host is refused, as no network would answer
    it."""

    def __init__(self, url: str) -> None:
        self._target = httpx.URL(url)
        self._inner = httpx.AsyncHTTPTransport()

    async def handle_async_request(
        self, request: httpx.Request
    ) -> httpx.Response:
        if request.url.host != ISSUER_HOST:
            raise httpx.ConnectError(
                f'{request.url.host} is not the fake Borderless',
                request=request,
            )
        forwarded = httpx.Request(
            request.method,
            request.url.copy_with(
                scheme=self._target.scheme,
                host=self._target.host,
                port=self._target.port,
            ),
            headers=request.headers,
            stream=request.stream,
            extensions=request.extensions,
        )
        return await self._inner.handle_async_request(forwarded)

    async def aclose(self) -> None:
        await self._inner.aclose()


class FakeAuth:
    """The fake Borderless of one test, driven through its ``/__fake``
    controls over HTTP (``fake-auth/README.md``). No control lists token
    values: a test checks a refresh token it holds with ``token_known``."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.issuer = ISSUER
        self._controls = httpx.AsyncClient(base_url=url, timeout=10)
        self._oidc: BorderlessOidcClient | None = None

    async def _call(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> Any:
        response = await self._controls.request(
            method, f'/__fake{path}', json=body
        )
        if response.is_error:
            raise FakeAuthError(
                f'{method} /__fake{path} answered {response.status_code} '
                f'{response.text}'
            )
        return response.json()

    async def reset(self) -> None:
        """Accounts back to ``accounts.json``; every code, grant, browser
        session and the log gone; the clock back; seed tokens re-armed."""
        await self._call('POST', '/reset')

    async def accounts(self) -> dict[str, dict[str, Any]]:
        """Every account by ``sub``, without passwords or seed tokens."""
        answer = await self._call('GET', '/accounts')
        return {account['sub']: account for account in answer['accounts']}

    async def add_account(
        self,
        sub: str,
        email: str,
        *,
        membership: str | None = None,
        email_verified: bool = True,
        name: str | None = None,
        preferred_username: str | None = None,
    ) -> dict[str, Any]:
        """An account beside the file's, until the next reset."""
        return await self._call(
            'POST',
            '/accounts',
            {
                'sub': sub,
                'email': email,
                'membership': membership,
                'email_verified': email_verified,
                'name': name,
                'preferred_username': preferred_username,
            },
        )

    async def set_account(self, sub: str, **changes: Any) -> dict[str, Any]:
        """``membership`` (``None`` drops the claim), ``email_verified``
        or ``deny`` (refuse the next sign-in)."""
        return await self._call(
            'POST', f'/accounts/{quote(sub, safe="")}', dict(changes)
        )

    async def issue_refresh_token(
        self, sub: str, token: str | None = None
    ) -> str:
        """The refresh token of a new grant of ``sub``, as if it had just
        signed in; ``token`` picks its value."""
        body = {} if token is None else {'refresh_token': token}
        answer = await self._call(
            'POST', f'/grants/{quote(sub, safe="")}', body
        )
        return answer['refresh_token']

    async def revoke_grants(self, sub: str) -> int:
        """End every grant of ``sub``: its next refresh is
        ``invalid_grant``."""
        answer = await self._call(
            'POST', f'/grants/{quote(sub, safe="")}/revoke'
        )
        return answer['revoked']

    async def advance(self, seconds: float) -> float:
        """Move the fake's clock; answers its new ``now``."""
        answer = await self._call(
            'POST', '/clock', {'advance_seconds': seconds}
        )
        return answer['now']

    async def log(self) -> dict[str, Any]:
        """What the fake saw: ``authorize``, ``grants`` by ``sub``,
        ``token_errors``, ``revokes``, ``control_revokes``."""
        return await self._call('GET', '/log')

    async def token_known(self, token: str) -> bool:
        """Whether the fake issued the refresh token the test holds."""
        response = await self._controls.post(
            '/__fake/refresh-tokens/lookup', json={'refresh_token': token}
        )
        if response.status_code not in (200, 404):
            raise FakeAuthError(
                f'POST /__fake/refresh-tokens/lookup answered '
                f'{response.status_code} {response.text}'
            )
        return response.status_code == 200

    def browser(self) -> httpx.AsyncClient:
        """A browser at Borderless: its cookie jar holds the fake's
        ``fake_bl_session``. Never follows a redirect."""
        return httpx.AsyncClient(transport=FakeAuthTransport(self.url))

    def oidc_client(self) -> BorderlessOidcClient:
        """applika's OpenID client on the fake: the same one on every call,
        the one ``fake_auth`` gives the app."""
        if self._oidc is None:
            self._oidc = BorderlessOidcClient(
                httpx.AsyncClient(transport=FakeAuthTransport(self.url))
            )
        return self._oidc

    async def aclose(self) -> None:
        await self._controls.aclose()
        if self._oidc is not None:
            await self._oidc.http.aclose()
