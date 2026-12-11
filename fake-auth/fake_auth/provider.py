"""The fake Borderless's state and the provider's rules, without HTTP.

Plays what Borderless gave applika, as a confidential client with PKCE:
accounts, single-use expiring codes, refresh tokens in families that rotate
and refuse reuse, refusal on demand, the browser sessions of the sign-in
page, a controllable clock, an Ed25519 signing key (EdDSA id_tokens) and a
log that never carries a password, a client secret or a token.

Imports nothing from applika's ``app``. Synthetic credentials only.
Thread-safe: every public method holds ``lock``, an ``RLock`` the routes
also hold around a whole request.
"""

import base64
import copy
import hashlib
import json
import secrets
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote_plus, urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
)

SESSION_COOKIE = 'fake_bl_session'
CODE_TTL_SECONDS = 60
ID_TOKEN_TTL_SECONDS = 10 * 3600
REFRESH_WINDOW_SECONDS = 30 * 24 * 3600
SCOPES = 'openid profile email offline_access'
# The authorize parameters the sign-in page carries on, and the log keeps.
AUTHORIZE_PARAMS = (
    'response_type',
    'client_id',
    'redirect_uri',
    'scope',
    'state',
    'nonce',
    'code_challenge',
    'code_challenge_method',
    'prompt',
)
# What an account holds that no answer ever carries.
_PRIVATE_FIELDS = ('password', 'seedRefreshToken')
# The fields the account control changes.
_CHANGEABLE = ('membership', 'email_verified', 'deny')
# Where the dev page's faces live (``routes/controls.py``).
AVATAR_PATH = '/__fake/avatars'


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def s256(verifier: str) -> str:
    """The PKCE S256 challenge of ``verifier`` (RFC 7636)."""
    return b64url(hashlib.sha256(verifier.encode()).digest())


def load_config(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding='utf-8'))


def public(account: Mapping[str, Any]) -> dict[str, Any]:
    """An account as the controls answer it: no password, no seed token."""
    return {k: v for k, v in account.items() if k not in _PRIVATE_FIELDS}


