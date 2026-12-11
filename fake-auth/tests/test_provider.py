"""The fake Borderless behaves like the provider Borderless specified:
PKCE, client authentication, exact redirect, single-use expiring codes,
rotation with reuse refusal, refusal on demand, the 30-day window on its
clock, the access-token life, the sign-in page and its session, the split
discovery, id_tokens that verify on its JWKS, and a reset that re-arms the
seeded refresh tokens. Each case of the standard-library fake's own tests,
over the FastAPI app.
"""

import json
import secrets
import socket
import threading
import time
from urllib.parse import urlencode

import httpx2 as httpx
import jwt
import pytest
import uvicorn
from fastapi.testclient import TestClient

from fake_auth.app import create_app
from fake_auth.provider import SESSION_COOKIE, FakeBorderless
from tests.flow import (
    BASE,
    CLIENT_ID,
    CLIENT_SECRET,
    CONFIG,
    ISSUER,
    REDIRECT,
    SEEDED_TOKEN,
    USER,
    USER_EMAIL,
    USER_PASSWORD,
    answer,
    authorize_params,
    basic,
    claims_of,
    code_for,
    exchange,
    grant,
    refresh,
    sign_in,
)

# --------------------------------------------------------------------------
# Discovery and keys
# --------------------------------------------------------------------------


def test_discovery_lives_under_the_issuer(client) -> None:
    response = client.get(f'{ISSUER}/.well-known/openid-configuration')
    doc = response.json()

    assert response.headers['content-type'] == 'application/json'
    assert doc['issuer'] == ISSUER
    assert doc['authorization_endpoint'] == f'{ISSUER}/oauth2/authorize'
    assert doc['token_endpoint'] == f'{ISSUER}/oauth2/token'
    assert doc['revocation_endpoint'] == f'{ISSUER}/oauth2/revoke'
    assert doc['jwks_uri'] == f'{ISSUER}/jwks'
    assert doc['code_challenge_methods_supported'] == ['S256']
    assert doc['id_token_signing_alg_values_supported'] == ['EdDSA']
    assert doc['token_endpoint_auth_methods_supported'] == [
        'client_secret_basic'
    ]
    assert 'userinfo_endpoint' not in doc


def test_discovery_splits_the_browser_host_from_the_api_host() -> None:
    fake = FakeBorderless(
        CONFIG,
        'http://borderless-fake:8081/api/auth',
        public_url='http://127.0.0.1:8181/',
    )
    doc = fake.discovery()

    assert doc['issuer'] == 'http://borderless-fake:8081/api/auth'
    assert (
        doc['authorization_endpoint']
        == 'http://127.0.0.1:8181/api/auth/oauth2/authorize'
    )
    assert (
        doc['token_endpoint']
        == 'http://borderless-fake:8081/api/auth/oauth2/token'
    )
    assert doc['jwks_uri'] == 'http://borderless-fake:8081/api/auth/jwks'


def test_the_id_token_verifies_on_its_jwks(client) -> None:
    tokens = grant(client)
    claims = claims_of(client, tokens['id_token'])

    assert jwt.get_unverified_header(tokens['id_token'])['alg'] == 'EdDSA'
    assert claims['sub'] == USER
    assert claims['nonce'] == 'nonce-1'
    assert claims['email'] == USER_EMAIL
    assert claims['email_verified'] is True
    assert claims['borderless_membership'] == 'PSP'
    assert claims['name'] == 'e2e-user'
    assert claims['preferred_username'] == 'e2e-user'
    assert claims['exp'] - claims['iat'] == 10 * 3600


def test_a_rotated_key_leaves_the_jwks(fake, client) -> None:
    old_kid = fake.kid
    new_kid = fake.rotate_key()

    keys = client.get(f'{ISSUER}/jwks').json()['keys']
    assert [k['kid'] for k in keys] == [new_kid]
    assert old_kid != new_kid
    assert keys[0]['kty'] == 'OKP'
    assert keys[0]['crv'] == 'Ed25519'


def test_health(client) -> None:
    response = client.get('/health')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}


