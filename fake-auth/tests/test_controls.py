"""The ``/__fake`` controls: everything a test once did to the fake inside
its process, over HTTP (ADR-0030 §4). No control lists token values, and
nothing they answer carries a token, a client secret or a password."""

import json

import pytest
from fastapi.testclient import TestClient

from fake_auth.app import create_app
from fake_auth.provider import FakeBorderless
from tests.flow import (
    BASE,
    CLIENT_SECRET,
    CONFIG,
    ISSUER,
    SEEDED_TOKEN,
    USER,
    authorize_params,
    basic,
    claims_of,
    grant,
    refresh,
    sign_in,
)

PASSWORDS = [account['password'] for account in CONFIG['accounts']]
SEEDS = [
    account['seedRefreshToken']
    for account in CONFIG['accounts']
    if 'seedRefreshToken' in account
]


def assert_no_secret(text: str, *tokens: str) -> None:
    for secret in (CLIENT_SECRET, *PASSWORDS, *SEEDS, *tokens):
        assert secret not in text


# --------------------------------------------------------------------------
# Accounts
# --------------------------------------------------------------------------


def test_the_accounts_read_without_a_password_or_seed(client) -> None:
    response = client.get('/__fake/accounts')
    accounts = response.json()['accounts']

    assert response.status_code == 200
    assert [a['sub'] for a in accounts] == [
        a['sub'] for a in CONFIG['accounts']
    ]
    assert accounts[0] == {
        'sub': USER,
        'email': 'e2e-user@e2e.applika.dev',
        'name': 'e2e-user',
        'preferred_username': 'e2e-user',
        'email_verified': True,
        'membership': 'PSP',
    }
    for account in accounts:
        assert 'password' not in account
        assert 'seedRefreshToken' not in account
    assert_no_secret(response.text)


def test_an_added_account_signs_in_and_reads_back(client) -> None:
    response = client.post(
        '/__fake/accounts',
        json={
            'sub': 'bl-42',
            'email': 'someone@example.test',
            'membership': 'BASE',
            'name': 'Someone',
            'preferred_username': 'someone',
        },
    )

    assert response.status_code == 201
    assert response.json() == {
        'sub': 'bl-42',
        'email': 'someone@example.test',
        'name': 'Someone',
        'preferred_username': 'someone',
        'email_verified': True,
        'membership': 'BASE',
    }
    subs = [a['sub'] for a in client.get('/__fake/accounts').json()['accounts']]
    assert subs[-1] == 'bl-42'
    claims = claims_of(client, grant(client, 'bl-42')['id_token'])
    assert claims['email'] == 'someone@example.test'
    assert claims['borderless_membership'] == 'BASE'
    page = client.get(
        f'{ISSUER}/oauth2/authorize', params=authorize_params(prompt='login')
    )
    assert 'value="bl-42">someone@example.test</button>' in page.text


def test_an_added_account_takes_its_defaults(client) -> None:
    response = client.post(
        '/__fake/accounts',
        json={'sub': 'bl-min', 'email': 'min@example.test', 'extra': 1},
    )
    body = response.json()

    assert response.status_code == 201
    assert body['email_verified'] is True
    assert body['membership'] is None
    assert body['name'] is None
    assert 'extra' not in body
    claims = claims_of(client, grant(client, 'bl-min')['id_token'])
    assert 'borderless_membership' not in claims


def test_an_unverified_added_account(client) -> None:
    client.post(
        '/__fake/accounts',
        json={
            'sub': 'bl-unverified',
            'email': 'u@example.test',
            'email_verified': False,
        },
    )
    claims = claims_of(client, grant(client, 'bl-unverified')['id_token'])
    assert claims['email_verified'] is False


def test_adding_an_existing_account_is_409(client) -> None:
    response = client.post(
        '/__fake/accounts', json={'sub': USER, 'email': 'other@example.test'}
    )
    assert response.status_code == 409
    assert response.json() == {'error': 'account_exists'}
    accounts = client.get('/__fake/accounts').json()['accounts']
    assert accounts[0]['email'] == 'e2e-user@e2e.applika.dev'


