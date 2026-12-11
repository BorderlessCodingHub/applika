# fake-auth — notes for agents

The fake Borderless OpenID Connect provider (ADR-0026 §12, ADR-0030). Run,
flags, endpoints and controls: `README.md`. Test-only: it never runs in
production and is never published.

## Layout

- `fake_auth/provider.py`: `FakeBorderless`, the state and the provider's
  rules (accounts, codes, refresh families, sessions, clock, Ed25519 key,
  log), no HTTP. Every public method holds its `RLock`.
- `fake_auth/app.py`: `create_app(provider, page='e2e')`. No docs, no
  OpenAPI; 404 and 405 answer `{"error": "not_found"}`; a trailing slash is
  ignored; one stderr line per request, method and path only.
- `fake_auth/routes/oidc.py`: the provider's endpoints under the issuer's
  path. `fake_auth/routes/controls.py`: `/__fake/*`.
- `fake_auth/messages.py`: bodies read by hand (`parse_qs`, lenient JSON),
  answers written with `json.dumps` and raw `Location`/`Set-Cookie`, so the
  bytes match the standard-library fake this project replaced.
- `fake_auth/templating.py`, `templates/e2e_signin.html`: the e2e page.
- `fake_auth/__main__.py`: `python -m fake_auth`.
- `data/accounts.json`: the synthetic client and the end-to-end accounts.

## Rules

- The e2e page is frozen: `tests/golden/` holds the bytes the
  standard-library fake answered to each request in `tests/golden/cases.json`,
  and `tests/test_e2e_page.py` compares them byte for byte. The end-to-end
  specs read its heading, labels and one button per account named by its
  email. Its values go through `esc` (`html.escape`), never Jinja's escaping
  (`&#39;` against `&#x27;`). Keep it on one line: every tag strips the line
  break around it.
- Unchanged answers: same status, `Location`, `Set-Cookie`, `Cache-Control`
  and JSON keys as before. Applika's client never follows redirects.
- No control lists token values. The log, the account answers and the page
  never carry a token, the client secret or a password.
- Imports nothing from the backend's `app`; the backend imports nothing from
  here. Backend tests may only read `data/accounts.json` and build the image.
- `pyjwt` and `cryptography` are pinned equal to `backend/uv.lock`: bump both
  projects together.
- Synthetic values only (`applika-fake-client`, `…-not-real`). Run
  `make leaks` from the repository root before a commit.

## Gate

`make fake-auth-gate` from the repository root: `ruff format --check .`,
`ruff check .`, `ty check` with zero diagnostics, and
`pytest --cov=fake_auth --cov-fail-under=90`. Tests use FastAPI's
`TestClient` (on `httpx2`) and one real uvicorn socket.
