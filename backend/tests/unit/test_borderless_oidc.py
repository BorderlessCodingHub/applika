"""``BorderlessOidcClient`` (ADR-0026 §1-§4, §8, §10) on canned Borderless
replies (ADR-0030 §2): authorize parameters, discovery, id_token
verification (EdDSA only, issuer, audience, expiry, nonce, signature,
keys), the code exchange with HTTP Basic and PKCE, the refresh grant's
outcomes, best-effort revocation, and no secret or token in a ``repr`` or
a log. No test here starts or calls the fake Borderless; the integration
tests run the same client against it over HTTP."""

import base64
import json
import logging
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from app.application.services import borderless_oidc
from app.application.services.borderless_oidc import (
    BorderlessGrantEnded,
    BorderlessNotConfigured,
    BorderlessOidcClient,
    BorderlessRejected,
    BorderlessUnavailable,
)
from app.config.settings import envs
from tests.borderless_canned import (
    CLIENT_ID,
    CLIENT_SECRET,
    DISCOVERY,
    ISSUER,
    JWKS,
    KID,
    REDIRECT_URI,
    REVOKE,
    TOKEN,
    USER,
    CannedBorderless,
    Route,
    claims,
    delayed,
    discovery,
    form,
    grant,
    id_token,
    in_turn,
    jwks,
    oauth_error,
    timeout,
    unreachable,
)

VERIFIER = 'v' * 43
NONCE = 'nonce-1'
CODE = 'the-code'


@pytest.fixture
def canned() -> CannedBorderless:
    return CannedBorderless()


@pytest.fixture
def client(canned: CannedBorderless) -> BorderlessOidcClient:
    return canned.client()


async def test_the_default_client_reaches_no_borderless(oidc_client):
    """Every app in a test gets this client unless the test brings
    Borderless: nothing answers it."""
    with pytest.raises(BorderlessUnavailable) as raised:
        await oidc_client.discovery()
    assert isinstance(raised.value.__cause__, httpx.ConnectError)
    assert str(raised.value.__cause__) == 'no Borderless in this test'


# --------------------------------------------------------------------------
# Discovery and the authorize URL
# --------------------------------------------------------------------------


async def test_discovery_is_read_once_and_cached(client, canned):
    first = await client.discovery()
    second = await client.discovery()

    assert first is second
    assert first.issuer == ISSUER
    assert first.token_endpoint == f'{ISSUER}{TOKEN}'
    assert len(canned.to(DISCOVERY)) == 1


async def test_discovery_naming_another_issuer_is_unavailable(client, canned):
    canned.routes[DISCOVERY] = httpx.Response(
        200, json=discovery(issuer='https://evil.example.test/api/auth')
    )
    with pytest.raises(BorderlessUnavailable):
        await client.discovery()


@pytest.mark.parametrize(
    'answer',
    [
        httpx.Response(503),
        httpx.Response(200, text='not json'),
        httpx.Response(200, json={'issuer': ISSUER}),
    ],
)
async def test_unreadable_discovery_is_unavailable(client, canned, answer):
    canned.routes[DISCOVERY] = answer
    with pytest.raises(BorderlessUnavailable):
        await client.discovery()


@pytest.mark.parametrize(
    'over',
    [
        {'code_challenge_methods_supported': ['plain']},
        {'id_token_signing_alg_values_supported': ['RS256']},
    ],
)
async def test_discovery_without_s256_or_eddsa_is_unavailable(
    client, canned, over
):
    canned.routes[DISCOVERY] = httpx.Response(200, json=discovery(**over))
    with pytest.raises(BorderlessUnavailable):
        await client.discovery()


async def test_discovery_unreachable_is_unavailable(client, canned):
    canned.routes[DISCOVERY] = unreachable()
    with pytest.raises(BorderlessUnavailable):
        await client.discovery()


async def test_not_configured(client, monkeypatch):
    monkeypatch.setattr(envs, 'BORDERLESS_CLIENT_SECRET', None)
    assert client.is_configured() is False
    with pytest.raises(BorderlessNotConfigured):
        await client.discovery()


async def test_authorize_url_carries_the_whole_request(client):
    url = client.authorize_url(
        await client.discovery(),
        state='the-state',
        nonce='the-nonce',
        challenge='the-challenge',
    )

    assert url.startswith(f'{ISSUER}/oauth2/authorize?')
    assert 'scope=openid%20profile%20email%20offline_access' in url
    params = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    expected = {
        'response_type': 'code',
        'client_id': CLIENT_ID,
        'redirect_uri': REDIRECT_URI,
        'scope': 'openid profile email offline_access',
        'state': 'the-state',
        'nonce': 'the-nonce',
        'code_challenge': 'the-challenge',
        'code_challenge_method': 'S256',
    }
    # No ``prompt``: a sign-in reuses the Borderless browser session.
    assert params == expected