@pytest.mark.parametrize(
    'body',
    [
        b'',
        b'not json',
        b'[1, 2]',
        b'{"email": "a@example.test"}',
        b'{"sub": "bl-1"}',
        b'{"sub": "", "email": "a@example.test"}',
        b'{"sub": "bl-1", "email": ""}',
        b'{"sub": 1, "email": "a@example.test"}',
        b'{"sub": "bl-1", "email": "a@example.test", "email_verified": "no"}',
        b'{"sub": "bl-1", "email": "a@example.test", "membership": 3}',
    ],
)
def test_a_bad_new_account_is_400(client, body) -> None:
    response = client.post('/__fake/accounts', content=body)
    assert response.status_code == 400
    assert response.json() == {'error': 'invalid_request'}


def test_the_account_control_ignores_other_fields(client) -> None:
    response = client.post(
        f'/__fake/accounts/{USER}',
        json={'sub': 'other', 'email': 'x@example.test', 'deny': True},
    )
    body = response.json()

    assert response.status_code == 200
    assert body['sub'] == USER
    assert body['email'] == 'e2e-user@e2e.applika.dev'
    assert body['deny'] is True
    assert_no_secret(response.text)


def test_membership_null_drops_the_claim(client) -> None:
    client.post(f'/__fake/accounts/{USER}', json={'membership': None})
    claims = claims_of(client, grant(client)['id_token'])
    assert 'borderless_membership' not in claims


def test_refusal_on_demand(client) -> None:
    client.post(f'/__fake/accounts/{USER}', content=b'{"deny": true}')
    response = sign_in(client)
    assert 'access_denied' in response.headers['location']

    client.post(f'/__fake/accounts/{USER}', json={'deny': False})
    assert 'code=' in sign_in(client).headers['location']


def test_a_lenient_body_changes_nothing(client) -> None:
    response = client.post(f'/__fake/accounts/{USER}', content=b'oops')
    assert response.status_code == 200
    assert response.json()['membership'] == 'PSP'


@pytest.mark.parametrize(
    'body',
    [
        {'email_verified': 'false'},
        {'email_verified': 0},
        {'email_verified': None},
        {'deny': 'yes'},
        {'deny': 1},
        {'deny': None},
        {'membership': 3},
        {'membership': ['PSP']},
        {'membership': True},
        {'membership': 'BASE', 'deny': 'true'},
    ],
)
def test_a_wrong_type_on_the_account_control_is_400(fake, client, body) -> None:
    before = dict(fake.accounts[USER])

    response = client.post(f'/__fake/accounts/{USER}', json=body)

    assert response.status_code == 400
    assert response.json() == {'error': 'invalid_request'}
    assert fake.accounts[USER] == before


def test_a_wrong_type_is_400_before_the_account_is_looked_up(client) -> None:
    response = client.post(
        '/__fake/accounts/nobody', json={'email_verified': 'false'}
    )
    assert response.status_code == 400


def test_a_key_left_out_changes_nothing_and_null_drops_the_claim(
    fake, client
) -> None:
    client.post(f'/__fake/accounts/{USER}', json={'email_verified': False})

    deny = client.post(f'/__fake/accounts/{USER}', json={'deny': True}).json()
    assert deny['membership'] == 'PSP'
    assert deny['email_verified'] is False
    assert deny['deny'] is True

    dropped = client.post(
        f'/__fake/accounts/{USER}', json={'membership': None, 'deny': False}
    )
    assert dropped.json()['membership'] is None
    assert dropped.json()['email_verified'] is False
    assert 'membership' in fake.accounts[USER]
    claims = claims_of(client, grant(client)['id_token'])
    assert 'borderless_membership' not in claims
    assert claims['email_verified'] is False


# --------------------------------------------------------------------------
# Grants and refresh tokens
# --------------------------------------------------------------------------


def test_issuing_a_refresh_token_for_an_account(client) -> None:
    response = client.post(f'/__fake/grants/{USER}')
    token = response.json()['refresh_token']

    assert response.status_code == 201
    assert len(token) >= 32
    refreshed = refresh(client, token)
    assert refreshed.status_code == 200
    assert claims_of(client, refreshed.json()['id_token'])['sub'] == USER


