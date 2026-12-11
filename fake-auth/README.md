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

FastAPI, its pages Jinja2 templates. Python 3.14, uv.

## Run

```bash
cd fake-auth
uv sync
uv run python -m fake_auth --host 127.0.0.1 --issuer http://127.0.0.1:8081/api/auth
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
| `--config` | `data/accounts.json` | The client and the accounts. |
| `--host` | `0.0.0.0` | |
| `--port` | `8081` | |

It logs one line per request, the method and the path only: never a query,
a body, a header or a token.

## Accounts

`data/accounts.json` holds the synthetic client and the end-to-end accounts.
Nothing in it is real. The `seedRefreshToken` of the three `e2e-*` seeded
accounts equals `backend/app/scripts/seed_e2e.py`; a reset re-arms them.

## Endpoints

Under the issuer's path (`{issuer}`):

| | |
|---|---|
| `GET {issuer}/.well-known/openid-configuration` | Discovery. |
| `GET {issuer}/jwks` | The signing key. |
| `GET {issuer}/oauth2/authorize` | The sign-in page. With a browser session (cookie `fake_bl_session`) and no `prompt=login`, straight back with a code. `prompt=none` never shows a page. An unknown client or return address: a one-line 400 page, never a redirect. |
| `POST {issuer}/oauth2/authorize` | The page's form: an account's one-click button (`account=<sub>`), or email and password. Sets the session, goes back with `code`, `state`, `iss`. |
| `POST {issuer}/oauth2/token` | `authorization_code` and `refresh_token`, HTTP Basic client authentication. |
| `POST {issuer}/oauth2/revoke` | RFC 7009, HTTP Basic. |

At the root: `GET /health`. Any other path or method answers
`404 {"error": "not_found"}`.

### The sign-in page

Today's page, byte for byte (`templates/e2e_signin.html`, pinned by
`tests/golden/`): the heading "Sign in to Borderless (fake)", an Email and
Password form, and one button per account named by its email. The end-to-end
specs read exactly those.

## Controls

At `/__fake`, which Borderless does not have. Unauthenticated and without a
CSRF check: both stacks publish the fake's port on `127.0.0.1` only. Bodies
are JSON. No control lists token values; no answer and no log entry carries a
token, the client secret or a password.

| Control | Answer |
|---|---|
| `GET /__fake/accounts` | `200 {accounts: [...]}`, without passwords or seed tokens. |
| `POST /__fake/accounts` `{sub, email, membership?, email_verified?, name?, preferred_username?}` | `201` the account; `409 account_exists`; `400 invalid_request`. Gone at the next reset. |
| `POST /__fake/accounts/{sub}` `{membership?, email_verified?, deny?}` | `200` the account; `404 unknown_account`. `membership: null` drops the claim; `deny: true` refuses the next sign-in (`access_denied`). |
| `POST /__fake/grants/{sub}` `{refresh_token?}` | `201 {refresh_token}`: a new grant, as if the account had just signed in; `409 token_exists` when the chosen `refresh_token` is already known; `404 unknown_account`; `400 invalid_request`. |
| `POST /__fake/grants/{sub}/revoke` | `200 {revoked}`: every grant of the account ends; `404 unknown_account`. |
| `POST /__fake/refresh-tokens/lookup` `{refresh_token}` | `200 {sub, used, revoked}` for a token the caller holds; `404 unknown_token`. |
| `POST /__fake/clock` `{advance_seconds}` | `200 {now}`: the fake clock moves (codes live 60 s, a grant 30 days); `400 invalid_request` when it is not a finite number. |
| `GET /__fake/log` | `200` what the fake saw: authorize parameters, grants by account, token errors, revocations. |
| `POST /__fake/reset` | `200 {"status": "reset"}`: accounts back to the file; every code, grant, session and the log gone; the clock back; seed tokens re-armed. |

## Gate

```bash
make fake-auth-gate   # from the repository root
```

`ruff format --check`, `ruff check`, `ty check` (no diagnostic) and `pytest`
with coverage of at least 90% on `fake_auth`. `make full-gate` runs it, and
`.github/workflows/fake-auth-ci.yaml` runs it on every change under
`fake-auth/`.