# --------------------------------------------------------------------------
# id_token verification
# --------------------------------------------------------------------------


async def test_a_good_id_token_gives_the_identity(client):
    identity = await client.verify_id_token(
        id_token(claims(USER, NONCE)), NONCE
    )
    assert identity.sub == USER
    assert identity.email == 'e2e-user@e2e.applika.dev'
    assert identity.email_verified is True
    assert identity.name == 'e2e-user'
    assert identity.preferred_username == 'e2e-user'
    assert identity.membership == 'PSP'


async def test_a_refreshed_id_token_has_no_nonce_to_check(client):
    raw = id_token(claims(USER))
    assert (await client.verify_id_token(raw, None)).sub == USER


def _unsigned(payload: dict) -> str:
    """``alg: none`` under the canned key's id: only the algorithm pin
    refuses it."""

    def part(data: dict) -> str:
        raw = json.dumps(data).encode()
        return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()

    return f'{part({"alg": "none", "kid": KID})}.{part(payload)}.'


@pytest.mark.parametrize(
    'make',
    [
        pytest.param(lambda: _unsigned(claims(USER, NONCE)), id='alg-none'),
        pytest.param(
            lambda: id_token(claims(USER, NONCE), key='x' * 32, alg='HS256'),
            id='hs256',
        ),
        pytest.param(
            lambda: id_token(
                claims(USER, NONCE, iss='https://evil.example.test/api/auth')
            ),
            id='issuer',
        ),
        pytest.param(
            lambda: id_token(claims(USER, NONCE, aud='other-client')),
            id='audience',
        ),
        pytest.param(
            lambda: id_token(claims(USER, NONCE, exp=int(time.time()) - 120)),
            id='expired',
        ),
        pytest.param(
            lambda: id_token(claims(USER, 'other')),
            id='nonce',
        ),
        pytest.param(lambda: id_token(claims(USER)), id='no-nonce'),
        pytest.param(
            lambda: id_token(
                claims(USER, NONCE), key=Ed25519PrivateKey.generate()
            ),
            id='signature',
        ),
        pytest.param(
            lambda: id_token(claims(USER, NONCE, azp='other-client')),
            id='azp',
        ),
        pytest.param(
            lambda: id_token(claims(USER, NONCE, iat=None)), id='no-iat'
        ),
        pytest.param(
            lambda: id_token(claims(USER, NONCE, email=None)), id='no-email'
        ),
        pytest.param(lambda: 'not.a.jwt', id='garbage'),
    ],
)
async def test_an_id_token_that_does_not_verify_is_rejected(client, make):
    with pytest.raises(BorderlessRejected):
        await client.verify_id_token(make(), NONCE)


async def test_the_audience_may_be_a_list_with_a_matching_azp(client):
    raw = id_token(claims(USER, NONCE, aud=[CLIENT_ID, 'other'], azp=CLIENT_ID))
    assert (await client.verify_id_token(raw, NONCE)).sub == USER


async def test_an_unknown_key_refetches_the_jwks_at_most_once_a_minute(
    client, canned
):
    await client.verify_id_token(id_token(claims(USER, NONCE)), NONCE)
    assert len(canned.to(JWKS)) == 1

    # Borderless rotates its key: the old one leaves the JWKS.
    rotated_key = Ed25519PrivateKey.generate()
    canned.routes[JWKS] = httpx.Response(
        200, json=jwks((rotated_key, 'rotated'))
    )
    rotated = id_token(
        claims(USER, NONCE), key=rotated_key, headers={'kid': 'rotated'}
    )

    # Within the minute: no second fetch, refused.
    with pytest.raises(BorderlessRejected):
        await client.verify_id_token(rotated, NONCE)
    assert len(canned.to(JWKS)) == 1

    # A minute later: one refetch finds the new key.
    client._jwks_at -= 61
    assert (await client.verify_id_token(rotated, NONCE)).sub == USER
    assert len(canned.to(JWKS)) == 2

    # A key no JWKS names, after that refetch: refused, no third fetch.
    with pytest.raises(BorderlessRejected):
        await client.verify_id_token(
            id_token(claims(USER, NONCE), headers={'kid': 'unknown'}), NONCE
        )
    assert len(canned.to(JWKS)) == 2


# --------------------------------------------------------------------------
# The code exchange
# --------------------------------------------------------------------------