def test_issuing_a_chosen_refresh_token(client) -> None:
    response = client.post(
        f'/__fake/grants/{USER}', json={'refresh_token': 'bl-chosen-token'}
    )
    assert response.status_code == 201
    assert response.json() == {'refresh_token': 'bl-chosen-token'}
    assert refresh(client, 'bl-chosen-token').status_code == 200


@pytest.mark.parametrize('known', ['issued', 'seeded'])
def test_choosing_a_known_refresh_token_is_409(client, known) -> None:
    token = (
        client.post(f'/__fake/grants/{USER}').json()['refresh_token']
        if known == 'issued'
        else SEEDED_TOKEN
    )
    lookup = '/__fake/refresh-tokens/lookup'
    before = client.post(lookup, json={'refresh_token': token}).json()

    response = client.post(
        '/__fake/grants/e2e-borderless-admin', json={'refresh_token': token}
    )

    assert response.status_code == 409
    assert response.json() == {'error': 'token_exists'}
    assert_no_secret(response.text, token)
    # The token stays where it was: same grant, still usable by its owner.
    assert client.post(lookup, json={'refresh_token': token}).json() == before
    refreshed = refresh(client, token)
    assert refreshed.status_code == 200
    assert claims_of(client, refreshed.json()['id_token'])['sub'] == USER


def test_an_issued_grant_ends_with_the_account_grants(client) -> None:
    token = client.post(f'/__fake/grants/{USER}').json()['refresh_token']
    client.post(f'/__fake/grants/{USER}/revoke')
    assert refresh(client, token).json() == {'error': 'invalid_grant'}


@pytest.mark.parametrize(
    'body', [b'{"refresh_token": ""}', b'{"refresh_token": 12}']
)
def test_a_bad_grant_request_is_400(client, body) -> None:
    response = client.post(f'/__fake/grants/{USER}', content=body)
    assert response.status_code == 400
    assert response.json() == {'error': 'invalid_request'}


@pytest.mark.parametrize(
    'path', ['/__fake/grants/nobody', '/__fake/grants/nobody/revoke']
)
def test_grants_of_an_unknown_account_are_404(client, path) -> None:
    response = client.post(path)
    assert response.status_code == 404
    assert response.json() == {'error': 'unknown_account'}


def test_looking_up_a_refresh_token(client) -> None:
    tokens = grant(client)
    lookup = '/__fake/refresh-tokens/lookup'

    fresh = client.post(lookup, json={'refresh_token': tokens['refresh_token']})
    assert fresh.status_code == 200
    assert fresh.json() == {'sub': USER, 'used': False, 'revoked': False}
    assert_no_secret(fresh.text, tokens['refresh_token'])

    rotated = refresh(client, tokens['refresh_token']).json()
    assert client.post(
        lookup, json={'refresh_token': tokens['refresh_token']}
    ).json() == {'sub': USER, 'used': True, 'revoked': False}

    client.post(f'/__fake/grants/{USER}/revoke')
    assert client.post(
        lookup, json={'refresh_token': rotated['refresh_token']}
    ).json() == {'sub': USER, 'used': False, 'revoked': True}


def test_looking_up_an_unknown_refresh_token_is_404(client) -> None:
    response = client.post(
        '/__fake/refresh-tokens/lookup', json={'refresh_token': 'nope'}
    )
    assert response.status_code == 404
    assert response.json() == {'error': 'unknown_token'}


@pytest.mark.parametrize('body', [b'', b'{}', b'{"refresh_token": 3}'])
def test_a_bad_lookup_is_400(client, body) -> None:
    response = client.post('/__fake/refresh-tokens/lookup', content=body)
    assert response.status_code == 400
    assert response.json() == {'error': 'invalid_request'}


def test_a_seeded_token_is_known(client) -> None:
    response = client.post(
        '/__fake/refresh-tokens/lookup', json={'refresh_token': SEEDED_TOKEN}
    )
    assert response.json() == {'sub': USER, 'used': False, 'revoked': False}


# --------------------------------------------------------------------------
# Clock, log, reset, restart
# --------------------------------------------------------------------------


