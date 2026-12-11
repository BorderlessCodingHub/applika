# Plan 0025 — The fake Borderless as its own project, with a dev sign-in page

PRD: docs/prd/0025-fake-auth-project.md
ADRs bound:
- 0026 §12: one fake Borderless; E2E + local serve it over HTTP from its own test-only image, never the API image. Its sentence "Backend tests drive it in-process through an httpx transport" is replaced by 0030.
- 0030 (Accepted 2026-12-11): fake-auth own project; backend integration tests over HTTP, container built by testcontainers from `fake-auth/Dockerfile`; backend unit tests on canned replies.
- 0018: no beta gate. No Applika user sees the fake (`.claude/rules/beta-features.md` covers user-visible capabilities).
PRDs neighbouring: `docs/prd/0020-borderless-oidc-sign-in.md`: R-024 (one fake plays the whole flow), R-012 (no token leaves); defines the fake's routes and `accounts.json`.

## Scope
New project `fake-auth/` beside `backend/` and `frontend/`: FastAPI port of `backend/tests/fixtures/borderless/fake_oidc.py`, Jinja2 pages, vendored daisyUI 5.6.14 CSS under `fake-auth/static/` (owner's Q3 option), no Node. One server, two pages: `--page e2e` (default; today's HTML byte for byte, `accounts.json`) and `--page dev` (cards, `dev-accounts.json`). Backend integration tests reach it over HTTP; backend unit tests use canned replies. `backend/tests/fixtures/borderless/` and `backend/tests/unit/test_fake_borderless.py` leave the backend. Own gate `make fake-auth-gate` inside `make full-gate`; new `.github/workflows/fake-auth-ci.yaml`. Design: `docs/artifacts/fake-borderless-dev-signin/` (workspace root, outside git; Approved 2026-12-11; phone boards 390×844 + desktop). Not in scope: Applika API, web, claims read, E2E specs, `accounts.json` content; no prod deploy, no Docker Hub image, no migration. One release into `develop`; production images unchanged.
Slices, in order, each gate green:
1. `fake-auth/` e2e mode + every control (old + new) + Dockerfile + gate + workflow. Golden HTML captured from `fake_oidc.py` first. Both compose files build `./fake-auth`. Backend tests untouched (old fixture still present).
2. Backend tests: integration over HTTP, unit canned; delete old fixture folder + `test_fake_borderless.py`; CI paths; `backend/CHANGELOG.md`; docs. Needs ADR-0030 Accepted.
3. Dev page (`--page dev`): cards, menu, claims, reset, forget, avatars + `picture`, empty, error, phone layout; local compose `--page dev`; `README.md`, `.env.example`.

## Data
none. No table, column, enum or migration. Fake state in memory, as today.

