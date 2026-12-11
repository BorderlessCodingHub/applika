"""The e2e sign-in page is today's page, byte for byte.

``golden/`` holds the bytes the standard-library fake (the backend's test
fixture before this project) answered to each request of
``golden/cases.json``: the sign-in page (plain, ``prompt=login``, markup in
the parameters), each one-line 400 page, the 401 page and discovery. The
e2e specs read its heading, the Email and Password labels and one button
per account named by its email.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fake_auth.app import create_app
from fake_auth.provider import FakeBorderless
from tests.flow import BASE, CONFIG, ISSUER, authorize_params

GOLDEN = Path(__file__).resolve().parent / 'golden'
CASES = json.loads((GOLDEN / 'cases.json').read_text())


@pytest.mark.parametrize('case', CASES, ids=[c['file'] for c in CASES])
def test_the_answer_is_the_golden_bytes(case: dict[str, Any]) -> None:
    fake = FakeBorderless(
        CONFIG,
        case.get('issuer', ISSUER),
        public_url=case.get('public_url'),
    )
    client = TestClient(create_app(fake), base_url=BASE, follow_redirects=False)
    body = case.get('body', '')
    response = client.request(
        case['method'],
        case['path'],
        content=body,
        headers={'content-type': 'application/x-www-form-urlencoded'}
        if body
        else {},
    )

    assert response.status_code == case['status']
    assert response.headers['content-type'] == case['content_type']
    assert response.content == (GOLDEN / case['file']).read_bytes()


def test_the_golden_files_cover_every_page() -> None:
    files = {case['file'] for case in CASES}
    statuses = {case['status'] for case in CASES}

    assert {'authorize.html', 'authorize_prompt_login.html'} <= files
    assert {'unknown_client.html', 'unregistered_redirect.html'} <= files
    assert 'invalid_credentials.html' in files
    assert 'discovery.json' in files
    assert statuses == {200, 400, 401}


def test_the_page_the_specs_read(client) -> None:
    page = client.get(f'{ISSUER}/oauth2/authorize', params=authorize_params())
    text = page.text

    assert '<h1>Sign in to Borderless (fake)</h1>' in text
    assert '<label for="email">Email</label>' in text
    assert '<label for="password">Password</label>' in text
    buttons = re.findall(
        r'<button type="submit" name="account" value="([^"]+)">([^<]+)<',
        text,
    )
    assert buttons == [(a['sub'], a['email']) for a in CONFIG['accounts']]


def test_the_page_loads_nothing_from_anywhere(client) -> None:
    for params in (authorize_params(), authorize_params(client_id='x')):
        text = client.get(f'{ISSUER}/oauth2/authorize', params=params).text

        for needle in ('<script', '<link', '<img', '<iframe', 'src=', 'href='):
            assert needle not in text
        assert '@import' not in text
        assert 'url(' not in text


def test_the_page_escapes_what_the_client_sent(client) -> None:
    page = client.get(
        f'{ISSUER}/oauth2/authorize',
        params=authorize_params(state='"><script>alert(1)</script>'),
    )
    assert '<script>' not in page.text
    assert (
        'value="&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;"' in page.text
    )