def test_the_clock_moves_and_answers_now(fake, client) -> None:
    before = fake.now()
    response = client.post('/__fake/clock', json={'advance_seconds': '30'})
    assert response.status_code == 200
    assert response.json()['now'] - before >= 30

    assert client.post('/__fake/clock').status_code == 200


@pytest.mark.parametrize(
    'seconds', ['soon', None, [1], 'nan', 'NaN', 'inf', '-Infinity']
)
def test_a_bad_clock_move_is_400(fake, client, seconds) -> None:
    response = client.post('/__fake/clock', json={'advance_seconds': seconds})
    assert response.status_code == 400
    assert response.json() == {'error': 'invalid_request'}
    assert fake.offset == 0


@pytest.mark.parametrize('literal', ['NaN', 'Infinity', '-Infinity', '1e999'])
def test_a_non_finite_clock_move_is_400(fake, client, literal) -> None:
    # Python's JSON reader takes these literals (and 1e999 overflows to
    # infinity); the clock must not, or `now` is no longer valid JSON.
    response = client.post(
        '/__fake/clock', content=f'{{"advance_seconds": {literal}}}'
    )
    assert response.status_code == 400
    assert response.json() == {'error': 'invalid_request'}
    assert fake.offset == 0
    now = client.post('/__fake/clock', json={'advance_seconds': 0})
    assert json.loads(now.text, parse_constant=_no_constant)['now'] > 0


def _no_constant(name: str) -> float:
    raise AssertionError(f'{name} in a JSON answer')


def test_the_log_and_every_answer_stay_free_of_secrets(client) -> None:
    tokens = grant(client)
    rotated = refresh(client, tokens['refresh_token']).json()
    issued = client.post(f'/__fake/grants/{USER}').json()['refresh_token']
    client.post(f'/__fake/grants/{USER}/revoke')
    revoked = client.post(
        f'{ISSUER}/oauth2/revoke',
        data={'token': rotated['refresh_token']},
        headers={'Authorization': basic()},
    )
    assert revoked.status_code == 200
    client.post('/__fake/clock', json={'advance_seconds': 1})

    secrets = (
        tokens['refresh_token'],
        tokens['access_token'],
        tokens['id_token'],
        rotated['refresh_token'],
        issued,
    )
    log = client.get('/__fake/log')
    assert log.status_code == 200
    assert set(log.json()) == {
        'authorize',
        'grants',
        'token_errors',
        'revokes',
        'control_revokes',
    }
    assert log.json()['revokes'] == [
        {'sub': USER, 'token_type_hint': None, 'known': True}
    ]
    assert log.json()['control_revokes'] == [{'sub': USER, 'count': 3}]
    assert_no_secret(log.text, *secrets)
    assert_no_secret(client.get('/__fake/accounts').text, *secrets)


def test_a_reset_ends_every_grant_and_session(client) -> None:
    tokens = grant(client)
    issued = client.post(f'/__fake/grants/{USER}').json()['refresh_token']
    client.post(
        '/__fake/accounts', json={'sub': 'bl-1', 'email': 'a@example.test'}
    )

    response = client.post('/__fake/reset')

    assert response.status_code == 200
    assert response.json() == {'status': 'reset'}
    assert refresh(client, tokens['refresh_token']).json() == {
        'error': 'invalid_grant'
    }
    assert refresh(client, issued).status_code == 400
    # The browser's session is gone too: the page shows again.
    page = client.get(f'{ISSUER}/oauth2/authorize', params=authorize_params())
    assert page.status_code == 200
    subs = [a['sub'] for a in client.get('/__fake/accounts').json()['accounts']]
    assert 'bl-1' not in subs
    assert client.get('/__fake/log').json()['grants'] == {}


def test_a_restart_ends_every_grant(client) -> None:
    tokens = grant(client)

    # A restart is a new process: a new provider from the same config.
    restarted = TestClient(
        create_app(FakeBorderless(CONFIG, ISSUER)),
        base_url=BASE,
        follow_redirects=False,
    )
    assert refresh(restarted, tokens['refresh_token']).json() == {
        'error': 'invalid_grant'
    }
    assert json.dumps(restarted.get('/__fake/log').json()['grants']) == '{}'
