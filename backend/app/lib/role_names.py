"""Role titles for company metrics (ADR-0032).

Applications carry free text. ``role_key`` joins the spellings of one title
("Sr. Full-Stack Developer" and "Senior Fullstack Engineer").
"""

import re
import unicodedata

_ASIDE = re.compile(r'\([^)]*\)|\[[^\]]*\]')
# What follows a dash, a pipe or a comma is a team, a place or a note.
_TAIL = re.compile(r'\s[-–—]\s|\||,')
_SAME_WORDS = (
    (r'\bsr\b\.?', 'senior'),
    (r'\bjr\b\.?', 'junior'),
    (r'full[\s-]?stack', 'full stack'),
    (r'back[\s-]?end', 'backend'),
    (r'front[\s-]?end', 'frontend'),
    (r'\b(developer|dev|desenvolvedora?|engenheir[oa])\b', 'engineer'),
)


def role_label(text: str) -> str:
    """The title without its asides, as typed."""
    return ' '.join(_TAIL.split(_ASIDE.sub(' ', text))[0].split())


def role_key(text: str) -> str | None:
    folded = (
        unicodedata
        .normalize('NFKD', role_label(text))
        .encode('ascii', 'ignore')
        .decode()
        .lower()
    )
    for pattern, word in _SAME_WORDS:
        folded = re.sub(pattern, word, folded)
    key = ' '.join(re.sub(r'[^a-z0-9+# ]', ' ', folded).split())
    return key or None