def test_an_issuer_without_a_path_serves_at_the_root() -> None:
    fake = FakeBorderless(CONFIG, f'{BASE}/')
    client = TestClient(create_app(fake), base_url=BASE)

    doc = client.get('/.well-known/openid-configuration').json()
    assert doc['issuer'] == BASE
    assert doc['jwks_uri'] == f'{BASE}/jwks'
    assert client.get('/jwks').status_code == 200


# --------------------------------------------------------------------------
# Authorize: the sign-in page, its session and its refusals
# --------------------------------------------------------------------------


def test_the_sign_in_page_offers_a_form_and_the_accounts(client) -> None:
    page = client.get(f'{ISSUER}/oauth2/authorize', params=authorize_params())

    assert page.status_code == 200
    assert page.headers['content-type'] == 'text/html; charset=utf-8'
    assert 'name="email"' in page.text
    assert 'name="password"' in page.text
    for account in CONFIG['accounts']:
        assert account['email'] in page.text
        assert account['password'] not in page.text
        if 'seedRefreshToken' in account:
            assert account['seedRefreshToken'] not in page.text


def test_picking_an_account_returns_code_state_and_iss(client) -> None:
    response = sign_in(client)
    query = answer(response)

    assert set(query) == {'code', 'state', 'iss'}
    assert query['state'] == 'state-1'
    assert query['iss'] == ISSUER
    cookie = response.headers['set-cookie']
    assert cookie.startswith(f'{SESSION_COOKIE}=')
    assert cookie.endswith('; Path=/; HttpOnly')


def test_a_redirect_uri_with_a_query_keeps_it() -> None:
    config = json.loads(json.dumps(CONFIG))
    config['client']['redirect_uris'] = [f'{REDIRECT}?from=fake']
    client = TestClient(
        create_app(FakeBorderless(config, ISSUER)),
        base_url=BASE,
        follow_redirects=False,
    )
    params = authorize_params(redirect_uri=f'{REDIRECT}?from=fake')

    response = client.post(
        f'{ISSUER}/oauth2/authorize', data={**params, 'account': USER}
    )
    assert response.headers['location'].startswith(
        f'{REDIRECT}?from=fake&code='
    )


def test_email_and_password_sign_in(client) -> None:
    params = authorize_params()
    wrong = client.post(
        f'{ISSUER}/oauth2/authorize',
        data={**params, 'email': USER_EMAIL.upper(), 'password': 'nope'},
    )
    assert wrong.status_code == 401
    assert 'Invalid email or password' in wrong.text
    assert 'set-cookie' not in wrong.headers

    right = client.post(
        f'{ISSUER}/oauth2/authorize',
        data={
            **params,
            'email': f' {USER_EMAIL.upper()} ',
            'password': USER_PASSWORD,
        },
    )
    assert 'code' in answer(right)


@pytest.mark.parametrize('password', [None, '', 'anything'])
def test_an_account_without_a_password_never_signs_in_by_email(
    password,
) -> None:
    config = {
        **CONFIG,
        'accounts': [
            {'sub': 'no-password', 'email': 'np@example.test'},
            {'sub': 'empty', 'email': 'empty@example.test', 'password': ''},
        ],
    }
    client = TestClient(
        create_app(FakeBorderless(config, ISSUER)),
        base_url=BASE,
        follow_redirects=False,
    )
    form = {**authorize_params()}
    if password is not None:
        form['password'] = password
    for email in ('np@example.test', 'empty@example.test'):
        response = client.post(
            f'{ISSUER}/oauth2/authorize', data={**form, 'email': email}
        )
        assert response.status_code == 401
        assert 'set-cookie' not in response.headers
    # The one-click button still signs them in.
    response = client.post(
        f'{ISSUER}/oauth2/authorize',
        data={**authorize_params(), 'account': 'no-password'},
    )
    assert 'code' in answer(response)


def test_an_unknown_account_button_is_refused(client) -> None:
    response = client.post(
        f'{ISSUER}/oauth2/authorize',
        data={**authorize_params(), 'account': 'nobody'},
    )
    assert response.status_code == 401
    assert 'Invalid email or password' in response.text


