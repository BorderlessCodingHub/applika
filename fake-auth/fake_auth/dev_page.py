"""The dev sign-in page (``--page dev``): one card per person of the dev
roster, for the local stack only (PRD 0025, ADR-0030 §5).

Builds what ``templates/dev/`` shows from the provider's state: each card
(the account as it is now, and as the config file holds it, which drives
"Changed" and "Undo"), the claims the fake would sign now, the filter
counts, the browser's session, and the page a sign-in that cannot start
answers. Never a password, a token or the client secret: accounts are
read without them (``public_accounts``), and the claims are the id_token's
payload, never a token.
"""

from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from fastapi import Request, Response

from fake_auth.provider import (
    AUTHORIZE_PARAMS,
    AVATAR_PATH,
    SESSION_COOKIE,
    FakeBorderless,
)
from fake_auth.templating import templates

# The membership badge of each plan Borderless sends; any other value gets
# a plain one, and no claim the dashed "No membership".
BADGES = {
    'PSP': 'badge-primary',
    'BASE': 'badge-accent',
    'STARTER': 'badge-info',
    'FREE': 'badge-neutral',
}
TABS = (
    ('all', 'All'),
    ('PSP', 'PSP'),
    ('BASE', 'BASE'),
    ('STARTER', 'STARTER'),
    ('FREE', 'FREE'),
    ('edge', 'Edge cases'),
)
# What the claims dialog leaves out of the id_token ("Plus iss, aud, iat,
# exp and nonce").
ENVELOPE = ('iss', 'aud', 'iat', 'exp', 'nonce')
# Only the fake's own origin, and pictures drawn inline by daisyUI's CSS:
# the page loads nothing from anywhere else. No `form-action`: the sign-in
# form's answer is a redirect to Applika.
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
    "frame-ancestors 'none'"
)
HEADERS = {'Cache-Control': 'no-store', 'Content-Security-Policy': CSP}
UNKNOWN_PERSON = (
    'That person is not on the roster any more: the fake was reset or'
    ' restarted. Pick someone below.'
)


def flags(account: Mapping[str, Any]) -> dict[str, Any]:
    """What the quick controls change, with the claims' defaults."""
    return {
        'membership': account.get('membership'),
        'email_verified': bool(account.get('email_verified', True)),
        'deny': bool(account.get('deny', False)),
    }


def first_name(account: Mapping[str, Any]) -> str:
    words = str(account.get('name') or '').split()
    return words[0] if words else str(account['sub'])


def is_edge(state: Mapping[str, Any]) -> bool:
    """No membership claim, an unverified email or a refused sign-in."""
    return (
        not state['membership'] or not state['email_verified'] or state['deny']
    )


def in_tab(state: Mapping[str, Any], tab: str) -> bool:
    if tab == 'all':
        return True
    if tab == 'edge':
        return is_edge(state)
    return state['membership'] == tab


def person(provider: FakeBorderless, account: Mapping[str, Any]) -> dict:
    """One card: the account now, its file values (None for an account
    the file does not hold), and the claims the fake would sign now."""
    sub = account['sub']
    state = flags(account)
    in_file = provider.file_accounts.get(sub)
    file_state = flags(in_file) if in_file is not None else None
    membership = state['membership']
    username = account.get('preferred_username') or ''
    name = account.get('name') or sub
    claims = {
        key: value
        for key, value in provider.id_token_claims(sub).items()
        if key not in ENVELOPE
    }
    return {
        'sub': sub,
        'name': name,
        'first': first_name(account),
        'username': username,
        'email': account['email'],
        'note': account.get('note') or '',
        'avatar': f'{AVATAR_PATH}/{quote(sub, safe="")}.svg',
        'membership_label': membership or 'No membership',
        'membership_class': BADGES.get(membership, 'badge-soft')
        if membership
        else 'badge-dash',
        'state': state,
        'file': file_state,
        'changed': file_state is not None and state != file_state,
        'claims': claims,
        'search': f'{name} @{username} {account["email"]}'.lower(),
    }


def where(request: Request) -> dict[str, str]:
    """The host and port the browser reached the fake on, for the header
    ("dev sign-in · 127.0.0.1:8081"; phones show the port only)."""
    port = request.url.port
    return {
        'host': request.url.hostname or '',
        'port': f':{port}' if port else '',
    }


def split_scheme(url: str) -> tuple[str, str]:
    """``http://`` and the rest: phones show the return address without
    its scheme."""
    scheme, sep, rest = url.partition('://')
    return (f'{scheme}{sep}', rest) if sep else ('', url)


def signin(
    request: Request,
    provider: FakeBorderless,
    params: Mapping[str, str],
    *,
    error: str | None = None,
    status: int = 200,
) -> Response:
    """The cards, every time: never back to the client on its own. The
    browser's session, when it names a person, offers "Continue as"."""
    people = [person(provider, a) for a in provider.public_accounts()]
    signed_in = provider.session_sub(request.cookies.get(SESSION_COOKIE))
    session = next((p for p in people if p['sub'] == signed_in), None)
    return templates.TemplateResponse(
        request,
        'dev/signin.html',
        {
            **where(request),
            'error': error,
            'client_id': params.get('client_id', ''),
            'redirect': split_scheme(params.get('redirect_uri', '')),
            'hidden': [
                (key, value)
                for key, value in params.items()
                if key in AUTHORIZE_PARAMS
            ],
            'action': f'{provider.issuer_path}/oauth2/authorize',
            'people': people,
            'session': session,
            'tabs': [
                {
                    'id': tab,
                    'label': label,
                    'count': sum(in_tab(p['state'], tab) for p in people),
                }
                for tab, label in TABS
            ],
        },
        status_code=status,
        headers=HEADERS,
    )


def cannot_start(
    request: Request,
    provider: FakeBorderless,
    params: Mapping[str, str],
    problem: str,
) -> Response:
    """400: the client or its return address is unknown. What Applika sent,
    what the fake holds for the client, and how to fix it."""
    expected = provider.client['client_id']
    field = (
        'client_id' if params.get('client_id') != expected else 'redirect_uri'
    )
    return templates.TemplateResponse(
        request,
        'dev/error.html',
        {
            **where(request),
            'problem': problem,
            'field': field,
            'sent': params.get(field),
            'client_id': expected,
            'registered': list(provider.client['redirect_uris']),
        },
        status_code=400,
        headers=HEADERS,
    )
