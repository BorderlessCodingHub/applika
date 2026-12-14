"""Company identity for normalisation (ADR-0032).

Two spellings are the same company when their ``company_key`` matches.
The key folds case, accents, punctuation, a trailing parenthetical and the
legal suffix - and nothing else: words such as "Technologies", "Labs" or
"Studio" tell different companies apart (Kraken and Kraken Technologies).
"""

import re
import unicodedata

from app.lib.urls import site_host

_LEGAL_SUFFIX = re.compile(
    r'(?:[\s,.]+(?:inc|llc|ltd|ltda|limited|corp|corporation|gmbh|s\.?a|co))+'
    r'\.?$'
)
# Free text that names no company: never matched to one.
_NO_COMPANY = re.compile(
    r'^(?:unknown|confidential|confidencial|empresa confidencial|stealth|'
    r'undisclosed|n/?a$|n[aã]o informad)'
)
# Hosts shared by many companies: the path tells them apart.
_SHARED_HOSTS = frozenset({
    'linkedin.com',
    'indeed.com',
    'wellfound.com',
    'angel.co',
    'jobs.lever.co',
    'jobs.ashbyhq.com',
    'boards.greenhouse.io',
    'job-boards.greenhouse.io',
    'apply.workable.com',
    'careers-page.com',
    'unlockcareer.ai',
})


def company_key(name: str) -> str | None:
    """The comparison key, or ``None`` when the text names no company."""
    folded = (
        unicodedata
        .normalize('NFKD', name)
        .encode('ascii', 'ignore')
        .decode()
        .lower()
        .strip()
    )
    folded = re.sub(r'\s*\([^)]*\)\s*$', '', folded)
    if not folded or _NO_COMPANY.match(folded):
        return None
    without_suffix = _LEGAL_SUFFIX.sub('', folded)
    key = re.sub(r'[^a-z0-9]', '', without_suffix or folded)
    return key or None


def company_site(url: str | None) -> str | None:
    """What identifies a company's address: its host, or host and path on a
    host many companies share."""
    host = site_host(url)
    if host is None or url is None:
        return None
    if host not in _SHARED_HOSTS:
        return host
    path = re.sub(r'^[a-z]+://[^/]+', '', url.strip().lower())
    return f'{host}{path.rstrip("/")}'