class FakeBorderless:
    """The provider's state, from ``config`` (``data/accounts.json``)."""

    def __init__(
        self,
        config: Mapping[str, Any],
        issuer: str,
        public_url: str | None = None,
        access_ttl: int = 3600,
    ) -> None:
        self.config = copy.deepcopy(dict(config))
        self.client: dict[str, Any] = self.config['client']
        self.issuer = issuer.rstrip('/')
        self.issuer_path = urlsplit(self.issuer).path.rstrip('/')
        self.public_url = (public_url or '').rstrip('/') or None
        self.access_ttl = int(access_ttl)
        # The accounts as the config holds them, by sub: what the dev page
        # compares a changed account with, and what "Undo" goes back to.
        self.file_accounts: dict[str, dict[str, Any]] = {
            account['sub']: account for account in self.config['accounts']
        }
        # The dev page turns this on: the id_token's ``picture`` is then the
        # face the fake draws for the sub (``avatar_url``).
        self.avatars = False
        self.lock = threading.RLock()
        self.rotate_key()
        self.reset()

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def rotate_key(self) -> str:
        """A new Ed25519 signing key under a new ``kid``; the old one is
        gone from the JWKS. Returns the new ``kid``."""
        with self.lock:
            self.key = Ed25519PrivateKey.generate()
            self.kid = f'fake-{secrets.token_hex(4)}'
            return self.kid

    def reset(self) -> None:
        """Back to the config: accounts, no session, code or grant, clock
        at real time, empty log; each ``seedRefreshToken`` armed again."""
        with self.lock:
            self.offset = 0.0
            self.accounts: dict[str, dict[str, Any]] = {
                account['sub']: copy.deepcopy(account)
                for account in self.config['accounts']
            }
            self.sessions: dict[str, str] = {}
            self.codes: dict[str, dict[str, Any]] = {}
            self.refresh_tokens: dict[str, dict[str, Any]] = {}
            self.families: dict[str, dict[str, Any]] = {}
            self.log: dict[str, Any] = {
                'authorize': [],
                'grants': {},
                'token_errors': [],
                'revokes': [],
                'control_revokes': [],
            }
            for account in self.accounts.values():
                seed = account.get('seedRefreshToken')
                if seed:
                    self.refresh_tokens[seed] = {
                        'family': self._new_family(account['sub']),
                        'used': False,
                    }

    def now(self) -> float:
        """The fake clock: real time plus every ``advance``."""
        return time.time() + self.offset

    def advance(self, seconds: float) -> float:
        """Move the fake clock; returns the new ``now``."""
        with self.lock:
            self.offset += float(seconds)
            return self.now()

    def add_account(
        self,
        sub: str,
        email: str,
        *,
        membership: str | None = None,
        email_verified: bool = True,
        name: str | None = None,
        preferred_username: str | None = None,
    ) -> dict[str, Any]:
        """An account beside the config's (gone at reset). Its password is
        random: nobody signs in with it by email and password."""
        with self.lock:
            self.accounts[sub] = {
                'sub': sub,
                'email': email,
                'password': secrets.token_urlsafe(12),
                'name': name,
                'preferred_username': preferred_username,
                'email_verified': email_verified,
                'membership': membership,
            }
            return public(self.accounts[sub])

    def issue_refresh_token(self, sub: str, token: str | None = None) -> str:
        """A refresh token of a new grant of ``sub``, started now on the
        fake clock, as if the account had just signed in (tests that bind
        a user directly in the database)."""
        with self.lock:
            value = token or secrets.token_urlsafe(32)
            self.refresh_tokens[value] = {
                'family': self._new_family(sub),
                'used': False,
            }
            return value

    def set_account(
        self, sub: str, changes: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Change ``membership``, ``email_verified`` or ``deny``; any other
        key is ignored."""
        with self.lock:
            account = self.accounts[sub]
            for name in _CHANGEABLE:
                if name in changes:
                    account[name] = changes[name]
            return public(account)

    def revoke_grants(self, sub: str) -> int:
        """End every grant of ``sub``: its next refresh is
        ``invalid_grant``."""
        with self.lock:
            revoked = 0
            for family in self.families.values():
                if family['sub'] == sub and not family['revoked']:
                    family['revoked'] = True
                    revoked += 1
            self.log['control_revokes'].append({'sub': sub, 'count': revoked})
            return revoked

    def public_accounts(self) -> list[dict[str, Any]]:
        with self.lock:
            return [public(account) for account in self.accounts.values()]

    def forget_session(self, session: str | None) -> bool:
        """Drop the browser session ``session`` (``fake_bl_session``); True
        when the fake knew it."""
        with self.lock:
            return self.sessions.pop(session or '', None) is not None

    def lookup_refresh_token(self, token: str) -> dict[str, Any] | None:
        """Facts about a refresh token the caller already holds: whose it
        is, whether it was spent and whether its grant ended. Never the
        token itself."""
        with self.lock:
            entry = self.refresh_tokens.get(token)
            if entry is None:
                return None
            family = self.families[entry['family']]
            return {
                'sub': family['sub'],
                'used': entry['used'],
                'revoked': family['revoked'],
            }

    def _new_family(self, sub: str) -> str:
        family = secrets.token_hex(8)
        self.families[family] = {
            'sub': sub,
            'started_at': self.now(),
            'revoked': False,
        }
        return family

    # ------------------------------------------------------------------
    # Discovery, keys, id_tokens
    # ------------------------------------------------------------------

    def jwks(self) -> dict[str, Any]:
        with self.lock:
            raw = self.key.public_key().public_bytes(
                Encoding.Raw, PublicFormat.Raw
            )
            return {
                'keys': [
                    {
                        'kty': 'OKP',
                        'crv': 'Ed25519',
                        'x': b64url(raw),
                        'kid': self.kid,
                        'alg': 'EdDSA',
                        'use': 'sig',
                    }
                ]
            }

    def discovery(self) -> dict[str, Any]:
        """The authorize endpoint on ``public_url`` + the issuer's path when
        given (the browser and the API reach the fake by different hosts in
        compose), every other endpoint on the issuer."""
        browser_base = (
            f'{self.public_url}{self.issuer_path}'
            if self.public_url
            else self.issuer
        )
        return {
            'issuer': self.issuer,
            'authorization_endpoint': f'{browser_base}/oauth2/authorize',
            'token_endpoint': f'{self.issuer}/oauth2/token',
            'revocation_endpoint': f'{self.issuer}/oauth2/revoke',
            'jwks_uri': f'{self.issuer}/jwks',
            'response_types_supported': ['code'],
            'grant_types_supported': ['authorization_code', 'refresh_token'],
            'subject_types_supported': ['public'],
            'scopes_supported': SCOPES.split(),
            'id_token_signing_alg_values_supported': ['EdDSA'],
            'token_endpoint_auth_methods_supported': ['client_secret_basic'],
            'code_challenge_methods_supported': ['S256'],
            'authorization_response_iss_parameter_supported': True,
            'claims_supported': [
                'sub',
                'name',
                'picture',
                'preferred_username',
                'email',
                'email_verified',
                'borderless_membership',
            ],
        }

    @property
    def browser_origin(self) -> str:
        """Where the browser reaches the fake: ``public_url``, or the
        issuer's scheme and host."""
        if self.public_url:
            return self.public_url
        parts = urlsplit(self.issuer)
        return f'{parts.scheme}://{parts.netloc}'

    def avatar_url(self, sub: str) -> str:
        """The face of ``sub``, as the browser reaches it."""
        return f'{self.browser_origin}{AVATAR_PATH}/{quote(sub, safe="")}.svg'

    def sign_id_token(self, claims: Mapping[str, Any]) -> str:
        with self.lock:
            return jwt.encode(
                dict(claims),
                self.key,
                algorithm='EdDSA',
                headers={'kid': self.kid},
            )

    def id_token_claims(
        self, sub: str, nonce: str | None = None
    ) -> dict[str, Any]:
        """The claims Borderless puts in an id_token. ``iat``/``exp`` use
        real time (applika checks them against its own clock)."""
        with self.lock:
            account = self.accounts[sub]
            issued = int(time.time())
            claims: dict[str, Any] = {
                'iss': self.issuer,
                'sub': sub,
                'aud': self.client['client_id'],
                'iat': issued,
                'exp': issued + ID_TOKEN_TTL_SECONDS,
                'name': account.get('name'),
                'picture': self.avatar_url(sub)
                if self.avatars
                else account.get('picture'),
                'preferred_username': account.get('preferred_username'),
                'email': account['email'],
                'email_verified': bool(account.get('email_verified', True)),
            }
            if account.get('membership') is not None:
                claims['borderless_membership'] = account['membership']
            if nonce is not None:
                claims['nonce'] = nonce
            return claims

    # ------------------------------------------------------------------
    # Authorize
    # ------------------------------------------------------------------

    def log_authorize(self, params: Mapping[str, str]) -> None:
        with self.lock:
            self.log['authorize'].append({
                k: params[k] for k in AUTHORIZE_PARAMS if k in params
            })

    def client_problem(self, params: Mapping[str, str]) -> str | None:
        """Why the sign-in cannot even go back to the client: an unknown
        client or a return address it never registered (exact match)."""
        if params.get('client_id') != self.client['client_id']:
            return 'Unknown client_id'
        if params.get('redirect_uri', '') not in self.client['redirect_uris']:
            return 'redirect_uri is not registered'
        return None

    @staticmethod
    def authorize_error(params: Mapping[str, str]) -> str | None:
        """The OAuth error a well-addressed but bad request goes back
        with: only ``code``, ``openid`` in the scope, PKCE S256, a state."""
        if params.get('response_type') != 'code':
            return 'unsupported_response_type'
        if 'openid' not in params.get('scope', '').split():
            return 'invalid_scope'
        if params.get('code_challenge_method') != 'S256' or not params.get(
            'code_challenge'
        ):
            return 'invalid_request'
        if not params.get('state'):
            return 'invalid_request'
        return None

    def session_sub(self, session: str | None) -> str | None:
        """Who the browser's ``fake_bl_session`` signed in as, if anyone."""
        with self.lock:
            return self.sessions.get(session or '')

    def authenticate(self, form: Mapping[str, str]) -> str | None:
        """The account the sign-in form picked: the one-click ``account``
        button, or email (any case) and password. An account without a
        password (the dev roster) never signs in by email and password."""
        with self.lock:
            chosen = form.get('account')
            if chosen:
                return chosen if chosen in self.accounts else None
            email = form.get('email', '').strip().lower()
            given = form.get('password', '').encode()
            if not given:
                return None
            for account in self.accounts.values():
                stored = account.get('password')
                if (
                    isinstance(stored, str)
                    and stored
                    and account['email'].lower() == email
                    and secrets.compare_digest(stored.encode(), given)
                ):
                    return account['sub']
            return None

    def open_session(self, sub: str) -> str:
        """A browser session of ``sub``; the value of its cookie."""
        with self.lock:
            session = secrets.token_urlsafe(24)
            self.sessions[session] = sub
            return session

    def issue_code(self, params: Mapping[str, str], sub: str) -> dict[str, str]:
        """What the browser goes back with: a code, or ``access_denied``
        when the account is set to refuse."""
        with self.lock:
            if self.accounts[sub].get('deny'):
                return {
                    'error': 'access_denied',
                    'error_description': 'The sign-in was refused',
                }
            code = secrets.token_urlsafe(32)
            self.codes[code] = {
                'sub': sub,
                'redirect_uri': params['redirect_uri'],
                'challenge': params['code_challenge'],
                'nonce': params.get('nonce'),
                'issued_at': self.now(),
                'used': False,
            }
            return {'code': code}

    def back(self, params: Mapping[str, str], answer: Mapping[str, str]) -> str:
        """The client's ``redirect_uri`` with the answer, the state and
        ``iss`` (RFC 9207) in its query."""
        query = dict(answer)
        if params.get('state'):
            query['state'] = params['state']
        query['iss'] = self.issuer
        url = params['redirect_uri']
        return f'{url}{"&" if "?" in url else "?"}{urlencode(query)}'

    # ------------------------------------------------------------------
    # Token and revocation
    # ------------------------------------------------------------------

    def client_ok(self, authorization: str) -> bool:
        """HTTP Basic client authentication (``client_secret_basic``)."""
        scheme, _, value = authorization.partition(' ')
        if scheme.lower() != 'basic':
            return False
        try:
            decoded = base64.b64decode(value.strip()).decode()
        except ValueError:
            return False
        client_id, _, client_secret = decoded.partition(':')
        return secrets.compare_digest(
            unquote_plus(client_id), self.client['client_id']
        ) and secrets.compare_digest(
            unquote_plus(client_secret), self.client['client_secret']
        )

    def token_error(
        self, grant_type: str, error: str, sub: str | None = None
    ) -> None:
        with self.lock:
            self.log['token_errors'].append({
                'grant_type': grant_type,
                'error': error,
                'sub': sub,
            })

    def exchange_code(self, form: Mapping[str, str]) -> dict[str, Any] | None:
        """The grant for a code, or None (logged ``invalid_grant``): a code
        works once, within 60 s, for its exact redirect_uri and with the
        verifier of its challenge."""
        grant = 'authorization_code'
        with self.lock:
            entry = self.codes.get(form.get('code', ''))
            if entry is None or entry['used']:
                return self._refused(grant)
            entry['used'] = True
            if self.now() - entry['issued_at'] > CODE_TTL_SECONDS:
                return self._refused(grant, entry['sub'])
            if form.get('redirect_uri') != entry['redirect_uri']:
                return self._refused(grant, entry['sub'])
            verifier = form.get('code_verifier', '')
            if not 43 <= len(verifier) <= 128 or not secrets.compare_digest(
                s256(verifier), entry['challenge']
            ):
                return self._refused(grant, entry['sub'])
            family = self._new_family(entry['sub'])
            return self._grant(grant, entry['sub'], family, entry['nonce'])

    def refresh(self, form: Mapping[str, str]) -> dict[str, Any] | None:
        """The next grant for a refresh token, or None (logged
        ``invalid_grant``). Each token works once; reusing a rotated one
        ends its whole family; a family lives 30 days from its sign-in."""
        grant = 'refresh_token'
        with self.lock:
            entry = self.refresh_tokens.get(form.get('refresh_token', ''))
            if entry is None:
                return self._refused(grant)
            family = self.families[entry['family']]
            if entry['used']:
                # Reuse of a rotated token: the whole family is revoked.
                family['revoked'] = True
                return self._refused(grant, family['sub'])
            if family['revoked']:
                return self._refused(grant, family['sub'])
            if self.now() - family['started_at'] > REFRESH_WINDOW_SECONDS:
                return self._refused(grant, family['sub'])
            entry['used'] = True
            return self._grant(grant, family['sub'], entry['family'], None)

    def revoke(self, token: str, token_type_hint: str | None) -> None:
        """RFC 7009: ends the token's family when the fake knows it; an
        unknown token is no error."""
        with self.lock:
            entry = self.refresh_tokens.get(token)
            sub = None
            if entry is not None:
                family = self.families[entry['family']]
                family['revoked'] = True
                sub = family['sub']
            self.log['revokes'].append({
                'sub': sub,
                'token_type_hint': token_type_hint,
                'known': entry is not None,
            })

    def _refused(self, grant_type: str, sub: str | None = None) -> None:
        self.token_error(grant_type, 'invalid_grant', sub)

    def _grant(
        self, grant_type: str, sub: str, family: str, nonce: str | None
    ) -> dict[str, Any]:
        refresh_token = secrets.token_urlsafe(32)
        self.refresh_tokens[refresh_token] = {'family': family, 'used': False}
        self.log['grants'].setdefault(sub, []).append({
            'grant_type': grant_type,
            'at': self.now(),
        })
        return {
            'access_token': secrets.token_urlsafe(32),
            'token_type': 'Bearer',
            'expires_in': self.access_ttl,
            'refresh_token': refresh_token,
            'id_token': self.sign_id_token(self.id_token_claims(sub, nonce)),
            'scope': SCOPES,
        }