def test_a_session_goes_straight_back_without_a_prompt(client) -> None:
    sign_in(client)

    again = client.get(
        f'{ISSUER}/oauth2/authorize', params=authorize_params(state='s2')
    )
    query = answer(again)
    assert query['state'] == 's2'
    assert 'code' in query
    assert 'set-cookie' not in again.headers


def test_prompt_login_always_shows_the_form(client) -> None:
    sign_in(client)

    page = client.get(
        f'{ISSUER}/oauth2/authorize', params=authorize_params(prompt='login')
    )
    assert page.status_code == 200
    assert 'name="password"' in page.text
    assert '<input type="hidden" name="prompt" value="login">' in page.text


def test_prompt_none_without_a_session_is_login_required(client) -> None:
    response = client.get(
        f'{ISSUER}/oauth2/authorize', params=authorize_params(prompt='none')
    )
    query = answer(response)
    assert query['error'] == 'login_required'
    assert query['state'] == 'state-1'
    assert response.content == b''


def test_prompt_none_with_a_session_goes_back_with_a_code(client) -> None:
    sign_in(client)

    response = client.get(
        f'{ISSUER}/oauth2/authorize', params=authorize_params(prompt='none')
    )
    assert 'code' in answer(response)
    assert response.content == b''


def test_a_denied_account_comes_back_access_denied(fake, client) -> None:
    fake.set_account(USER, {'deny': True})

    query = answer(sign_in(client))
    assert query['error'] == 'access_denied'
    assert query['error_description'] == 'The sign-in was refused'
    assert query['state'] == 'state-1'
    assert query['iss'] == ISSUER
    assert 'code' not in query


def test_a_denied_account_with_a_session_comes_back_access_denied(
    fake, client
) -> None:
    sign_in(client)
    fake.set_account(USER, {'deny': True})

    again = client.get(f'{ISSUER}/oauth2/authorize', params=authorize_params())
    assert answer(again)['error'] == 'access_denied'


@pytest.mark.parametrize(
    ('override', 'error'),
    [
        ({'response_type': 'token'}, 'unsupported_response_type'),
        ({'scope': 'profile email'}, 'invalid_scope'),
        ({'code_challenge_method': 'plain'}, 'invalid_request'),
        ({'code_challenge': None}, 'invalid_request'),
        ({'state': None}, 'invalid_request'),
    ],
)
def test_authorize_refuses_a_bad_request_back_to_the_client(
    client, override, error
) -> None:
    response = client.get(
        f'{ISSUER}/oauth2/authorize', params=authorize_params(**override)
    )
    assert answer(response)['error'] == error


@pytest.mark.parametrize(
    'override',
    [
        {'client_id': 'someone-else'},
        {'redirect_uri': 'http://127.0.0.1:8000/api/auth/borderless/other'},
        {'redirect_uri': REDIRECT + '/'},
    ],
)
def test_an_unknown_client_or_redirect_never_redirects(
    client, override
) -> None:
    for method in ('GET', 'POST'):
        params = {**authorize_params(**override), 'account': USER}
        if method == 'GET':
            response = client.get(f'{ISSUER}/oauth2/authorize', params=params)
        else:
            response = client.post(f'{ISSUER}/oauth2/authorize', data=params)
        assert response.status_code == 400
        assert 'location' not in response.headers


def test_both_registered_callbacks_are_accepted(client) -> None:
    for uri in CONFIG['client']['redirect_uris']:
        params = authorize_params(redirect_uri=uri)
        response = client.post(
            f'{ISSUER}/oauth2/authorize', data={**params, 'account': USER}
        )
        assert response.headers['location'].startswith(uri + '?code=')


