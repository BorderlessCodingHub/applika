"""The provider's endpoints, under the issuer's path (as on Borderless,
whose issuer is ``https://api.borderlesscoding.com/api/auth``).

Every answer is the one the standard-library fake gave: same status,
``Location``, ``Set-Cookie``, ``Cache-Control`` and JSON. Each route holds
the provider's lock for the whole request, as that fake did.

The dev page (``--page dev``) differs only in its pages: it shows the cards
every time a page is asked for (never straight back on a session), and its
400 page says what Applika sent and how to fix it (``fake_auth/dev_page.py``).
"""

from collections.abc import Mapping

from fastapi import APIRouter, Request, Response

from fake_auth import dev_page
from fake_auth.deps import Page, Provider
from fake_auth.messages import (
    NO_STORE,
    Body,
    form,
    json_response,
    redirect,
    single,
)
from fake_auth.provider import AUTHORIZE_PARAMS, SESSION_COOKIE, FakeBorderless
from fake_auth.templating import PAGES, templates

router = APIRouter()


@router.get('/.well-known/openid-configuration')
def discovery(provider: Provider) -> Response:
    return json_response(200, provider.discovery())


@router.get('/jwks')
def jwks(provider: Provider) -> Response:
    return json_response(200, provider.jwks())


@router.get('/oauth2/authorize')
def authorize(request: Request, provider: Provider, page: Page) -> Response:
    """The sign-in page. ``prompt=none`` never shows a page: back with a
    code on the browser's session, else ``login_required``. The e2e page
    also goes straight back with a code when the session names someone and
    the client did not ask ``prompt=login``; the dev page never does."""
    params = single(request.url.query)
    with provider.lock:
        provider.log_authorize(params)
        refused = _refused(request, provider, page, params)
        if refused is not None:
            return refused
        signed_in = provider.session_sub(request.cookies.get(SESSION_COOKIE))
        prompt = params.get('prompt', '')
        if prompt == 'none' and signed_in is None:
            return redirect(provider.back(params, {'error': 'login_required'}))
        if signed_in is not None and (
            prompt == 'none' or (prompt != 'login' and page != 'dev')
        ):
            return redirect(
                provider.back(params, provider.issue_code(params, signed_in))
            )
        return _page(request, provider, page, params=params)


@router.post('/oauth2/authorize')
def sign_in(
    request: Request, provider: Provider, page: Page, body: Body
) -> Response:
    """The page's form: an account's one-click button, or email and
    password. Sets the browser's session and goes back to the client."""
    params = form(body)
    with provider.lock:
        refused = _refused(request, provider, page, params)
        if refused is not None:
            return refused
        sub = provider.authenticate(params)
        if sub is None:
            return _page(
                request,
                provider,
                page,
                error='Invalid email or password',
                params=params,
                status=401,
            )
        session = provider.open_session(sub)
        return redirect(
            provider.back(params, provider.issue_code(params, sub)),
            session=session,
        )


@router.post('/oauth2/token')
def token(request: Request, provider: Provider, body: Body) -> Response:
    data = form(body)
    grant_type = data.get('grant_type', '')
    with provider.lock:
        if not provider.client_ok(request.headers.get('authorization', '')):
            provider.token_error(grant_type, 'invalid_client')
            return json_response(
                401,
                {'error': 'invalid_client'},
                {'WWW-Authenticate': 'Basic realm="borderless"'},
            )
        if grant_type == 'authorization_code':
            grant = provider.exchange_code(data)
        elif grant_type == 'refresh_token':
            grant = provider.refresh(data)
        else:
            provider.token_error(grant_type, 'unsupported_grant_type')
            return json_response(400, {'error': 'unsupported_grant_type'})
    if grant is None:
        return json_response(400, {'error': 'invalid_grant'}, NO_STORE)
    return json_response(200, grant, NO_STORE)


@router.post('/oauth2/revoke')
def revoke(request: Request, provider: Provider, body: Body) -> Response:
    with provider.lock:
        if not provider.client_ok(request.headers.get('authorization', '')):
            return json_response(401, {'error': 'invalid_client'})
        data = form(body)
        provider.revoke(data.get('token', ''), data.get('token_type_hint'))
    return Response(status_code=200)


def _refused(
    request: Request,
    provider: FakeBorderless,
    page: str,
    params: Mapping[str, str],
) -> Response | None:
    """A 400 page when the client or its return address is unknown (never
    a redirect there), a 303 back with the error for any other bad
    request, or None."""
    problem = provider.client_problem(params)
    if problem is not None:
        if page == 'dev':
            return dev_page.cannot_start(request, provider, params, problem)
        return _page(request, provider, page, error=problem, status=400)
    error = provider.authorize_error(params)
    if error is not None:
        return redirect(provider.back(params, {'error': error}))
    return None


def _page(
    request: Request,
    provider: FakeBorderless,
    page: str,
    *,
    error: str | None = None,
    params: Mapping[str, str] | None = None,
    status: int = 200,
) -> Response:
    """The sign-in page; without ``params``, its one-line error only."""
    if page == 'dev':
        # Its only failed sign-in is a card of a person the fake no longer
        # holds (the page has no email and password form).
        return dev_page.signin(
            request,
            provider,
            params or {},
            error=dev_page.UNKNOWN_PERSON if error else None,
            status=status,
        )
    return templates.TemplateResponse(
        request,
        PAGES[page],
        {
            'error': error,
            'params': params,
            'hidden': [
                (key, value)
                for key, value in (params or {}).items()
                if key in AUTHORIZE_PARAMS
            ],
            'action': f'{provider.issuer_path}/oauth2/authorize',
            'accounts': provider.public_accounts(),
        },
        status_code=status,
    )
