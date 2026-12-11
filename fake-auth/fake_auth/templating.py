"""The fake's Jinja2 pages (``templates/``)."""

import html
from pathlib import Path

from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / 'templates'
# The sign-in page of each `create_app(page=...)`; e2e is today's page.
PAGES = {'e2e': 'e2e_signin.html'}


def esc(value: object) -> Markup:
    """``html.escape``, the escaping the e2e page has always had (``'`` as
    ``&#x27;``, ``"`` as ``&quot;``), where Jinja's own writes ``&#39;`` and
    ``&#34;``. Marked safe, so autoescape leaves it alone."""
    return Markup(html.escape(str(value)))


environment = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=True,
    undefined=StrictUndefined,
)
environment.filters['esc'] = esc

templates = Jinja2Templates(env=environment)
