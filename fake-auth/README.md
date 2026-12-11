# fake-auth

A fake [Borderless](https://borderlesscoding.com) OpenID Connect provider, for
tests and local runs only. Applika signs in through it on the local stack
(`docker-compose.yml`) and on the end-to-end stack (`docker-compose.e2e.yml`).
It never runs in production, its image is never published, and nothing of it
enters the API's image (ADR-0026 §12, ADR-0030).

It plays what Borderless gave Applika, as a confidential client with PKCE:
discovery, a sign-in page, the code exchange with its PKCE and client checks,
refresh with rotation and reuse refusal, refusal on demand, JWKS (Ed25519,
EdDSA id_tokens), revocation, a controllable clock, a log and a reset. Its
state lives in memory: a restart ends every grant.

Two sign-in pages, one server (ADR-0030 §5):

- `--page e2e`, the default: today's page, byte for byte, for the end-to-end
  stack and the backend tests.
- `--page dev`: the dev sign-in page, for the local stack only. One card per
  made-up person of `data/dev-accounts.json`, one click to sign in, and a menu
  of quick controls per card. See [The dev page](#the-dev-page).

FastAPI, its pages Jinja2 templates, the dev page styled with daisyUI 5.6.14's
own prebuilt `static/daisyui.css` (vendored with its MIT licence,
`static/daisyui.LICENSE`: no Node, no CDN, works offline). Python 3.14, uv.

## Run

```bash
cd fake-auth
uv sync
uv run python -m fake_auth --host 127.0.0.1 --issuer http://127.0.0.1:8081/api/auth
uv run python -m fake_auth --page dev --host 127.0.0.1 --issuer http://127.0.0.1:8081/api/auth
```

`--host 127.0.0.1` keeps the unauthenticated controls on your machine only:
the default `0.0.0.0` is for the image, whose port both compose files publish
on `127.0.0.1`.

Or its image, the way both compose files run it:

```bash
docker build -t applika-fake-auth fake-auth
docker run --rm -p 127.0.0.1:8081:8081 applika-fake-auth \
  --issuer http://127.0.0.1:8081/api/auth
```

| Flag | Default | |
|---|---|---|
| `--issuer` | required | The issuer. Every provider endpoint sits under its path, as on Borderless (`…/api/auth`). |
| `--public-url` | none | Where the browser reaches the fake when the API reaches it by another host (compose): discovery advertises the sign-in page there, every other endpoint on the issuer. |
| `--access-ttl` | `3600` | Access-token life in seconds (`2` on the end-to-end stack). |
| `--page` | `e2e` | The sign-in page: `e2e` (today's) or `dev` (the cards). |
| `--config` | `data/accounts.json`, `data/dev-accounts.json` with `--page dev` | The client and the accounts. |
| `--host` | `0.0.0.0` | |
| `--port` | `8081` | |

It logs one line per request, the method and the path only: never a query,
a body, a header or a token.

## Accounts

`data/accounts.json` holds the synthetic client and the end-to-end accounts.
Nothing in it is real. The `seedRefreshToken` of the three `e2e-*` seeded
accounts equals `backend/app/scripts/seed_e2e.py`; a reset re-arms them.

`data/dev-accounts.json` holds the dev roster: the same synthetic client and
eight made-up people, one per membership, a second PSP member, one with no
membership claim, one whose email is not verified and one Borderless refuses.
No password and no seed refresh token. To add a person, add an object to
`accounts`:

```json
{
  "sub": "dev-ana-ribeiro",
  "email": "ana.ribeiro@dev.applika.test",
  "name": "Ana Ribeiro",
  "preferred_username": "ana.ribeiro",
  "email_verified": true,
  "membership": "PSP",
  "deny": false,
  "note": "PSP member. Signs in with the PSP badge."
}
```

`membership` is `PSP`, `BASE`, `STARTER`, `FREE` or `null` (no claim); `deny`
(optional) makes Borderless refuse the sign-in; `note` (optional, not a claim)
says what the person is for. Made-up values only. The local stack mounts
`fake-auth/data`, so `docker compose restart borderless-fake` reads the change.

## Endpoints

Under the issuer's path (`{issuer}`):

| | |
|---|---|
| `GET {issuer}/.well-known/openid-configuration` | Discovery. |
| `GET {issuer}/jwks` | The signing key. |
| `GET {issuer}/oauth2/authorize` | The sign-in page. e2e: with a browser session (cookie `fake_bl_session`) and no `prompt=login`, straight back with a code. dev: the cards every time, never straight back. `prompt=none` never shows a page: back with a code on a session, else `login_required`. An unknown client or return address: a 400 page, never a redirect (e2e: one line; dev: what Applika sent, what is registered, how to fix it). |
| `POST {issuer}/oauth2/authorize` | The page's form: an account's one-click button (`account=<sub>`), or email and password (e2e; an account with no password never signs in that way). Sets the session, goes back with `code`, `state`, `iss`. |
| `POST {issuer}/oauth2/token` | `authorization_code` and `refresh_token`, HTTP Basic client authentication. |
| `POST {issuer}/oauth2/revoke` | RFC 7009, HTTP Basic. |

At the root: `GET /health`. Any other path or method answers
`404 {"error": "not_found"}`.

### The sign-in page

Today's page, byte for byte (`templates/e2e_signin.html`, pinned by
`tests/golden/`): the heading "Sign in to Borderless (fake)", an Email and
Password form, and one button per account named by its email. The end-to-end
specs read exactly those.

### The dev page

`--page dev` (`templates/dev/`, `static/`): the local stack's sign-in page.

- A "Local development only" note: it is not Borderless, and every account,
  membership and token on it is made up.
- One equal card per person: a face drawn from the `sub`, the name,
  `@username`, the membership badge ("No membership" with no claim), "Email
  not verified", "Refuses sign-in" and "Changed" when they apply, the email
  (with a check when verified), the `sub` and the note. "Sign in" sends that
  person back to Applika in one click (screen readers hear "Sign in as
  <first name>"). Never a password, a token or anything from Applika.
- It never sends anyone back on its own: a browser already signed in to the
  fake gets "Continue as <first name>" and "Forget this browser" above the
  cards. There is no email and password form.
- Search by name, username or email, and filters by membership or edge case
  with their counts.
- The `{ }` button shows the id_token claims the fake would sign now, changes
  included (no token value); the `⋯` menu changes the membership (or drops
  the claim), the email check and the refusal for this run, ends the person's
  sessions and undoes the changes, through the `/__fake` controls. "Reset
  fake" resets the whole fake after a confirmation.
- The id_token's `picture` is the person's face
  (`{public URL or issuer origin}/__fake/avatars/<sub>.svg`); the e2e page's
  claims are unchanged.
- daisyUI 5's light or dark tokens, following the system; square boxes;
  44 px buttons and fields; the system font. Below 768 px: one column, the
  filters scroll sideways, the menu, the claims and the reset open as bottom
  sheets, and "Reset fake" is an icon. Nothing loads from outside the fake
  (and its `Content-Security-Policy` says so).

## Controls

At `/__fake`, which Borderless does not have. Unauthenticated and without a
CSRF check: both stacks publish the fake's port on `127.0.0.1` only. Bodies
are JSON. No control lists token values; no answer and no log entry carries a
token, the client secret or a password.

| Control | Answer |
|---|---|
| `GET /__fake/accounts` | `200 {accounts: [...]}`, without passwords or seed tokens. |
| `POST /__fake/accounts` `{sub, email, membership?, email_verified?, name?, preferred_username?}` | `201` the account; `409 account_exists`; `400 invalid_request`. Gone at the next reset. |
| `POST /__fake/accounts/{sub}` `{membership?, email_verified?, deny?}` | `200` the account; `404 unknown_account`; `400 invalid_request` when `membership` is not a string or `null`, or a flag not a boolean. A key left out changes nothing; `membership: null` drops the claim; `deny: true` refuses the next sign-in (`access_denied`). |
| `POST /__fake/grants/{sub}` `{refresh_token?}` | `201 {refresh_token}`: a new grant, as if the account had just signed in; `409 token_exists` when the chosen `refresh_token` is already known; `404 unknown_account`; `400 invalid_request`. |
| `POST /__fake/grants/{sub}/revoke` | `200 {revoked}`: every grant of the account ends; `404 unknown_account`. |
| `POST /__fake/refresh-tokens/lookup` `{refresh_token}` | `200 {sub, used, revoked}` for a token the caller holds; `404 unknown_token`. |
| `POST /__fake/clock` `{advance_seconds}` | `200 {now}`: the fake clock moves (codes live 60 s, a grant 30 days); `400 invalid_request` when it is not a finite number. |
| `GET /__fake/log` | `200` what the fake saw: authorize parameters, grants by account, token errors, revocations. |
| `POST /__fake/reset` | `200 {"status": "reset"}`: accounts back to the file; every code, grant, session and the log gone; the clock back; seed tokens re-armed. |

Only with `--page dev` (the e2e fake answers `404` to them):

| Route | Answer |
|---|---|
| `POST /__fake/forget-browser` | `200 {forgotten}` and `Set-Cookie: fake_bl_session=; Max-Age=0; Path=/; HttpOnly`: this browser's session with the fake ends. |
| `GET /__fake/avatars/{sub}.svg` | `200 image/svg+xml`, the face drawn from the `sub` (URL-encoded in the path), for any `sub` of 1 to 256 characters without a `/` (on the roster or not); `404` otherwise. |
| `GET /__fake/static/{file}` | `200`: `daisyui.css`, `app.css`, `dev.js`; `404` for anything else. |

## Gate

```bash
make fake-auth-gate   # from the repository root
```

`ruff format --check`, `ruff check`, `ty check` (no diagnostic) and `pytest`
with coverage of at least 90% on `fake_auth`. `make full-gate` runs it, and
`.github/workflows/fake-auth-ci.yaml` runs it on every change under
`fake-auth/`.
