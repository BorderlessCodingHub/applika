"""Borderless as canned replies, for backend unit tests (ADR-0030 §2).

A unit test never starts or calls the fake Borderless: an
``httpx.MockTransport`` answers the provider's endpoints from canned
replies and records every request. Identity tokens are signed with a
throwaway Ed25519 key made in this test run (``KEY``, ``KID``). No PKCE
and no rotation logic: when an answer depends on what was sent, the test
writes the route as a callable of the request. The integration tests,
over HTTP against the real fake (``tests/fake_auth.py``), keep these
replies honest.

A route is one of:
- an ``httpx.Response``, answered (a fresh copy) on every call;
- a callable of the request, sync or async, which may raise as a network
  error does (``timeout()``, ``unreachable()``, ``delayed()``,
  ``in_turn()``: one route per call).
"""

import asyncio
import base64
import secrets
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import parse_qs

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
)

from app.application.services.borderless_oidc import (
    SCOPES,
    BorderlessOidcClient,
)
from tests.conftest import BORDERLESS_CONFIG, BORDERLESS_ISSUER

ISSUER = BORDERLESS_ISSUER
CLIENT_ID: str = BORDERLESS_CONFIG['client']['client_id']
CLIENT_SECRET: str = BORDERLESS_CONFIG['client']['client_secret']
REDIRECT_URI: str = BORDERLESS_CONFIG['client']['redirect_uris'][0]
USER = 'e2e-borderless-user'
ID_TOKEN_TTL_SECONDS = 600

KEY = Ed25519PrivateKey.generate()
KID = f'canned-{secrets.token_hex(4)}'

DISCOVERY = '/.well-known/openid-configuration'
JWKS = '/jwks'
TOKEN = '/oauth2/token'
REVOKE = '/oauth2/revoke'

Answer = httpx.Response | Awaitable[httpx.Response]
Route = httpx.Response | Callable[[httpx.Request], Answer]

_ACCOUNTS = {a['sub']: a for a in BORDERLESS_CONFIG['accounts']}


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def form(request: httpx.Request) -> dict[str, str]:
    """A form-encoded request body, one value per field."""
    return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}


# --------------------------------------------------------------------------
# Documents and tokens
# --------------------------------------------------------------------------


def discovery(**over: Any) -> dict[str, Any]:
    """Borderless's discovery document on ``ISSUER``; ``over`` replaces
    keys, ``None`` drops one."""
    doc: dict[str, Any] = {
        'issuer': ISSUER,
        'authorization_endpoint': f'{ISSUER}/oauth2/authorize',
        'token_endpoint': f'{ISSUER}{TOKEN}',
        'revocation_endpoint': f'{ISSUER}{REVOKE}',
        'jwks_uri': f'{ISSUER}{JWKS}',
        'response_types_supported': ['code'],
        'grant_types_supported': ['authorization_code', 'refresh_token'],
        'scopes_supported': SCOPES.split(),
        'id_token_signing_alg_values_supported': ['EdDSA'],
        'token_endpoint_auth_methods_supported': ['client_secret_basic'],
        'code_challenge_methods_supported': ['S256'],
    }
    doc.update(over)
    return {k: v for k, v in doc.items() if v is not None}


def jwk(signer: Ed25519PrivateKey = KEY, kid: str = KID) -> dict[str, str]:
    """The public half of ``signer`` as a JWK."""
    raw = signer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return {
        'kty': 'OKP',
        'crv': 'Ed25519',
        'x': _b64url(raw),
        'kid': kid,
        'alg': 'EdDSA',
        'use': 'sig',
    }


def jwks(*keys: tuple[Ed25519PrivateKey, str]) -> dict[str, Any]:
    """The key set; ``KEY`` under ``KID`` unless ``keys`` name others."""
    return {'keys': [jwk(key, kid) for key, kid in keys or ((KEY, KID),)]}


def claims(
    sub: str = USER, nonce: str | None = None, **over: Any
) -> dict[str, Any]:
    """The claims Borderless signs for ``sub`` (an e2e account's profile
    when ``sub`` is one), issued now to applika; ``over`` replaces claims,
    ``None`` drops one."""
    account = _ACCOUNTS.get(sub, {})
    issued = int(time.time())
    base: dict[str, Any] = {
        'iss': ISSUER,
        'sub': sub,
        'aud': CLIENT_ID,
        'iat': issued,
        'exp': issued + ID_TOKEN_TTL_SECONDS,
        'name': account.get('name'),
        'preferred_username': account.get('preferred_username'),
        'email': account.get('email', f'{sub}@borderless.test'),
        'email_verified': account.get('email_verified', True),
        'borderless_membership': account.get('membership'),
        'nonce': nonce,
    }
    base.update(over)
    return {k: v for k, v in base.items() if v is not None}


