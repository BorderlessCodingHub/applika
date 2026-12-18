# Testing and the seed script

Read this before writing tests, adding fixtures, or changing anything `scripts/seed_mock_data.py` sends.

## Testing

Uses pytest with testcontainers for integration tests:
- Postgres container spun up per test session
- `async_client` fixture overrides dependencies to use test DB
- Base data seeded via `base_data()` helper

See `tests/` for test fixtures and test files. Beta features in tests (`jobs_beta`,
`cvs_beta`): [beta-features.md](beta-features.md#access-adr-0018). The rate
limiter is off in tests: [architecture.md](architecture.md#rate-limiting-adr-0015).

## Sign-in and Borderless tests

- **Tests**: `async_client`/`admin_client` override `get_current_user` (no session needed). No test reaches the real Borderless (ADR-0030): `tests/conftest.py` overrides `BorderlessOidcClientDp` with `oidc_client`, a client that reaches nobody (`ConnectError` "no Borderless in this test", so Borderless reads as unavailable), and `BorderlessAccessStoreDp` with an in-memory `MemoryAccessStore` (`access_store`; `redis_client` removes that override, so real-Redis tests use the real store), clears the decrypt cache in every test, and `FakeGitHubOAuthService` replaces `GitHubOAuthServiceDp`. Integration tests bring the fake Borderless, the `fake-auth/` project (discovery, a sign-in page, the code exchange with PKCE and HTTP Basic, refresh with rotation and reuse refusal, a controllable clock, JWKS/EdDSA, revocation; synthetic client and accounts in `fake-auth/data/accounts.json`, the one file of it the backend reads, as `BORDERLESS_CONFIG`), over HTTP: `fake_auth_container` (`tests/integration/conftest.py`, session) builds its image from `fake-auth/Dockerfile` with testcontainers and starts it on the issuer `http://borderless.test/api/auth`; `fake_auth` (per test) resets it, overrides `BorderlessOidcClientDp` with `fake_auth.oidc_client()` and is a `FakeAuth` handle (`tests/fake_auth.py`) on its `/__fake` controls (`add_account`, `issue_refresh_token`, `accounts`, `set_account`, `revoke_grants`, `advance`, `log`, `reset`, `token_known`: no control lists token values, so a test checks a token it holds); `FakeAuthTransport` sends `borderless.test` to the container's mapped port, so URLs and cookies keep the issuer's host. Unit tests never start or call the fake: `tests/borderless_canned.py` answers with canned replies (`CannedBorderless`: discovery, JWKS, token, revoke routes, each a response, a callable or a list; `grant`, `oauth_error`, `timeout`, `unreachable`, `delayed`) and id_tokens signed with a key made in the test run. `bind_borderless(session, user_id, …, fake=fake_auth)` binds a user with an encrypted refresh token the fake knows (set through its controls; no `fake`: database rows only); `reports_badge` = a PSP member with a live access key (the gate calls nobody); `bound_user` binds the base user to the fake account `bl-user` (both in `tests/integration/conftest.py`). `tests/borderless_flow.py` drives login → the fake's sign-in page (`fake_browser(fake_auth)`) → the callback on `real_client`. A test that sends a real token uses `real_client` (`tests/integration/conftest.py`, the real dependency on `redis_client`) and opens a session through `tests/sessions_seed.py` (`open_session` = row + keys, `live_access_token` = keys only)

## MCP token tests

- **Tests**: `mcp_token_read`, `mcp_token_read_write`, `mcp_token_full` (`tests/conftest.py`, the base user, on the integration `redis_client`) and `open_mcp_token` (`tests/sessions_seed.py`) mint tokens at run time; they are never written to a file. Examples and docs use only `applika_mcp_fake_…` (the gitleaks rule `applika-mcp-token` allowlists that prefix alone)

## Seed Script Rule

**Always keep `scripts/seed_mock_data.py` up to date and working.**

The seed script exercises the full public API to create realistic mock data. It is the fastest way to verify that all endpoints work end-to-end after changes.

When you add or modify any of the following, update the seed script accordingly:
- New required or optional fields on `POST /applications`, `POST /applications/{id}/timeline` or `POST /applications/{id}/finalize` (the no-body close and the outcome body)
- New enums (e.g., `work_mode`, `experience_level`, `salary_period`, `currency`, `mode`, `availability`)
- New support data endpoints (`/supports` holds `platforms` only since ADR-0028) — update the `/supports` fetch and field extraction
- The timeline: `seed_timeline()` drives every application through `/timeline` (one initial screening each, typed interviews, interviews of type `unknown` where it used to write notes - the API refuses `note` and `feedback` with 422, an offer or denied outcome), half the finalized ones through the outcome finalize body, the rest finalize without a body and, for some, reopen. Every interview is logged as happened (`occurred: true`) and every stage, the plain outcome event too, is reported or skipped through `PUT /applications/{id}/timeline/{event_id}/report` (`stage_report()`, `answer_stage()`) before the next write: since ADR-0033 an unanswered last stage is 409 EVT-1017 for every user. The `/steps` routes and the 0.1.4 `/finalize` body left with applika-cli (ADR-0028)
- Renamed or removed fields that the seed script currently sends
- New endpoints the seed script should exercise to keep coverage complete
- Changes to authentication (cookie name, token format)
- New or changed fields on `POST /base-cvs` — `seed_base_cvs()` creates 3 master CVs and asserts the 4th is refused with 409
- New or changed behaviour on the `/pdf` export routes — `seed_cv_pdfs()` posts to both at the end of the run and checks the bytes start with `%PDF-`
- New or changed fields on `/applications/{id}/cv` — `seed_application_cv()` gives roughly half the applications a CV copy and runs the full create → read → update → delete → recreate round trip on the first one, asserting the 2nd copy is refused with 409
- Tailoring by keywords and the fit (ADR-0017) — `seed_keyword_copy()` makes the second seeded CV copy with `tailoring: 'keywords'` on the first master CV, against `KEYWORDS_JOB_DESCRIPTION` (written so the reorder is guaranteed), asserts `adjustments` is non-empty and `was_ai_generated` is false, then asserts `GET /applications/{id}/cv/fit` answers a `score` from 0 to 100
- New or changed fields on `/applications/drafts*` — `seed_drafts()` creates one draft that gets a CV copy and is finished into a normal application, and one draft that is left open with a CV copy attached; it asserts the open one never appears in `GET /applications`. The finished draft sends its own `application_date` on create and calls `finish` with no body, asserting the finished application keeps that stored date rather than today's
- Saved job searches — `seed_job_searches()` deletes any left from a previous run, then creates, renames, lists and deletes one, fills the cap of 10 and asserts the 11th is refused with 409
- Drafts from a job — `seed_draft_from_job()` starts one draft from the first job of `GET /jobs` with no application, the first master CV and `tailoring: 'keywords'`, and asserts `job_id`, `has_cv` and the job's `application` mark; with no jobs (no worker run on the dev stack) it logs the skip
- Beta features (ADR-0018, ADR-0021) — `has_jobs_feature()` and `has_cvs_feature()` read `GET /users/me/features` right after `/supports`; without `jobs` the script skips `seed_job_searches()`; without `cvs` it skips `seed_base_cvs()`, `seed_cv_pdfs()`, `seed_application_cv()` and `seed_drafts()`; `seed_keyword_copy()` and `seed_draft_from_job()` need both. It prints why (an admin enrols the seed user at `/admin/features`) and never fails on the gate. A new gated feature adds its own check here. `app/scripts/seed_e2e.py` resets the features on every run, `jobs`, `cvs` and `platform_insights` alike: back to `beta` (`released_at` NULL), `e2e-user` on its list, `e2e-discord` off it, every opt-out of `e2e-admin` gone; it fails loudly when any of those rows is missing (run `alembic upgrade head` first)
- Device sessions (ADR-0019) — the pasted `ACCESS_TOKEN` must be the `__access` cookie of a **live** browser session (its JWT carries `sid`; a token from before the release, or from a browser that logged out or was revoked, is 401 `Session expired`). `app/scripts/seed_e2e.py` opens every e2e session through `OpenSessionUseCase` (a `user_sessions` row + its Redis keys): one `borderless` session per seeded user (each user bound to its fake Borderless account with the account's `seedRefreshToken`, no Redis access key, see `seed_e2e.py`; `frontend/scripts/e2e.sh` POSTs the fake's `/__fake/reset` first) and one MCP token for `e2e-user` (ADR-0028: `CreateMcpTokenUseCase`, device "e2e-mcp", scope `read`), printed as `mcp_token` (only in the seed's stdout, never in a file) and exported by `frontend/scripts/e2e.sh` as `E2E_MCP_TOKEN`
- **A 429 is waited out, never treated as a failure** (ADR-0015): the script's `httpx.Client` uses `RetryOn429Transport`, which reads `Retry-After` on a 429 and resends the exact same request once. The dev/e2e compose stacks already raise `RATE_LIMIT_DEFAULT`/`RATE_LIMIT_AUTH` so a normal run never trips it; the retry only matters against a stock, un-raised stack

After any such change, run it (`uv run task seed` against the dev stack) and
confirm it completes without errors against a fresh database.

```bash
# The API must be up on :8000 (`uv run task run` or the dev compose stack);
# the script asks for the `__access` cookie of a live browser session
uv run task seed
```