async def test_the_exchange_authenticates_and_proves_the_verifier(
    client, canned
):
    canned.routes[TOKEN] = grant(USER, NONCE)

    exchanged = await client.exchange(CODE, VERIFIER, NONCE)

    [request] = canned.to(TOKEN)
    expected = base64.b64encode(f'{CLIENT_ID}:{CLIENT_SECRET}'.encode())
    assert request.headers['authorization'] == f'Basic {expected.decode()}'
    assert form(request) == {
        'grant_type': 'authorization_code',
        'code': CODE,
        'redirect_uri': REDIRECT_URI,
        'code_verifier': VERIFIER,
    }
    assert exchanged.identity.sub == USER
    assert exchanged.access_token
    assert exchanged.refresh_token
    assert exchanged.expires_in == 3600


async def test_the_exchange_retries_once_on_a_5xx(client, canned):
    canned.routes[TOKEN] = in_turn(httpx.Response(502), grant(USER, NONCE))

    exchanged = await client.exchange(CODE, VERIFIER, NONCE)

    assert exchanged.identity.sub == USER
    assert len(canned.to(TOKEN)) == 2


async def test_the_exchange_retries_once_on_a_timeout(client, canned):
    canned.routes[TOKEN] = in_turn(timeout(), grant(USER, NONCE))
    exchanged = await client.exchange(CODE, VERIFIER, NONCE)
    assert exchanged.identity.sub == USER
    assert len(canned.to(TOKEN)) == 2


async def test_the_exchange_down_twice_is_unavailable(client, canned):
    canned.routes[TOKEN] = httpx.Response(503)
    with pytest.raises(BorderlessUnavailable):
        await client.exchange(CODE, VERIFIER, NONCE)
    assert len(canned.to(TOKEN)) == 2


async def test_a_refused_exchange_is_rejected_without_a_retry(client, canned):
    """A code Borderless refuses (spent, expired, another verifier)."""
    canned.routes[TOKEN] = oauth_error('invalid_grant')
    with pytest.raises(BorderlessRejected):
        await client.exchange(CODE, 'w' * 43, NONCE)
    assert len(canned.to(TOKEN)) == 1


async def test_an_exchange_with_another_nonce_is_rejected(client, canned):
    canned.routes[TOKEN] = grant(USER, NONCE)
    with pytest.raises(BorderlessRejected):
        await client.exchange(CODE, VERIFIER, 'another-nonce')


async def test_an_exchange_without_a_refresh_token_is_rejected(client, canned):
    canned.routes[TOKEN] = grant(USER, NONCE, with_refresh_token=False)
    with pytest.raises(BorderlessRejected):
        await client.exchange(CODE, VERIFIER, NONCE)


# --------------------------------------------------------------------------
# The refresh grant
# --------------------------------------------------------------------------


async def test_a_refresh_answers_the_grant_and_its_identity(client, canned):
    canned.routes[TOKEN] = grant(USER, borderless_membership='BASE')

    refreshed = await client.refresh('the-refresh-token', 1.0)

    [request] = canned.to(TOKEN)
    assert form(request) == {
        'grant_type': 'refresh_token',
        'refresh_token': 'the-refresh-token',
    }
    assert request.headers['authorization'].startswith('Basic ')
    assert refreshed.identity.sub == USER
    assert refreshed.identity.membership == 'BASE'
    assert refreshed.refresh_token not in (None, 'the-refresh-token')
    assert refreshed.expires_in == 3600


async def test_invalid_grant_ends_the_grant(client, canned):
    """Revoked, reused, or 30 days after the sign-in: Borderless answers
    ``invalid_grant``."""
    canned.routes[TOKEN] = oauth_error('invalid_grant')
    with pytest.raises(BorderlessGrantEnded):
        await client.refresh('the-refresh-token', 1.0)


@pytest.mark.parametrize(
    'answer',
    [
        httpx.Response(503),
        httpx.Response(429, headers={'Retry-After': '5'}),
        oauth_error('invalid_client', 401),
        oauth_error('invalid_request'),
    ],
)
async def test_any_other_refusal_is_unavailable_without_a_retry(
    client, canned, answer
):
    canned.routes[TOKEN] = answer
    with pytest.raises(BorderlessUnavailable):
        await client.refresh('the-refresh-token', 1.0)
    assert len(canned.to(TOKEN)) == 1


async def test_a_slow_refresh_is_unavailable(client, canned):
    canned.routes[TOKEN] = timeout()
    with pytest.raises(BorderlessUnavailable):
        await client.refresh('the-refresh-token', 0.5)