def id_token(
    payload: Mapping[str, Any],
    *,
    key: Any = KEY,
    alg: str = 'EdDSA',
    headers: Mapping[str, Any] | None = None,
) -> str:
    """``payload`` signed with ``key`` (``KEY`` by default) under
    ``KID``; ``headers`` replaces header fields."""
    return jwt.encode(
        dict(payload),
        key,
        algorithm=alg,
        headers={'kid': KID, **(headers or {})},
    )


def token_reply(
    sub: str = USER,
    nonce: str | None = None,
    *,
    with_refresh_token: bool = True,
    expires_in: int = 3600,
    **over: Any,
) -> dict[str, Any]:
    """A token endpoint's 200 body for ``sub``: fresh access and refresh
    tokens, and an id_token of ``claims(sub, nonce, **over)``."""
    body: dict[str, Any] = {
        'access_token': secrets.token_urlsafe(24),
        'token_type': 'Bearer',
        'expires_in': expires_in,
        'id_token': id_token(claims(sub, nonce, **over)),
        'scope': SCOPES,
    }
    if with_refresh_token:
        body['refresh_token'] = secrets.token_urlsafe(24)
    return body


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------


def grant(
    sub: str = USER, nonce: str | None = None, **kwargs: Any
) -> Callable[[httpx.Request], httpx.Response]:
    """A token route that grants ``sub`` on every call, each time with new
    tokens (``token_reply``'s arguments)."""
    return lambda request: httpx.Response(
        200, json=token_reply(sub, nonce, **kwargs)
    )


def oauth_error(error: str, status: int = 400) -> httpx.Response:
    """An OAuth refusal: ``invalid_grant``, ``invalid_client``…"""
    return httpx.Response(status, json={'error': error})


def timeout() -> Callable[[httpx.Request], httpx.Response]:
    """A route that times out."""

    def answer(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout('slow', request=request)

    return answer


def unreachable() -> Callable[[httpx.Request], httpx.Response]:
    """A route nobody answers."""

    def answer(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError('down', request=request)

    return answer


def delayed(
    seconds: float, route: Route
) -> Callable[[httpx.Request], Awaitable[httpx.Response]]:
    """``route``, answered ``seconds`` late."""

    async def answer(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(seconds)
        return await _answer(route, request)

    return answer


def in_turn(*routes: Route) -> Callable[[httpx.Request], Answer]:
    """``routes`` one per call, in order; the last one answers every call
    after that."""
    calls = [0]

    def answer(request: httpx.Request) -> Answer:
        route = routes[min(calls[0], len(routes) - 1)]
        calls[0] += 1
        return _answer(route, request)

    return answer


async def _answer(route: Route, request: httpx.Request) -> httpx.Response:
    if isinstance(route, httpx.Response):
        return httpx.Response(
            route.status_code, headers=route.headers, content=route.content
        )
    answer = route(request)
    if isinstance(answer, httpx.Response):
        return answer
    return await answer


class CannedBorderless:
    """Borderless's endpoints as canned replies. ``routes`` maps an
    endpoint (``DISCOVERY``, ``JWKS``, ``TOKEN``, ``REVOKE``) to its route;
    discovery, the JWKS of ``KEY`` and a 200 revocation are there unless
    replaced; the token endpoint answers only once a test sets it. Every
    request is recorded in ``requests``; ``replies(endpoint)`` are the
    answers an endpoint gave."""

    def __init__(self, routes: Mapping[str, Route] | None = None) -> None:
        self.routes: dict[str, Route] = {
            DISCOVERY: httpx.Response(200, json=discovery()),
            JWKS: httpx.Response(200, json=jwks()),
            REVOKE: httpx.Response(200),
        }
        self.routes.update(routes or {})
        self.requests: list[httpx.Request] = []
        self._answered: list[tuple[str, httpx.Response]] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def client(self) -> BorderlessOidcClient:
        """applika's OpenID client on these replies."""
        return BorderlessOidcClient(
            httpx.AsyncClient(transport=self.transport())
        )

    def to(self, endpoint: str) -> list[httpx.Request]:
        """The requests ``endpoint`` received, in order."""
        return [r for r in self.requests if r.url.path.endswith(endpoint)]

    def replies(self, endpoint: str) -> list[httpx.Response]:
        """The answers ``endpoint`` gave, in order (not the calls that
        raised)."""
        return [a for path, a in self._answered if path.endswith(endpoint)]

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        endpoint = next(
            (e for e in self.routes if request.url.path.endswith(e)), None
        )
        if endpoint is None:
            answer = httpx.Response(404, json={'error': 'not_found'})
        else:
            answer = await _answer(self.routes[endpoint], request)
        self._answered.append((request.url.path, answer))
        return answer
