"""The test controls at ``/__fake``, which Borderless does not have.

Everything a test once did to the fake inside its own process, over HTTP
(ADR-0030 §4). Unauthenticated, with no CSRF check, as always: the stacks
publish the fake's port on 127.0.0.1 only. No control lists token values;
``/__fake/log`` never carries a token, a client secret or a password.
Bodies are lenient JSON: anything but an object reads as ``{}``.

``dev_router`` holds what only the dev page (``--page dev``) needs: the
faces, "Forget this browser" and the page's own CSS and JS. The e2e app
does not serve them.
"""

import math
import re
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fake_auth.avatars import avatar_svg
from fake_auth.deps import Provider
from fake_auth.messages import Body, json_object, json_response
from fake_auth.provider import SESSION_COOKIE

router = APIRouter(prefix='/__fake')
dev_router = APIRouter(prefix='/__fake')

STATIC_DIR = Path(__file__).resolve().parents[2] / 'static'
STATIC_TYPES = {
    '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
}
# The ids a face is drawn for: any ``sub`` the controls take (any non-empty
# string) up to 256 characters, but never one with a ``/``, which no path
# segment holds. The face carries nothing of the ``sub``. Anything else is a
# 404.
AVATAR_SUB = re.compile(r'[^/]{1,256}')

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


class AccountChange(BaseModel):
    """``{membership?, email_verified?, deny?}``: a key left out changes
    nothing, ``membership: null`` drops the claim; the flags are booleans,
    never ``null``. Other keys are ignored."""

    model_config = ConfigDict(strict=True)

    membership: str | None = None
    email_verified: bool = True
    deny: bool = False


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
    drops the claim. A wrong type is 400 and changes nothing."""
    try:
        change = AccountChange.model_validate(json_object(body))
    except ValidationError:
        return _invalid_request()
    with provider.lock:
        if sub not in provider.accounts:
            return _unknown_account()
        changes = change.model_dump(include=change.model_fields_set)
        return json_response(200, provider.set_account(sub, changes))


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


# --------------------------------------------------------------------------
# The dev page's own routes
# --------------------------------------------------------------------------


@dev_router.get('/avatars/{sub}.svg')
def avatar(sub: str) -> Response:
    """The face drawn from ``sub`` (``avatar_url`` encodes it), for any id
    of the right shape: a face is drawn whether or not the roster holds the
    person, so the route tells nobody who exists."""
    if not AVATAR_SUB.fullmatch(sub):
        return json_response(404, {'error': 'not_found'})
    return Response(
        avatar_svg(sub),
        media_type='image/svg+xml',
        headers={'Cache-Control': 'public, max-age=86400'},
    )


@dev_router.post('/forget-browser')
def forget_browser(request: Request, provider: Provider) -> Response:
    """Drop this browser's session with the fake and its cookie: the next
    sign-in shows the cards with no "Continue as"."""
    forgotten = provider.forget_session(request.cookies.get(SESSION_COOKIE))
    return json_response(
        200,
        {'forgotten': forgotten},
        {'Set-Cookie': f'{SESSION_COOKIE}=; Max-Age=0; Path=/; HttpOnly'},
    )


@dev_router.get('/static/{name}')
def static_file(name: str) -> Response:
    """The dev page's CSS and JS (``static/``), by file name only."""
    path = STATIC_DIR / name
    media_type = STATIC_TYPES.get(path.suffix)
    if media_type is None or path.name != name or not path.is_file():
        return json_response(404, {'error': 'not_found'})
    return FileResponse(
        path, media_type=media_type, headers={'Cache-Control': 'no-cache'}
    )