## Backend
fake-auth server, all (new):
- `fake-auth/pyproject.toml`: `applika-fake-auth`, `requires-python >=3.14`; deps `fastapi`, `uvicorn`, `jinja2`, `pyjwt==2.12.1`, `cryptography==46.0.7` (= `backend/uv.lock`); dev `pytest`, `pytest-cov`, `httpx`, `ruff`, `ty`. Ruff config copied from `backend/pyproject.toml`. `fake-auth/uv.lock`.
- `fake-auth/Makefile`: `format`, `lint`, `test` (pattern `backend/Makefile`).
- `fake-auth/Dockerfile`: pattern `backend/Dockerfile` (uv builder → `python:3.14-slim-trixie`, `uv sync --frozen --no-dev`, uid 1001, no uv at runtime); copies `fake_auth/`, `templates/`, `static/`, `data/`; `EXPOSE 8081`; `HEALTHCHECK` python urllib `/health` (no curl); `ENTRYPOINT ["python","-m","fake_auth"]`, `CMD ["--issuer","http://127.0.0.1:8081/api/auth"]`. `.dockerignore`: those four + `pyproject.toml`, `uv.lock` only.
- `fake-auth/fake_auth/__main__.py`: argparse `--config --host 0.0.0.0 --port 8081 --issuer (required) --public-url --access-ttl 3600 --page {e2e,dev}`; `--config` defaults to `data/accounts.json`, or `data/dev-accounts.json` with `--page dev`. `uvicorn.run`, access log off; own log line = method + path only (as today).
- `fake_auth/provider.py`: `FakeBorderless` state ported 1:1 (accounts, codes, refresh families, sessions, clock, Ed25519 key, log, `RLock`), no HTTP. Constants kept: cookie `fake_bl_session`, code 60 s, id_token 10 h, refresh 30 d, scopes.
- `fake_auth/app.py`: `create_app(provider, page, public_url) -> FastAPI`, docs/openapi off; 404 handler `{"error":"not_found"}`; bodies parsed by hand (`parse_qs`, lenient JSON → `{}`), no `python-multipart`.
- `fake_auth/routes/oidc.py` (discovery, jwks, authorize GET/POST, token, revoke under issuer path); `fake_auth/routes/controls.py` (`/__fake/*`).
- `fake_auth/avatars.py`: `avatar_svg(sub)`: sha256(sub) → board palettes (bg, skin, hair, shirt), 1 of 5 hair shapes, glasses bit; geometry from board `Main` (64×64). No input text inside the SVG.
- `fake-auth/data/accounts.json`: `git mv`, bytes unchanged. `fake-auth/data/dev-accounts.json`: same synthetic client; 8 people of board `Main` roster (`dev-ana-ribeiro` … `dev-julia-castro`): `sub, email, name, preferred_username, email_verified, membership, deny?, note`; no `password`, no `seedRefreshToken`.
- `fake-auth/README.md`, `fake-auth/AGENTS.md`: run, flags, pages, controls, gate.
Backend tests (slice 2):
- `backend/tests/fake_auth.py` (new): `FAKE_AUTH_DIR = parents[2] / 'fake-auth'`; `ACCOUNTS` (reads `fake-auth/data/accounts.json`); `ISSUER = 'http://borderless.test/api/auth'` (kept); `start_fake_auth()`: testcontainers `DockerImage(path=FAKE_AUTH_DIR, tag='applika-fake-auth:test', clean_up=False)` + `DockerContainer`, port 8081, cmd `--issuer ISSUER`, `HttpWaitStrategy` `/health` 200 ≤ 30 s; `FakeAuthTransport` (async: rewrites `borderless.test` → container host + mapped port; the client keeps the original URL, so cookies key on `borderless.test`); `FakeAuth` handle (async): `add_account`, `issue_refresh_token`, `accounts`, `set_account`, `revoke_grants`, `advance`, `log`, `reset`, `token_known`, `browser()`, `oidc_client()`.
- `backend/tests/borderless_canned.py` (new): throwaway Ed25519 key + kid; `discovery()`, `jwks()`, `claims(sub, nonce, **over)`, `id_token(claims, key=, alg=, headers=)`, `token_reply(...)`, `canned_transport(routes)` → `httpx.MockTransport` recording requests; per-route override (5xx, `invalid_grant`, `ReadTimeout`, delay). No PKCE or rotation logic.
- `backend/tests/conftest.py`: drop `tests.fixtures.borderless` import; `BORDERLESS_CONFIG = ACCOUNTS`; `fake_borderless` fixture out; default `oidc_client` transport raises `httpx.ConnectError('no Borderless in this test')`; `bind_borderless(fake: FakeAuth | None)` via HTTP controls; `reports_badge` → integration conftest.
- `backend/tests/integration/conftest.py`: `fake_auth_container` (session), `fake_auth` (function: `POST /__fake/reset`, overrides `get_borderless_oidc_client` after the autouse default), `bound_user(fake_auth)`, `reports_badge(fake_auth)`.
- `backend/tests/borderless_flow.py`: `fake_browser(fake_auth)` = `httpx.AsyncClient(transport=FakeAuthTransport)`.
- Over HTTP: `tests/integration/test_borderless_logout_revoke.py`, `test_borderless_oidc_signin.py`, `test_borderless_refresh.py`, `test_quinzenal_reports.py`, `test_session_lifecycle.py`; through fixtures only: `test_cli_removed.py`, `test_past_cycle_data.py`. `fake.refresh_tokens` reads → `token_known` + tokens decrypted from DB bindings.
- Canned: `tests/unit/test_borderless_oidc.py` (bad id_tokens, unknown kid one refetch, rotated key, slow, 5xx), `tests/unit/test_refresh_badges.py`.
- `tests/unit/test_seed_e2e.py`: path → `ACCOUNTS`. `app/scripts/seed_e2e.py`: docstring paths only.
- Deleted: `backend/tests/fixtures/borderless/` (`fake_oidc.py`, `Dockerfile`, `.dockerignore`, untracked `__pycache__/`; `accounts.json` moved), `backend/tests/unit/test_fake_borderless.py` (ported to `fake-auth/tests/`).
- No `app/` behaviour change. `backend/Dockerfile`, `backend/.dockerignore` untouched: API image holds no fake code.
Wiring:
- `docker-compose.yml` `borderless-fake`: `build.context: ./fake-auth`; slice 3 adds `--page dev`. Service name, `127.0.0.1:8081`, issuer, `--public-url`, healthcheck kept.
- `docker-compose.e2e.yml` `borderless-fake`: `build.context: ./fake-auth`; image `applika-e2e-borderless-fake`, flags, `127.0.0.1:8181` kept; no `--page`. `frontend/scripts/e2e.sh`: no change.
- `Makefile`: `fake-auth-gate: cd fake-auth && uv run ruff format --check . && uv run ruff check . && uv run ty check && uv run pytest --cov=fake_auth --cov-fail-under=90`; `full-gate` = leaks, api-gate, fake-auth-gate, front-gate, e2e-gate; `.PHONY`, header comment.
- `.github/workflows/fake-auth-ci.yaml` (new), pattern `backend-ci.yaml`: push `actions/*`, `develop`; PR `develop`, `main`; paths `fake-auth/**`; uv + Python 3.14; the `fake-auth-gate` steps.
- `.github/workflows/backend-ci.yaml`, `frontend-ci.yaml`: add `fake-auth/**` to push and PR paths (both build its image).
- `.gitleaks.toml` l.54 comment → `fake-auth/data`; value allowlist `^applika-fake-client` unchanged. `make leaks` after the move; a new finding gets a value regex with its reason, never a path allowlist.
- Docs: `README.md` l.30-32, l.48; `backend/README.md` l.62; `backend/AGENTS.md` l.203 (test fakes); `backend/docker-compose.yml` l.18-20 comment (`cd fake-auth && uv run python -m fake_auth --page dev --issuer http://127.0.0.1:8081/api/auth`); `.env.example` l.16-18; `docs/infrastructure.md` §10.5 l.529-537; `backend/CHANGELOG.md` `[Unreleased]`.

