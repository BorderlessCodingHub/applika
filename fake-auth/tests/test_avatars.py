"""The dev page's faces: drawn from the SHA-256 of the ``sub`` over the
design's palettes and five hair shapes, the same every time, a valid 64 x 64
SVG with nothing of the ``sub`` in it, served for any ``sub`` the controls
take (any non-empty string) of at most 256 characters and without a ``/``
(whether the roster holds it or not), and 404 for anything else."""

import xml.etree.ElementTree as ET
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from fake_auth.app import create_app
from fake_auth.avatars import (
    BACKGROUNDS,
    GLASSES,
    HAIR_SHAPES,
    HAIRS,
    SHIRTS,
    SKINS,
    avatar_svg,
    face,
)
from fake_auth.provider import FakeBorderless, load_config
from fake_auth.routes.controls import avatar
from tests.flow import BASE, ISSUER, PROJECT_DIR

SVG = '{http://www.w3.org/2000/svg}'
DEV_CONFIG = load_config(PROJECT_DIR / 'data' / 'dev-accounts.json')
SUBS = [f'person-{n}' for n in range(400)]
# Subs the controls take that a narrower route once answered 404 for.
ODD_SUBS = [
    'a b',
    'José Ñúñez',
    '利用者-7',
    '<img src=x onerror=alert(1)>',
    'auth0|5f7c8ec7c33c6c004bbafe82',
    'q?x=1#frag',
    '"quoted" & \'single\'',
    'x' * 256,
]


@pytest.fixture
def browser() -> TestClient:
    fake = FakeBorderless(DEV_CONFIG, ISSUER)
    return TestClient(create_app(fake, 'dev'), base_url=BASE)


def test_a_face_is_the_same_every_time() -> None:
    assert avatar_svg('dev-ana-ribeiro') == avatar_svg('dev-ana-ribeiro')
    assert len({avatar_svg(sub) for sub in SUBS}) > 300


def test_a_face_is_a_64_square_svg_of_the_design() -> None:
    for sub in ('dev-ana-ribeiro', *SUBS[:50]):
        root = ET.fromstring(avatar_svg(sub))
        picked = face(sub)

        assert root.tag == f'{SVG}svg'
        assert root.attrib['viewBox'] == '0 0 64 64'
        assert root.attrib['width'] == root.attrib['height'] == '64'
        fills = [el.attrib.get('fill') for el in root]
        assert fills[0] == picked.background
        assert picked.background in BACKGROUNDS
        assert picked.skin in SKINS
        assert fills.count(picked.skin) == 2
        assert picked.hair in HAIRS
        assert picked.hair in fills
        assert picked.shirt in SHIRTS
        assert picked.shirt in fills
        back, front = HAIR_SHAPES[picked.shape]
        paths = [el.attrib.get('d') for el in root.iter(f'{SVG}path')]
        assert front in paths
        assert (back in paths) is (back is not None)
        assert (GLASSES in paths) is picked.glasses


def test_every_hair_shape_and_glasses_appear() -> None:
    faces = [face(sub) for sub in SUBS]

    assert {f.shape for f in faces} == set(HAIR_SHAPES)
    assert {f.glasses for f in faces} == {True, False}
    assert {f.background for f in faces} == set(BACKGROUNDS)


@pytest.mark.parametrize(
    'sub',
    ['dev-ana-ribeiro', 'someone.who.does.not.exist', 'Z' * 128, *ODD_SUBS],
)
def test_nothing_of_the_sub_is_in_the_face(sub) -> None:
    svg = avatar_svg(sub)

    assert sub not in svg
    assert quote(sub, safe='') not in svg


@pytest.mark.parametrize(
    'sub',
    ['dev-ana-ribeiro', 'nobody-on-the-roster', 'a.b_c-1', *ODD_SUBS],
)
def test_the_route_draws_any_id_the_controls_take(browser, sub) -> None:
    response = browser.get(f'/__fake/avatars/{quote(sub, safe="")}.svg')

    assert response.status_code == 200
    assert response.headers['content-type'] == 'image/svg+xml'
    assert response.text == avatar_svg(sub)


def test_a_sub_with_a_percent_sign_is_drawn_too() -> None:
    # Starlette's TestClient decodes a path twice where uvicorn decodes it
    # once, so the route gets the sub here as uvicorn hands it over.
    response = avatar('100%41 real')

    assert response.status_code == 200
    assert response.body == avatar_svg('100%41 real').encode()


@pytest.mark.parametrize(
    'path',
    [
        f'/__fake/avatars/{"x" * 257}.svg',
        f'/__fake/avatars/{quote("é" * 257)}.svg',
        '/__fake/avatars/dev-ana-ribeiro.png',
        '/__fake/avatars/.svg',
        '/__fake/avatars/a/b.svg',
        '/__fake/avatars/a%2Fb.svg',
        '/__fake/avatars/%2F.svg',
        '/__fake/avatars//.svg',
    ],
)
def test_a_bad_id_is_404(browser, path) -> None:
    response = browser.get(path)

    assert response.status_code == 404
    assert response.json() == {'error': 'not_found'}