# --------------------------------------------------------------------------
# Token: client authentication, PKCE, codes
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    'auth',
    [
        '',
        basic(secret='wrong-secret'),
        basic(client_id='someone-else'),
        'Bearer something',
        'Basic !!!not-base64',
        'Basic //79',
    ],
)
def test_the_token_endpoint_needs_http_basic(client, auth) -> None:
    code = code_for(client)
    response = client.post(
        f'{ISSUER}/oauth2/token',
        data={
            'grant_type': 'authorization_code',
            'code': code,
            'redirect_uri': REDIRECT,
            'code_verifier': 'v' * 43,
            'client_id': CLIENT_ID,
            'client_secret': CLIENT_SECRET,
        },
        headers={'Authorization': auth} if auth else {},
    )
    assert response.status_code == 401
    assert response.json() == {'error': 'invalid_client'}
    assert response.headers['www-authenticate'] == 'Basic realm="borderless"'


def test_the_code_exchange_answers_the_whole_grant(client) -> None:
    response = exchange(client, code_for(client))
    body = response.json()

    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    assert response.headers['pragma'] == 'no-cache'
    assert body['token_type'] == 'Bearer'
    assert body['expires_in'] == 3600
    assert body['scope'] == 'openid profile email offline_access'
    assert body['access_token']
    assert body['refresh_token']
    assert body['id_token']


def test_the_access_token_life_is_configurable() -> None:
    fake = FakeBorderless(CONFIG, ISSUER, access_ttl=2)
    client = TestClient(create_app(fake), follow_redirects=False)
    assert grant(client)['expires_in'] == 2


def test_pkce_needs_the_matching_verifier(client) -> None:
    verifier = secrets.token_urlsafe(48)
    code = code_for(client, verifier=verifier)

    wrong = exchange(client, code, secrets.token_urlsafe(48))
    assert wrong.status_code == 400
    assert wrong.json() == {'error': 'invalid_grant'}
    assert wrong.headers['cache-control'] == 'no-store'

    # The refused exchange spent the code.
    assert exchange(client, code, verifier).status_code == 400


def test_a_short_verifier_is_refused(client) -> None:
    code = code_for(client, verifier='short')
    assert exchange(client, code, 'short').status_code == 400


def test_a_code_is_single_use(client) -> None:
    code = code_for(client)

    assert exchange(client, code).status_code == 200
    again = exchange(client, code)
    assert again.status_code == 400
    assert again.json() == {'error': 'invalid_grant'}


def test_a_code_expires_after_sixty_seconds(fake, client) -> None:
    code = code_for(client)
    fake.advance(61)

    assert exchange(client, code).json() == {'error': 'invalid_grant'}


def test_a_code_needs_the_same_redirect_uri(client) -> None:
    code = code_for(client)
    other = CONFIG['client']['redirect_uris'][1]

    response = exchange(client, code, redirect_uri=other)
    assert response.json() == {'error': 'invalid_grant'}


def test_an_unknown_grant_type(client) -> None:
    response = client.post(
        f'{ISSUER}/oauth2/token',
        data={'grant_type': 'password'},
        headers={'Authorization': basic()},
    )
    assert response.status_code == 400
    assert response.json() == {'error': 'unsupported_grant_type'}


# --------------------------------------------------------------------------
# Refresh: rotation, reuse, refusal on demand, the 30 days
# --------------------------------------------------------------------------


def test_refresh_rotates_and_reads_the_current_membership(fake, client) -> None:
    first = grant(client)
    fake.set_account(USER, {'membership': 'BASE'})

    response = refresh(client, first['refresh_token'])
    body = response.json()

    assert response.status_code == 200
    assert body['refresh_token'] != first['refresh_token']
    claims = claims_of(client, body['id_token'])
    assert claims['borderless_membership'] == 'BASE'
    assert claims['sub'] == USER
    assert 'nonce' not in claims


def test_no_membership_means_no_claim(fake, client) -> None:
    fake.set_account(USER, {'membership': None})
    claims = claims_of(client, grant(client)['id_token'])
    assert 'borderless_membership' not in claims


def test_reuse_of_a_rotated_token_revokes_the_family(client) -> None:
    first = grant(client)
    second = refresh(client, first['refresh_token']).json()

    reused = refresh(client, first['refresh_token'])
    assert reused.json() == {'error': 'invalid_grant'}
    # The newest token of the family is refused too.
    assert refresh(client, second['refresh_token']).status_code == 400


