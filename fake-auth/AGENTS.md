# fake-auth — notes for agents

The fake Borderless OpenID Connect provider (ADR-0026 §12, ADR-0030). Run,
flags, endpoints and controls: `README.md`. Test-only: it never runs in
production and is never published.

## Layout

- `fake_auth/provider.py`: `FakeBorderless`, the state and the provider's
  rules (accounts, codes, refresh families, sessions, clock, Ed25519 key,
  log), no HTTP. Every public method holds its `RLock`.
- `fake_auth/app.py`: `create_app(provider, page='e2e')`, `page` one of
  `templating.PAGES` (`e2e`, `dev`). No docs, no OpenAPI; 404 and 405 answer
  `{"error": "not_found"}`; a trailing slash is ignored; one stderr line per
  request, method and path only. `page='dev'` also mounts
  `controls.dev_router` and turns on `provider.avatars` (the id_token's
  `picture` is the face).
- `fake_auth/routes/oidc.py`: the provider's endpoints under the issuer's
  path. `fake_auth/routes/controls.py`: `/__fake/*`, and `dev_router`
  (forget-browser, avatars, static), mounted for the dev page only.
- `fake_auth/dev_page.py`: what the dev page shows (cards, file values for
  "Changed", the claims now, filter counts, the session's person) and its
  400 page. `fake_auth/avatars.py`: `avatar_svg(sub)`, the face from the
  SHA-256 of the `sub`, nothing of the `sub` in the SVG.
- `fake_auth/messages.py`: bodies read by hand (`parse_qs`, lenient JSON),
  answers written with `json.dumps` and raw `Location`/`Set-Cookie`, so the
  bytes match the standard-library fake this project replaced.
- `fake_auth/templating.py`, `templates/e2e_signin.html`: the e2e page.
- `templates/dev/`: the dev page (`signin.html`, `_card.html`, `_menu.html`,
  `_claims.html`, `_reset.html`, `_toast.html`, `error.html`, `base.html`,
  `_macros.html` for the inline Lucide icons).
- `static/`: `daisyui.css` (daisyUI 5.6.14's prebuilt file, vendored byte
  for byte, never edited; `daisyui.LICENSE`), `app.css` (layout, the design's
  rules over daisyUI, dark tokens, the phone below 768 px), `dev.js` (vanilla,
  no build: search, filters, the menu, claims, reset, forget, toasts).
- `fake_auth/__main__.py`: `python -m fake_auth` (`--page e2e|dev`).
- `data/accounts.json`: the synthetic client and the end-to-end accounts.
- `data/dev-accounts.json`: the dev roster (no password, no seed token).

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
- The dev page is the design's (boards Main, Anatomy, Desk*, Phone* of the
  approved fake-borderless-dev-signin design): copy verbatim, every card the
  same slots in the same order (a badge that does not apply is `hidden`, not
  left out), fixed line heights. Its templates use Jinja's own escaping and
  `tojson` in single-quoted `data-*` attributes; no inline style, script or
  handler (its `Content-Security-Policy` forbids them), no URL outside the
  fake. The dev page never sends anyone back on its own.
- Upgrading daisyUI: replace `static/daisyui.css` and `static/daisyui.LICENSE`
  with the new version's files, and the dark tokens in `static/app.css` with
  that version's `[data-theme=dark]` block.
- No control lists token values. The log, the account answers and the page
  never carry a token, the client secret or a password.
- Imports nothing from the backend's `app`; the backend imports nothing from
  here. Backend tests may only read `data/accounts.json` and build the image.
- How the backend tests use it: the integration tests build this image with
  testcontainers (`backend/tests/fake_auth.py`, tag `applika-fake-auth:test`),
  start one container per run with `--issuer http://borderless.test/api/auth`
  (no `--page`), `POST /__fake/reset` before each test that uses it, and
  drive it over HTTP: the provider's endpoints as Applika calls them, and the
  `/__fake` controls in `README.md` (they check a refresh token they hold with
  `POST /__fake/refresh-tokens/lookup`). Backend unit tests never start or
  call it: they answer with canned replies (`backend/tests/borderless_canned.py`).
  A change to a route, a control or an answer here can break the backend's
  integration suite, so Backend CI also runs on `fake-auth/**`.
- `pyjwt` and `cryptography` are pinned equal to `backend/uv.lock`: bump both
  projects together.
- Synthetic values only (`applika-fake-client`, `…-not-real`). Run
  `make leaks` from the repository root before a commit.

## Gate

`make fake-auth-gate` from the repository root: `ruff format --check .`,
`ruff check .`, `ty check` with zero diagnostics, and
`pytest --cov=fake_auth --cov-fail-under=90`. Tests use FastAPI's
`TestClient` (on `httpx2`) and one real uvicorn socket.
