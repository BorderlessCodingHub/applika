"""The test controls at ``/__fake``, which Borderless does not have.

Everything a test once did to the fake inside its own process, over HTTP
(ADR-0030 §4). Unauthenticated, with no CSRF check, as always: the stacks
publish the fake's port on 127.0.0.1 only. No control lists token values;
``/__fake/log`` never carries a token, a client secret or a password.
Bodies are lenient JSON: anything but an object reads as ``{}``.
"""

import math
from typing import Annotated, Any

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fake_auth.deps import Provider
from fake_auth.messages import Body, json_object, json_response

router = APIRouter(prefix='/__fake')

NonEmpty = Annotated[str, Field(min_length=1)]


class NewAccount(BaseModel):
    model_config = ConfigDict(strict=True)

    sub: NonEmpty
    email: NonEmpty
    membership: str | None = None
    email_verified: bool = True
    name: str | None = None
    preferred_username: str | None = None


class NewGrant(BaseModel):
    model_config = ConfigDict(strict=True)

    refresh_token: NonEmpty | None = None


class TokenLookup(BaseModel):
    model_config = ConfigDict(strict=True)

    refresh_token: NonEmpty


def _invalid_request() -> Response:
    return json_response(400, {'error': 'invalid_request'})


def _unknown_account() -> Response:
    return json_response(404, {'error': 'unknown_account'})


@router.get('/log')
def read_log(provider: Provider) -> Response:
    """What the fake saw: authorize params, grants by sub, token errors,
    revocations and control revokes."""
    with provider.lock:
        return json_response(200, provider.log)


@router.post('/reset')
def reset(provider: Provider) -> Response:
    """Accounts back to the config; every code, grant, browser session and
    the log gone; the clock back to real time; seed tokens armed again."""
    provider.reset()
    return json_response(200, {'status': 'reset'})


@router.post('/clock')
def advance_clock(provider: Provider, body: Body) -> Response:
    """Move the fake clock by ``advance_seconds``, a finite number: NaN or
    an infinity would make ``now`` unwritable as JSON."""
    value: Any = json_object(body).get('advance_seconds', 0)
    try:
        seconds = float(value)
    except TypeError, ValueError:
        return _invalid_request()
    if not math.isfinite(seconds):
        return _invalid_request()
    return json_response(200, {'now': provider.advance(seconds)})


@router.get('/accounts')
def list_accounts(provider: Provider) -> Response:
    return json_response(200, {'accounts': provider.public_accounts()})


@router.post('/accounts')
def add_account(provider: Provider, body: Body) -> Response:
    """An account beside the config's, until the next reset."""
    try:
        account = NewAccount.model_validate(json_object(body))
    except ValidationError:
        return _invalid_request()
    with provider.lock:
        if account.sub in provider.accounts:
            return json_response(409, {'error': 'account_exists'})
        created = provider.add_account(
            account.sub,
            account.email,
            membership=account.membership,
            email_verified=account.email_verified,
            name=account.name,
            preferred_username=account.preferred_username,
        )
    return json_response(201, created)


@router.post('/accounts/{sub}')
def change_account(provider: Provider, sub: str, body: Body) -> Response:
    """``{membership?, email_verified?, deny?}``; ``membership: null``
    drops the claim."""
    with provider.lock:
        if sub not in provider.accounts:
            return _unknown_account()
        return json_response(200, provider.set_account(sub, json_object(body)))


@router.post('/grants/{sub}')
def issue_grant(provider: Provider, sub: str, body: Body) -> Response:
    """A refresh token of a new grant of ``sub``, as if it had just signed
    in; ``refresh_token`` picks its value, never one the fake already knows
    (that would move a live token to another grant)."""
    try:
        grant = NewGrant.model_validate(json_object(body))
    except ValidationError:
        return _invalid_request()
    with provider.lock:
        if sub not in provider.accounts:
            return _unknown_account()
        if grant.refresh_token in provider.refresh_tokens:
            return json_response(409, {'error': 'token_exists'})
        token = provider.issue_refresh_token(sub, grant.refresh_token)
    return json_response(201, {'refresh_token': token})


@router.post('/grants/{sub}/revoke')
def revoke_grants(provider: Provider, sub: str) -> Response:
    """End every grant of ``sub``: its next refresh is ``invalid_grant``."""
    with provider.lock:
        if sub not in provider.accounts:
            return _unknown_account()
        return json_response(200, {'revoked': provider.revoke_grants(sub)})


@router.post('/refresh-tokens/lookup')
def lookup_refresh_token(provider: Provider, body: Body) -> Response:
    """Facts about a refresh token the caller holds; never a token."""
    try:
        lookup = TokenLookup.model_validate(json_object(body))
    except ValidationError:
        return _invalid_request()
    facts = provider.lookup_refresh_token(lookup.refresh_token)
    if facts is None:
        return json_response(404, {'error': 'unknown_token'})
    return json_response(200, facts)
