"""How the fake reads requests and writes answers.

Bodies are parsed by hand, as the standard-library fake did: forms with
``parse_qs`` (no ``python-multipart``; blank values dropped, first value
wins) and JSON leniently (anything but a JSON object reads as ``{}``).
JSON answers are ``json.dumps`` with its default separators, the bytes the
fake always sent.
"""

import json
from collections.abc import Mapping
from typing import Annotated, Any
from urllib.parse import parse_qs

from fastapi import Depends, Request, Response

from fake_auth.provider import SESSION_COOKIE

NO_STORE = {'Cache-Control': 'no-store', 'Pragma': 'no-cache'}


async def read_body(request: Request) -> bytes:
    return await request.body()


Body = Annotated[bytes, Depends(read_body)]


def single(query: str) -> dict[str, str]:
    """A query string or a urlencoded form, one value per key."""
    return {key: values[0] for key, values in parse_qs(query).items() if values}


def form(body: bytes) -> dict[str, str]:
    return single(body.decode(errors='replace'))


def json_object(body: bytes) -> dict[str, Any]:
    try:
        data = json.loads(body or b'{}')
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def json_response(
    status: int, body: Any, headers: Mapping[str, str] | None = None
) -> Response:
    return Response(
        content=json.dumps(body),
        status_code=status,
        media_type='application/json',
        headers=dict(headers or {}),
    )


def redirect(location: str, *, session: str | None = None) -> Response:
    """A 303 back to the client; with ``session``, the browser's
    ``fake_bl_session`` cookie, written as the fake always wrote it."""
    headers = {'Location': location}
    if session is not None:
        headers['Set-Cookie'] = f'{SESSION_COOKIE}={session}; Path=/; HttpOnly'
    return Response(status_code=303, headers=headers)