def test_a_scripted_revoke_ends_every_grant_of_the_account(client) -> None:
    tokens = grant(client)
    other = grant(client, 'e2e-borderless-admin')

    response = client.post(f'/__fake/grants/{USER}/revoke')
    # The sign-in's grant and the seeded one.
    assert response.json() == {'revoked': 2}
    assert refresh(client, tokens['refresh_token']).json() == {
        'error': 'invalid_grant'
    }
    assert refresh(client, SEEDED_TOKEN).status_code == 400
    assert refresh(client, other['refresh_token']).status_code == 200


def test_refresh_works_thirty_days_after_the_sign_in(fake, client) -> None:
    tokens = grant(client)
    fake.advance(29 * 24 * 3600)
    tokens = refresh(client, tokens['refresh_token']).json()

    # Rotation does not restart the window: it counts from the sign-in.
    fake.advance(1 * 24 * 3600 + 1)
    expired = refresh(client, tokens['refresh_token'])
    assert expired.json() == {'error': 'invalid_grant'}


def test_the_clock_control_moves_the_fake_clock(fake, client) -> None:
    before = fake.now()
    response = client.post('/__fake/clock', json={'advance_seconds': 120})

    assert response.status_code == 200
    assert response.json()['now'] - before >= 120
    assert fake.now() - before >= 120


# --------------------------------------------------------------------------
# Revocation
# --------------------------------------------------------------------------


def test_revoke_needs_basic_and_ends_the_family(client) -> None:
    tokens = grant(client)
    form = {
        'token': tokens['refresh_token'],
        'token_type_hint': 'refresh_token',
    }

    refused = client.post(f'{ISSUER}/oauth2/revoke', data=form)
    assert refused.status_code == 401
    assert refused.json() == {'error': 'invalid_client'}

    response = client.post(
        f'{ISSUER}/oauth2/revoke',
        data=form,
        headers={'Authorization': basic()},
    )
    assert response.status_code == 200
    assert response.content == b''
    assert refresh(client, tokens['refresh_token']).status_code == 400

    log = client.get('/__fake/log').json()
    assert log['revokes'] == [
        {'sub': USER, 'token_type_hint': 'refresh_token', 'known': True}
    ]


def test_revoking_an_unknown_token_is_200(client) -> None:
    response = client.post(
        f'{ISSUER}/oauth2/revoke',
        data={'token': 'unknown'},
        headers={'Authorization': basic()},
    )
    assert response.status_code == 200
    assert client.get('/__fake/log').json()['revokes'] == [
        {'sub': None, 'token_type_hint': None, 'known': False}
    ]


# --------------------------------------------------------------------------
# Accounts, log, reset
# --------------------------------------------------------------------------


def test_the_account_control_changes_membership_and_flags(client) -> None:
    response = client.post(
        f'/__fake/accounts/{USER}',
        json={'membership': 'starter', 'email_verified': False},
    )
    body = response.json()

    assert response.status_code == 200
    assert body['membership'] == 'starter'
    assert body['email_verified'] is False
    assert 'password' not in body
    assert 'seedRefreshToken' not in body
    claims = claims_of(client, grant(client)['id_token'])
    assert claims['email_verified'] is False
    unknown = client.post('/__fake/accounts/nobody', json={})
    assert unknown.status_code == 404
    assert unknown.json() == {'error': 'unknown_account'}


def test_the_log_carries_no_secret(client) -> None:
    tokens = grant(client)
    refresh(client, tokens['refresh_token'])
    refresh(client, 'not-a-token')

    log = client.get('/__fake/log').json()
    text = json.dumps(log)

    assert log['authorize'][0]['code_challenge_method'] == 'S256'
    assert log['authorize'][0]['state'] == 'state-1'
    assert log['authorize'][0]['nonce'] == 'nonce-1'
    assert 'prompt' not in log['authorize'][0]
    assert [g['grant_type'] for g in log['grants'][USER]] == [
        'authorization_code',
        'refresh_token',
    ]
    assert log['token_errors'][-1]['error'] == 'invalid_grant'
    for secret in (
        CLIENT_SECRET,
        tokens['refresh_token'],
        tokens['access_token'],
        tokens['id_token'],
        USER_PASSWORD,
        SEEDED_TOKEN,
    ):
        assert secret not in text