## Frontend
fake-auth pages, `fake-auth/templates/` + `fake-auth/static/` (new):
- `e2e_signin.html`: today's markup byte for byte vs golden; escape filter = `html.escape` (Jinja autoescape writes `&#39;`, `html.escape` `&#x27;`). One-line 400 pages and 401 page unchanged.
- `dev/base.html`: `static/daisyui.css` (daisyUI 5.6.14 prebuilt, MIT header kept; light + dark by `prefers-color-scheme`, no switch); `static/app.css` (grid `repeat(auto-fill, minmax(272px, 1fr))`, `grid-auto-rows: 1fr`, gap 16 px; `--radius-box: 0`; buttons and fields 44 px; system font stack; mono; clip and 2-line clamp); `static/dev.js` (vanilla, no build). No external URL.
- `dev/signin.html` + partials `_card.html`, `_menu.html`, `_claims.html`, `_reset.html`, `_toast.html`: header ("Fake Borderless", "dev sign-in · host:port", Reset fake); warning alert; "Choose who signs in to Applika" + client + `redirect_uri`; "This browser" bar (Continue as <first>, Forget this browser) when `fake_bl_session` names a person; search; tabs All, PSP, BASE, STARTER, FREE, Edge cases with counts; cards; no-match; empty roster. Copy verbatim from boards.
- Card: `<img src="/__fake/avatars/<sub>.svg">` 56 px; name, @username, badges on one line, email + check, sub, note (2 lines); footer: Sign in (POST form to authorize, hidden params + `account`, `aria-label="Sign in as <first>"`), claims button, ⋯ button. Fixed line heights; ellipsis + `title`.
- `dev.js`: menu (membership select incl. "No claim" → `null`; toggles email verified, refuse; End sessions; Undo) → `fetch` `/__fake/*` JSON, patch the card from the answer; per-card `data-file` JSON drives Changed and Undo. Claims `<dialog>` (claims now, no token). Reset `<dialog role="alertdialog">` with changed count → `POST /__fake/reset`. Forget → `POST /__fake/forget-browser`. Toasts with board copy. Search + filter client side. Esc closes; focus back to opener.
- `dev/error.html` (400): unknown `client_id` or unregistered `redirect_uri`; sent value (escaped), registered list, fix steps (`BORDERLESS_REDIRECT_URI` in `.env`, or `redirect_uris` in `dev-accounts.json` + `docker compose restart borderless-fake`).
- Phone `< 768px` (`app.css` media query): one column; search full width; tabs scroll sideways; menu, claims, reset as bottom sheets (`modal modal-bottom`); Reset fake as icon button in top bar.
Design, `docs/artifacts/fake-borderless-dev-signin/`: `Main` (page, returning browser), `DeskControls` (menu), `DeskClaims` (dialog), `DeskReset` (confirm), `DeskEmpty` (empty roster), `DeskError` (can't start), `PhoneMain`, `PhoneControls`, `PhoneClaims` + sticky "Phone" (phone), `Anatomy` (card parts, equal-size rules, never shows), `Wiring` (routes, roster sample), `E2EPage` (unchanged). Design system: none in repo; daisyUI 5 light/dark tokens per design README "Libraries"; `frontend/src/app/globals.css` does not apply.
Applika web: `frontend/e2e/support/auth.ts` comment path only; `frontend/AGENTS.md` l.245-254 E2E paragraph. Specs unchanged.

## Contract
fake-auth, port 8081. "Unchanged" = same status, `Location`, `Set-Cookie`, `Cache-Control`, JSON keys.
- `GET /health` → 200 `{"status":"ok"}`. `GET {issuer}/.well-known/openid-configuration`, `GET {issuer}/jwks` → 200 unchanged.
- `GET {issuer}/oauth2/authorize`: e2e unchanged (200 page | 303 back `code,state,iss` on session without `prompt=login` | 303 `error` | 400 one-line page). dev: 200 cards always, never auto-continues; 400 `dev/error.html`; `prompt=none` as today.
- `POST {issuer}/oauth2/authorize` form → 303 back + `Set-Cookie: fake_bl_session=…; Path=/; HttpOnly` | 401 page (e2e email + password).
- `POST {issuer}/oauth2/token`, `POST {issuer}/oauth2/revoke` → unchanged (200 | 400 `invalid_grant`, `invalid_request` | 401 `invalid_client`).
- id_token claims unchanged; dev only: `picture` = `{public_url or issuer origin}/__fake/avatars/<sub>.svg`.
- Kept: `POST /__fake/accounts/{sub}` `{membership?, email_verified?, deny?}` → 200 public account | 404 `unknown_account`; `POST /__fake/grants/{sub}/revoke` → 200 `{revoked}` | 404; `POST /__fake/clock` `{advance_seconds}` → 200 `{now}`; `GET /__fake/log` → 200; `POST /__fake/reset` → 200 `{"status":"reset"}`.
- New, tests: `GET /__fake/accounts` → 200 `{accounts: [public]}`; `POST /__fake/accounts` `{sub, email, membership?, email_verified?, name?, preferred_username?}` → 201 public | 409 `account_exists` | 400 `invalid_request`; `POST /__fake/grants/{sub}` `{refresh_token?}` → 201 `{refresh_token}` | 404 `unknown_account`; `POST /__fake/refresh-tokens/lookup` `{refresh_token}` → 200 `{sub, used, revoked}` | 404 `unknown_token`.
- New, dev page: `POST /__fake/forget-browser` → 200 `{forgotten: bool}` + `Set-Cookie: fake_bl_session=; Max-Age=0; Path=/; HttpOnly`, session dropped; `GET /__fake/avatars/{sub}.svg` → 200 `image/svg+xml` for `[A-Za-z0-9._-]{1,128}`, else 404; `GET /__fake/static/{file}` → 200.
- Public account never carries `password` or `seedRefreshToken`. `/__fake/log` and the dev page never carry a token, client secret or password. Unknown route → 404 `{"error":"not_found"}`.

## Tests
- fake-auth (`fake-auth/tests/`, FastAPI TestClient): `test_provider.py` (port of `test_fake_borderless.py`: PKCE, client auth, exact redirect, code single use + 60 s, rotation, reuse revokes family, revoke control, clock 30 d, `access_ttl`, `prompt=login` form, session reuse, split discovery, id_token verifies on JWKS); `test_e2e_page.py` (golden bytes: page, 400s, 401); `test_controls.py` (each control old + new, 404/409, log and public account free of token, secret, password); `test_dev_page.py` (never auto-continues; Continue-as names the session's person; no email/password input; 8 cards + aria-labels; badges per state; Changed vs file; claims without token; empty roster; error page escapes `redirect_uri`; `picture` in dev only; no external URL; forget clears cookie); `test_avatars.py` (deterministic, valid SVG, sub not echoed, bad sub 404); `test_cli.py` (flags, `--page dev` default config). Coverage `fake_auth` ≥ 90%; `ty` 0 diagnostics.
- Backend: integration files above over HTTP; unit files above canned; `test_seed_e2e.py`. `app` coverage ≥ 90% kept; `ty` no new diagnostics. `grep -rn "fixtures.borderless\|fake_oidc\|FakeBorderless" backend/` → no hits.
- E2E: none new. `frontend/e2e/borderless-signin.spec.ts` and the suite pass unchanged on the `./fake-auth` image (e2e page parity). Dev page: no Playwright (not Applika web; owner's fake-auth gate is pytest); phone layout in the owner's walk at 390×844.
- Verify: `make leaks && make fake-auth-gate && make api-gate && make e2e-gate`.

## Rules that bind
- `.claude/rules/quality-gates.md`: fake-auth gate = ruff format check, ruff check, ty (0 diagnostics, new project), pytest ≥ 90%, inside `make full-gate`. The workspace rule file gains a fake-auth section (main loop, outside git).
- `.claude/rules/no-secrets-in-repo.md`: synthetic client and accounts only; `make leaks` before every commit and push.
- `.claude/rules/changelogs.md`: `backend/CHANGELOG.md` `[Unreleased]` Changed (tests over HTTP / canned) + Removed (`tests/fixtures/borderless`). No CLI entry (CLI retired, ADR-0028).
- `.claude/rules/branches-and-commits.md`: from `develop`; `feat(fake-auth): …`, `test(auth): …`; no ticket key anywhere.
- `.claude/rules/beta-features.md`: no gate; no Applika user sees the fake.
- `.claude/rules/mobile-design.md`: phone layout ships with the dev page in slice 3, never later.
- `.claude/rules/prod-release-runbook.md`: no migration; the fake never runs in production; an agent runs nothing on production.
- `.claude/rules/no-agent-memory-in-repo.md`: no `agent-memory/` under `applika/`.
- `.claude/rules/non-destructive-migrations.md`, `migration-tests.md`: n/a, no revision.

## Risks
- Jinja escaping and whitespace differ from `html.escape` output: golden test catches; e2e specs read labels by text.
- FastAPI defaults (404 `detail`, 422, JSON spacing) differ from the stdlib server: custom handlers; integration + e2e prove the client side.
- testcontainers builds the image each backend session: first build about a minute, layer-cached after. Docker already required (Postgres, Redis).
- Issuer vs mapped port: only `FakeAuthTransport` knows the real address; clients never follow redirects (as today), so `borderless.test` never hits DNS.
- Canned unit replies drift from the fake; the integration suite is the parity check.
- `/__fake/*` unauthenticated, no CSRF (as today); new `POST /__fake/grants/{sub}` mints fake tokens. Both compose files bind `127.0.0.1`.
- daisyUI dark primary about 3.8:1, kept as the approved design draws it.
- `dev.js` has no JS test runner in fake-auth: owner's walk covers it.
- `pyjwt`, `cryptography` pinned in two projects: bump together.
- New `.github/` file: check merge-clean against any open infra branch before merge.

## Open
- ADR-0030 Accepted by the owner 2026-12-11; ADR-0026 carries the "Amended by ADR-0030" note.
- Faces from a hash of `sub` over board palettes: a person may not match the board's sample (PRD Assumptions). Per-person faces in `dev-accounts.json` only if the owner asks.
- Board `Wiring` row "Backend tests, `fake.transport()`, today's page, no flag": page part holds (container runs without `--page`); transport part superseded by Q1 (not visible on any board).
- PRD carries no [NEEDS CLARIFICATION].
