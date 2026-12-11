"""The fake Borderless as an ASGI app (ADR-0026 §12, ADR-0030).

- ``GET /health``;
- the provider under the issuer's path (``routes/oidc.py``): discovery,
  JWKS, the sign-in page, the token and revocation endpoints;
- the test controls at ``/__fake`` (``routes/controls.py``);
- with ``page='dev'``, the dev page's faces, "Forget this browser" and its
  CSS and JS (``controls.dev_router``), and the faces as the id_token's
  ``picture``.

Any other path or method is ``404 {"error": "not_found"}``, and a trailing
slash is ignored, as on the standard-library fake. No docs, no OpenAPI.
"""

import sys

from fastapi import FastAPI, Request, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from fake_auth.messages import json_response
from fake_auth.provider import FakeBorderless
from fake_auth.routes import controls, oidc
from fake_auth.templating import PAGES


class RequestLine:
    """Writes ``fake-borderless <METHOD> <path>`` to stderr for each
    request: never a query, a body, a header or a token. Then serves the
    path without its trailing slash."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        if scope['type'] == 'http':
            path = scope['path']
            sys.stderr.write(f'fake-borderless {scope["method"]} {path}\n')
            scope = {**scope, 'path': path.rstrip('/') or '/'}
        await self.app(scope, receive, send)


async def not_found(request: Request, exc: Exception) -> Response:
    return json_response(404, {'error': 'not_found'})


def create_app(provider: FakeBorderless, page: str = 'e2e') -> FastAPI:
    """The fake serving ``provider``'s state, with ``page`` as its sign-in
    page (``e2e``: today's page, byte for byte; ``dev``: the dev roster's
    cards, for the local stack)."""
    if page not in PAGES:
        raise ValueError(f'unknown page {page!r}; one of {sorted(PAGES)}')
    app = FastAPI(
        title='Fake Borderless',
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # A wrong method answers what an unknown path does.
        exception_handlers={404: not_found, 405: not_found},
    )
    app.state.provider = provider
    app.state.page = page
    provider.avatars = page == 'dev'

    @app.get('/health')
    def health() -> Response:
        return json_response(200, {'status': 'ok'})

    app.include_router(oidc.router, prefix=provider.issuer_path)
    app.include_router(controls.router)
    if page == 'dev':
        app.include_router(controls.dev_router)
    app.add_middleware(RequestLine)
    return app
