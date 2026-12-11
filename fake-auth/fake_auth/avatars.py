"""The faces of the dev sign-in page, drawn from a person's ``sub``.

The SHA-256 of the ``sub`` picks, over the design's palettes, a background,
a skin, a hair and a shirt colour, one of five hair shapes and whether the
person wears glasses: the same ``sub`` always gets the same face, across
restarts and machines. The geometry is the design's 64 x 64 face. Nothing
the caller sent is written into the SVG, so any ``sub`` is safe to draw and
the face of a ``sub`` the roster does not hold looks like any other.
"""

import hashlib
from typing import NamedTuple

BACKGROUNDS = (
    '#c7d2fe',
    '#a7f3d0',
    '#bae6fd',
    '#e5e7eb',
    '#fde68a',
    '#fbcfe8',
    '#fecaca',
    '#ddd6fe',
)
SKINS = (
    '#e8b48f',
    '#c68a5e',
    '#8d5a3b',
    '#f1c7a5',
    '#d9a07a',
    '#f5d0b5',
    '#6b4129',
    '#f3cfb3',
)
HAIRS = (
    '#3a2418',
    '#2b1d14',
    '#1c1410',
    '#6b3e1f',
    '#8a4b22',
    '#c58a3e',
    '#111111',
    '#5a3825',
)
SHIRTS = (
    '#4f46e5',
    '#0f766e',
    '#0369a1',
    '#374151',
    '#b45309',
    '#be185d',
    '#991b1b',
    '#6d28d9',
)
# Each hair shape: the part behind the head (or None) and the part over it.
HAIR_SHAPES: dict[str, tuple[str | None, str]] = {
    'long': (
        'M18 29c0-10 6-17 14-17s14 7 14 17v17H18z',
        'M20 27c0-9 5-14 12-14s12 5 12 14c-3-4-7-6-12-6s-9 2-12 6z',
    ),
    'short': (
        None,
        'M20 26c0-8 5-13 12-13s12 5 12 13c-2-3-6-5-12-5s-10 2-12 5z',
    ),
    'bun': (
        'M26 11a6 6 0 1 0 12 0a6 6 0 1 0-12 0z',
        'M20 26c0-8 5-13 12-13s12 5 12 13c-3-3-7-5-12-5s-9 2-12 5z',
    ),
    'curly': (
        'M17 30c-2-9 3-17 9-18 4-3 8-3 12 0 6 1 11 9 9 18-1 4-4 6-6 6V26H23v10'
        'c-2 0-5-2-6-6z',
        'M20 26c-1-7 4-13 9-13 2-1 4-1 6 0 5 0 10 6 9 13-2-3-5-4-8-4-2 1-4 1-6 0'
        '-4 0-7 1-10 4z',
    ),
    'buzz': (
        None,
        'M21 23c1-5 5-9 11-9s10 4 11 9c-3-2-7-3-11-3s-8 1-11 3z',
    ),
}
SHAPES = tuple(HAIR_SHAPES)
GLASSES = 'M23 28a4 4 0 1 0 8 0a4 4 0 1 0-8 0M33 28a4 4 0 1 0 8 0a4 4 0 1 0-8 0M31 28h2'
INK = '#1d1b22'


class Face(NamedTuple):
    background: str
    skin: str
    hair: str
    shirt: str
    shape: str
    glasses: bool


def face(sub: str) -> Face:
    """What the hash of ``sub`` picks: colours, hair shape, glasses."""
    digest = hashlib.sha256(sub.encode()).digest()
    return Face(
        background=BACKGROUNDS[digest[0] % len(BACKGROUNDS)],
        skin=SKINS[digest[1] % len(SKINS)],
        hair=HAIRS[digest[2] % len(HAIRS)],
        shirt=SHIRTS[digest[3] % len(SHIRTS)],
        shape=SHAPES[digest[4] % len(SHAPES)],
        glasses=bool(digest[5] & 1),
    )


def avatar_svg(sub: str) -> str:
    """The face of ``sub`` as a 64 x 64 SVG document."""
    picked = face(sub)
    back, front = HAIR_SHAPES[picked.shape]
    hair = picked.hair
    skin = picked.skin
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"'
        ' viewBox="0 0 64 64">',
        f'<rect width="64" height="64" fill="{picked.background}"/>',
    ]
    if back is not None:
        parts.append(f'<path d="{back}" fill="{hair}"/>')
    parts += [
        f'<path d="M11 66c0-13 9-21 21-21s21 8 21 21z" fill="{picked.shirt}"/>',
        f'<rect x="27" y="34" width="10" height="13" rx="4" fill="{skin}"/>',
        f'<circle cx="32" cy="27" r="12" fill="{skin}"/>',
        f'<path d="{front}" fill="{hair}"/>',
        f'<circle cx="27.5" cy="28" r="1.5" fill="{INK}"/>',
        f'<circle cx="36.5" cy="28" r="1.5" fill="{INK}"/>',
        '<path d="M28.5 32.5q3.5 2.8 7 0" fill="none"'
        f' stroke="{INK}" stroke-width="1.6" stroke-linecap="round"/>',
    ]
    if picked.glasses:
        parts.append(
            f'<path d="{GLASSES}" fill="none" stroke="{INK}"'
            ' stroke-width="1.3"/>'
        )
    parts.append('</svg>')
    return ''.join(parts)