def test_the_seeded_refresh_token_works_once_until_reset(client) -> None:
    first = refresh(client, SEEDED_TOKEN)
    assert first.status_code == 200
    assert refresh(client, SEEDED_TOKEN).status_code == 400

    reset = client.post('/__fake/reset')
    assert reset.status_code == 200
    again = refresh(client, SEEDED_TOKEN)
    assert again.status_code == 200
    log = client.get('/__fake/log').json()
    assert list(log['grants']) == [USER]


def test_a_test_account_and_its_issued_grant(fake, client) -> None:
    fake.add_account('bl-42', 'someone@example.test', membership='BASE')
    token = fake.issue_refresh_token('bl-42')

    response = refresh(client, token)
    assert response.status_code == 200
    claims = claims_of(client, response.json()['id_token'])
    assert claims['sub'] == 'bl-42'
    assert claims['email'] == 'someone@example.test'
    assert claims['borderless_membership'] == 'BASE'
    assert 'name' in claims

    client.post('/__fake/reset')
    assert 'bl-42' not in fake.accounts


def test_reset_restores_the_accounts_and_the_clock(fake, client) -> None:
    fake.set_account(USER, {'membership': 'FREE', 'deny': True})
    fake.advance(3600)
    client.post('/__fake/reset')

    assert fake.accounts[USER]['membership'] == 'PSP'
    assert not fake.accounts[USER].get('deny')
    assert fake.offset == 0


def test_unknown_paths_are_404(client) -> None:
    for method, url in (
        ('GET', f'{ISSUER}/oauth2/userinfo'),
        ('GET', f'{ISSUER}/oauth2/token'),
        ('GET', f'{ISSUER}/oauth2/revoke'),
        ('PUT', f'{ISSUER}/oauth2/authorize'),
        ('GET', '/__fake/reset'),
        ('POST', '/__fake/nothing'),
        ('POST', '/__fake/log'),
        ('GET', '/'),
        ('GET', '/docs'),
        ('GET', '/openapi.json'),
    ):
        response = client.request(method, url)
        assert response.status_code == 404, url
        assert response.json() == {'error': 'not_found'}, url


def test_a_trailing_slash_is_ignored(client) -> None:
    assert client.get('/health/').json() == {'status': 'ok'}
    assert client.get(f'{ISSUER}/jwks/').status_code == 200


# --------------------------------------------------------------------------
# Over a real socket
# --------------------------------------------------------------------------


def test_the_http_server_serves_the_same_provider() -> None:
    fake = FakeBorderless(CONFIG, 'http://127.0.0.1:1/api/auth')
    server = uvicorn.Server(
        uvicorn.Config(create_app(fake), access_log=False, log_level='error')
    )
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    thread = threading.Thread(
        target=server.run, kwargs={'sockets': [sock]}, daemon=True
    )
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        with httpx.Client(base_url=f'http://127.0.0.1:{port}') as http:
            assert http.get('/health').json() == {'status': 'ok'}
            doc = http.get('/api/auth/.well-known/openid-configuration')
            assert doc.json()['issuer'] == 'http://127.0.0.1:1/api/auth'
            params = urlencode(authorize_params())
            page = http.get(f'/api/auth/oauth2/authorize?{params}')
            assert page.status_code == 200
            assert page.headers['content-type'] == 'text/html; charset=utf-8'
            token = http.post(
                '/api/auth/oauth2/token',
                data={
                    'grant_type': 'refresh_token',
                    'refresh_token': SEEDED_TOKEN,
                },
                headers={'Authorization': basic()},
            )
            assert token.status_code == 200
            assert token.headers['cache-control'] == 'no-store'
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