@pytest.mark.parametrize('endpoint', [DISCOVERY, JWKS, TOKEN])
async def test_the_whole_refresh_is_bounded_by_its_timeout(endpoint):
    """A cold client (no cached discovery or keys): a slow discovery, a
    slow JWKS or a slow token endpoint all end at the timeout (AC15)."""
    routes: dict[str, Route] = {
        DISCOVERY: httpx.Response(200, json=discovery()),
        JWKS: httpx.Response(200, json=jwks()),
        TOKEN: grant(USER),
    }
    routes[endpoint] = delayed(2.0, routes[endpoint])
    cold = CannedBorderless(routes).client()

    started = time.monotonic()
    with pytest.raises(BorderlessUnavailable):
        await cold.refresh('the-refresh-token', 0.3)

    assert time.monotonic() - started < 1.0


async def test_a_failed_discovery_refetch_keeps_the_last_good_document(
    client, canned
):
    good = canned.routes[DISCOVERY]
    first = await client.discovery()
    client._discovery_at -= envs.BORDERLESS_DISCOVERY_TTL_SECONDS + 1
    canned.routes[DISCOVERY] = httpx.Response(503)

    assert await client.discovery() is first
    assert await client.discovery() is first  # no refetch for a while
    assert len(canned.to(DISCOVERY)) == 2

    # Once the retry delay is over it tries again.
    client._discovery_at -= borderless_oidc.DISCOVERY_RETRY_SECONDS + 1
    canned.routes[DISCOVERY] = good
    assert (await client.discovery()).issuer == ISSUER
    assert len(canned.to(DISCOVERY)) == 3


async def test_a_refresh_without_a_new_refresh_token_keeps_the_old(
    client, canned
):
    canned.routes[TOKEN] = grant(USER, with_refresh_token=False)
    refreshed = await client.refresh('the-refresh-token', 1.0)
    assert refreshed.refresh_token is None


# --------------------------------------------------------------------------
# Revocation, best effort
# --------------------------------------------------------------------------


async def test_revoke_tells_borderless(client, canned):
    await client.revoke('the-refresh-token')

    [request] = canned.to(REVOKE)
    assert form(request) == {
        'token': 'the-refresh-token',
        'token_type_hint': 'refresh_token',
    }
    expected = base64.b64encode(f'{CLIENT_ID}:{CLIENT_SECRET}'.encode())
    assert request.headers['authorization'] == f'Basic {expected.decode()}'


@pytest.mark.parametrize('failure', ['status', 'network', 'no-endpoint'])
async def test_revoke_never_raises(client, canned, caplog, failure):
    if failure == 'no-endpoint':
        canned.routes[DISCOVERY] = httpx.Response(
            200, json=discovery(revocation_endpoint=None)
        )
    elif failure == 'network':
        canned.routes[REVOKE] = unreachable()
    else:
        canned.routes[REVOKE] = httpx.Response(500)

    with caplog.at_level(logging.WARNING, logger='app'):
        await client.revoke('secret-refresh-token')

    assert caplog.records
    assert all(
        'secret-refresh-token' not in record.getMessage()
        for record in caplog.records
    )


# --------------------------------------------------------------------------
# Nothing secret in a repr or a log
# --------------------------------------------------------------------------


async def test_no_secret_or_token_in_a_repr_or_a_log(client, canned, caplog):
    canned.routes[TOKEN] = in_turn(
        grant(USER, NONCE),  # the exchange
        grant(USER),  # a refresh
        oauth_error('invalid_grant'),  # the spent code, the reused token
    )
    with caplog.at_level(logging.DEBUG, logger='app'):
        exchanged = await client.exchange(CODE, VERIFIER, NONCE)
        refreshed = await client.refresh(exchanged.refresh_token or '', 1.0)
        with pytest.raises(BorderlessRejected):
            await client.exchange(CODE, VERIFIER, NONCE)  # spent
        with pytest.raises(BorderlessGrantEnded):
            await client.refresh(exchanged.refresh_token or '', 1.0)  # reused
        await client.revoke(refreshed.refresh_token or '')

    id_tokens = [
        a.json()['id_token'] for a in canned.replies(TOKEN) if a.is_success
    ]
    assert len(id_tokens) == 2
    secrets = [
        CLIENT_SECRET,
        CODE,
        VERIFIER,
        exchanged.access_token,
        exchanged.refresh_token or '',
        refreshed.access_token,
        refreshed.refresh_token or '',
        *id_tokens,
    ]
    text = '\n'.join(record.getMessage() for record in caplog.records)
    assert caplog.records  # the refusals were logged ...
    for secret in secrets:
        assert secret not in text  # ... without a secret
        assert secret not in repr(exchanged)
        assert secret not in repr(refreshed)
    assert 'invalid_grant' in text  # the OAuth error is
