# ADR-0030: The fake Borderless becomes its own project, fake-auth; backend integration tests reach it over HTTP in a test container, and backend unit tests use canned replies (amends ADR-0026 §12)

**Status:** Accepted by LuisMSoares on 2026-12-11 · **Date:** 2026-12-11 · **Deciders:** LuisMSoares · **Amends:** ADR-0026 §12 (how backend tests reach the fake)

## Context

ADR-0026 §12 says: "Backend tests drive it in-process through an httpx transport; the E2E stack and local runs serve it over HTTP. The E2E stack serves it from its own test-only image, never the API image."

Today the fake is `backend/tests/fixtures/borderless/`: one standard-library server (`fake_oidc.py`), its synthetic `accounts.json`, its `Dockerfile` and `.dockerignore`, with its own tests in `backend/tests/unit/test_fake_borderless.py`. Six backend test files import it (both conftests, the sign-in helper `borderless_flow.py`, `test_borderless_oidc.py`, `test_session_lifecycle.py` and the fake's own tests), and seven more use it through fixtures, all inside the test process. Unit tests also use it to sign bad identity tokens, rotate its key, mint refresh tokens and add accounts.

The owner, 2026-12-11 (PRD 0025): "i want to use this artifact to create a new project in a folder fake-auth alongside backend and frontend, use fastapi and build the frontend in jinja2 using daisy ui, remove all files related to this fake auth inside backend test folder and move to this new one". Asked how backend tests reach the fake once it leaves the backend, he answered "over http with test containers for integration tests", and for unit tests "use mocked data". He chose to vendor daisyUI's prebuilt stylesheet ("Vendored daisyui.css") and an own gate and CI workflow for the project ("Own gate + own workflow").

## Decision

1. **Own project.** The fake lives in `fake-auth/`, beside `backend/` and `frontend/`, with its own `pyproject.toml` and `uv.lock`. Its server is FastAPI, its pages Jinja2 templates, its look daisyUI 5.6.14's prebuilt `daisyui.css` committed with its MIT licence, plus a small `app.css`. No Node and no CDN. Nothing of the fake stays under `backend/tests/`.
2. **How backend tests reach it** (replaces ADR-0026 §12 "Backend tests drive it in-process through an httpx transport"). Backend integration tests reach the fake over HTTP, in a container that testcontainers builds from `fake-auth/Dockerfile` and starts once per test session, reset before each test that uses it. Backend unit tests never start or call the fake: they answer the provider's calls with canned replies, and sign their identity tokens with a key made in the test. The rest of §12 stands: the E2E stack and local runs serve the fake over HTTP from its own test-only image, never the API image.
3. **Boundary.** Backend tests import no code of `fake-auth`, and `fake-auth` imports nothing from `app`. Backend tests read one file of it, the end-to-end accounts (the synthetic client and the e2e seed's refresh tokens), and build its image.
4. **Controls over HTTP.** What integration tests did in-process becomes a `/__fake` route: add an account, issue a refresh token for an account, list accounts, and look up a refresh token the caller already holds (facts only). No control lists token values, and `/__fake/log` stays free of tokens, secrets and passwords.
5. **Two pages, one server.** Without a flag the fake serves today's sign-in page byte for byte, for the E2E stack and the backend tests. `--page dev` serves the dev sign-in page (PRD 0025) for the local stack only.
6. **Gate and CI.** `make fake-auth-gate` (ruff format check, ruff check, ty with zero diagnostics, pytest with coverage of at least 90%) runs inside `make full-gate`. `.github/workflows/fake-auth-ci.yaml` runs it on changes to `fake-auth/**`; backend CI and frontend CI also run on `fake-auth/**`, since both build its image.
7. **Never production.** The fake is not in the API image, not published to Docker Hub and has no CD. Its image stays test-only (ADR-0026 §12; PRD 0020 clarification "never store this in the original api image, this is only used during testing").

## Consequences

- A backend integration run builds one more image (layer-cached after the first build) and starts one more container. Docker is already required for Postgres and Redis.
- Unit tests no longer prove the OpenID client against a working provider; the integration tests do. Canned replies can drift from the fake, and the integration suite is the check.
- `pyjwt` and `cryptography` are pinned in two projects and are bumped together.
- A change under `fake-auth/` runs three CI workflows.
- The backend's coverage floor keeps counting only `app/`; `fake-auth` has its own floor of 90%.
- On acceptance, ADR-0026 gets "Amended by ADR-0030 (§12: backend integration tests reach the fake over HTTP; unit tests use canned replies)".

## Alternatives considered

- Import `fake-auth` as a package into the backend tests and keep the in-process transport: rejected by the owner ("over http with test containers for integration tests").
- Unit tests on the fake's container too: rejected by the owner ("use mocked data").
- Copy daisyUI's tokens into a hand-written stylesheet: not chosen; the owner picked the vendored `daisyui.css`.

## Non-goals

- Any change to Applika's sign-in, the end-to-end page or the end-to-end specs.
- A package shared between the backend tests and `fake-auth`.
- Running the fake anywhere but developer machines, CI and the E2E stack.
- Authenticating the `/__fake` controls.
