"""The sign-in round trip a client of the fake makes, for the tests.

Every account and credential is the synthetic ``data/accounts.json``.
"""

import base64
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2 as httpx
import jwt
from fastapi.testclient import TestClient

from fake_auth.provider import load_config, s256

PROJECT_DIR = Path(__file__).resolve().parents[1]
CONFIG = load_config(PROJECT_DIR / 'data' / 'accounts.json')
CLIENT_ID = CONFIG['client']['client_id']
CLIENT_SECRET = CONFIG['client']['client_secret']

BASE = 'http://borderless.test'
ISSUER = f'{BASE}/api/auth'
REDIRECT = CONFIG['client']['redirect_uris'][0]
USER = 'e2e-borderless-user'
USER_EMAIL = 'e2e-user@e2e.applika.dev'
USER_PASSWORD = 'e2e-user-password'
SEEDED_TOKEN = 'e2eseedtokenuser0000000000000001'
VERIFIER = 'v' * 43


def basic(client_id: str = CLIENT_ID, secret: str = CLIENT_SECRET) -> str:
    raw = f'{client_id}:{secret}'.encode()
    return 'Basic ' + base64.b64encode(raw).decode()


def authorize_params(**override: Any) -> dict[str, str]:
    verifier = override.pop('verifier', VERIFIER)
    params = {
        'response_type': 'code',
        'client_id': CLIENT_ID,
        'redirect_uri': REDIRECT,
        'scope': 'openid profile email offline_access',
        'state': 'state-1',
        'nonce': 'nonce-1',
        'code_challenge': s256(verifier),
        'code_challenge_method': 'S256',
    }
    params.update(override)
    return {k: v for k, v in params.items() if v is not None}


def answer(response: httpx.Response) -> dict[str, str]:
    """The query the fake sends the browser back with."""
    assert response.status_code == 303
    location = response.headers['location']
    assert location.startswith(REDIRECT)
    return {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}


def sign_in(
    client: TestClient, sub: str = USER, **override: Any
) -> httpx.Response:
    """The sign-in page, then the one-click account button, in a browser
    with no Borderless session yet."""
    client.cookies.clear()
    params = authorize_params(**override)
    page = client.get(f'{ISSUER}/oauth2/authorize', params=params)
    assert page.status_code == 200
    return client.post(
        f'{ISSUER}/oauth2/authorize', data={**params, 'account': sub}
    )


def code_for(
    client: TestClient, sub: str = USER, verifier: str = VERIFIER
) -> str:
    return answer(sign_in(client, sub, verifier=verifier))['code']


def exchange(
    client: TestClient,
    code: str,
    verifier: str = VERIFIER,
    *,
    redirect_uri: str = REDIRECT,
    auth: str | None = None,
) -> httpx.Response:
    return client.post(
        f'{ISSUER}/oauth2/token',
        data={
            'grant_type': 'authorization_code',
            'code': code,
            'redirect_uri': redirect_uri,
            'code_verifier': verifier,
        },
        headers={'Authorization': auth or basic()},
    )


def refresh(client: TestClient, token: str) -> httpx.Response:
    return client.post(
        f'{ISSUER}/oauth2/token',
        data={'grant_type': 'refresh_token', 'refresh_token': token},
        headers={'Authorization': basic()},
    )


def grant(client: TestClient, sub: str = USER) -> dict[str, Any]:
    response = exchange(client, code_for(client, sub))
    assert response.status_code == 200
    return response.json()


def claims_of(client: TestClient, id_token: str) -> dict[str, Any]:
    """The id_token's claims, verified on the fake's JWKS."""
    keys = jwt.PyJWKSet.from_dict(client.get(f'{ISSUER}/jwks').json())
    kid = jwt.get_unverified_header(id_token)['kid']
    return jwt.decode(
        id_token,
        keys[kid].key,
        algorithms=['EdDSA'],
        audience=CLIENT_ID,
        issuer=ISSUER,
    )
