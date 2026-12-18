# Testing

Read this before writing or running a test: the unit-test helpers, the real E2E stack, the fake Borderless and the seed. What each spec covers is in [e2e-specs.md](e2e-specs.md).

The test setup for words and Portuguese is in [i18n.md](i18n.md); the jsdom polyfills Radix needs are in [timeline-reports-agenda.md](timeline-reports-agenda.md).

## E2E

Playwright drives the REAL stack — the built API image, the built static
frontend behind nginx, a real Postgres migrated with `alembic upgrade head` and
a real Redis. Nothing is mocked, and there is no `webServer` block.

```bash
./scripts/e2e.sh                           # from frontend/: up -> seed -> test -> down
./scripts/e2e.sh e2e/smoke.spec.ts         # args are forwarded to `playwright test`
KEEP_STACK=1 ./scripts/e2e.sh              # leave the stack up to debug
```

A failed run saves the API and fake Borderless logs to
`test-results/e2e-stack.log` before teardown (CI uploads `test-results/` on
failure) and prints the last API lines.

`pnpm e2e` on its own will NOT work: `e2e/support/auth.ts` needs the `E2E_*`
variables that `frontend/scripts/e2e.sh` exports after seeding the real users. The suite
runs serially (`workers: 1`) against one shared real database, so specs must be
read-only or clean up after themselves.

**The job board in E2E.** `docker-compose.e2e.yml` also runs
`worker` and `scheduler` (`applika-e2e-worker`/`-scheduler`, the
`applika-e2e-api` image with `pull_policy: never`, the commands of ADR-0016,
`depends_on: api: service_healthy`). They share the API's env through the
`x-api-environment` anchor, which sets `JOBS_SCRAPERS: fixture` and
`JOBS_FIXTURE_PATH: /fixtures/postings.json`
(`./backend/tests/fixtures/jobs:/fixtures:ro`): the fixture scraper serves
every enabled source from that file, so the suite never reaches himalayas.app
or remoteok.com — and never navigate a job's `job_url`. `JOBS_INGEST_CRON` is
`0 0 1 1 *` so the scheduler never fires during a run; the only ingest is the
admin's "Run now".

**Borderless sign-in in E2E (ADR-0026, ADR-0032).** The stack runs
`borderless-fake` (the `fake-auth/` project, `python -m fake_auth`, on its
OWN test-only image `applika-e2e-borderless-fake`, built from
`fake-auth/Dockerfile` with the synthetic `data/accounts.json` baked in;
never on the API image, which holds no fake code. It serves today's sign-in
page byte for byte. The image's entrypoint runs the fake, so
`command:` holds flags only: `--issuer http://borderless-fake:8081/api/auth
--public-url http://127.0.0.1:8181 --access-ttl 2`. Published on
`127.0.0.1:8181`; the healthcheck reads `/health` at its root with the
image's `python`, as the image has no curl or wget). The API's env names
that issuer, the SYNTHETIC client of `accounts.json`
(`applika-fake-client`, `applika-fake-client-secret-not-real`) and
`BORDERLESS_REDIRECT_URI=http://127.0.0.1:8100/api/auth/borderless/callback`;
nobody calls the real Borderless or GitHub. Every provider endpoint sits
under the issuer's path: the browser opens the sign-in page at
`:8181/api/auth/oauth2/authorize`, the API reaches the rest in-stack. The
controls sit at the fake's ROOT: `POST /__fake/accounts/{sub}`
(`{membership?, email_verified?, deny?}`), `POST /__fake/grants/{sub}/revoke`,
`GET /__fake/log` (`authorize` params, `grants` by sub, `revokes`; never a
secret or a token), `POST /__fake/clock`, `POST /__fake/reset` (every
control: `fake-auth/README.md`).
`frontend/scripts/e2e.sh` waits for `:8181/health`, POSTs `/__fake/reset`
BEFORE the seed (it re-arms every `seedRefreshToken`; the first membership
check rotates it), exports `E2E_BORDERLESS_URL`, and keeps the api and fake
logs on failure. **A spec never POSTs `/__fake/reset`**: the fake would
forget the seeded users' rotated refresh tokens and their next refresh would
end their web sessions. The seed binds the three seeded users to their fake
accounts every run (`e2e-user` PSP, `e2e-admin` and `e2e-discord` BASE — so
every seeded rail has Reports — e2e-user with a GitHub identity, every prompt
answered); `loginAs` still installs real cookies. With `--access-ttl 2`
almost every session refresh and report request refreshes at the fake.
`e2e/support/auth.ts`: `BORDERLESS_ACCOUNTS` mirrors the fake's accounts
(`sub`, `email`, `password`: `user` (seeded, never through the web),
`free`, `starter`, `unverified`, `revoke`, `logout`), `borderlessUrl(path)`,
`signInWithBorderlessButton(page)` (the CTA of the tree the viewport shows,
named "Continue with Borderless", `exact: true`, at every width) and `signInWithFake(page, email)`
(`/login` → the button → the fake's page → that account's one-click button
named by its email → back on the web origin; only in a context with NO fake
session — with one the fake answers straight back and its page never shows).

**Phone in E2E (PRD 0021, ADR-0027).** No phone project: `playwright.config.ts`
keeps one Desktop Chrome project, and a phone case sets the viewport itself
(`test.use({ viewport: PHONE })` or `page.setViewportSize`), so the serial
order and `--project` stay as they are. `e2e/support/phone.ts` has `PHONE`
(390×844), `expectPhoneTargets(page, atLeast, exclude?)` (every rendered
control's box at least 44×44, and a floor on how many were measured;
`exclude` is a named, commented selector list of today's desktop components a
board reuses at their desktop size, never a loose filter) and
`expectNoSidewaysScroll` (the document AND, as a guard, the phone shell's
one `<main>`) and `expectDocumentScrolls` (`<main>` is no scroll
container, a tall page scrolls the document, the tab bar stays 14px off
the viewport's bottom; Today and Cycles, where the back bar is also
`sticky`).

**In E2E every context starts with the notice acknowledged**
(`e2e/support/cookie-notice.ts` `COOKIE_NOTICE_ACKNOWLEDGED`, the config's
`storageState`), like a user who already consented. A context made with
`browser.newContext()` passes it too. A test about the notice calls
`showCookieNotice(page)` before its first navigation
(`shell-responsive.spec.ts`).

## Unit tests on a phone

- **Tests.** `src/test/setup.ts` answers `matchMedia` `false`, so every test
  renders desktop. `src/test/phone.ts` `mockPhoneViewport()` makes the phone
  query match for one test and `setPhone(false)` turns the screen past md.
  A CSS-switched screen renders BOTH trees in jsdom: scope queries by the
  tree's `data-slot`. `src/test/phone-screens.tsx` `renderPhoneScreen(path,
page)` renders a route in the phone shell with the query client, the cycle
  context and the messages in the VIEWER's zone (the setup's provider is
  UTC; run the Agenda's tests under `TZ=UTC` and `TZ=Asia/Tokyo`);
  `renderPhonePage(page)` renders a page alone (no shell) on a phone
  viewport and returns `viewport`, for the `setPhone(false)` checks that the
  page swaps to today's desktop body (the desktop shell needs a
  `LocaleProvider`, the page alone does not); `renderShellAcrossMd(path,
  page)` renders it inside the real `AppShell` with a `LocaleProvider` and
  returns `viewport`, so `setPhone(false)` remounts the page as the app
  does (the draft and CV editor crossing tests). A test's
  `vi.mock("@/contexts/auth-context")` factory must not `await
  import("@/test/phone-screens")`: that module imports the mocked one, and
  the run hangs; import `SAM` at the top instead;
  `src/test/navigation.ts` is a `next/navigation` stand-in whose
  `useSearchParams` follows `pushState`/`replaceState`/`popstate`;
  `src/test/timeline-dialog-stub.tsx` stands in for `TimelineEventForm`
  (Cancel, Save — which refreshes the applications in close mode only, as
  the real form does — and Radix's `onCloseAutoFocus` on unmount).
  `e2e/shell-responsive.spec.ts` walks the phone shell at
  390×844; `e2e/phone.spec.ts` the public screens (`/`, `/cookie-policy`,
  `/mcp`; `/device` and `/cli/code` answer like any unknown page), the core
  screens and the Account hub as e2e-user,
  every account-area, job and CV board read-only, the new master CV and an
  application's CV copy, the admin console's v2 and v3 boards as e2e-admin
  (a private company approved on the phone included) and Logout in a
  disposable account (see [`e2e/phone.spec.ts`](e2e-specs.md#e2ephonespects));
  `borderless-signin.spec.ts` option C's states, option A at md and up and
  the welcome choice; `headers.spec.ts` the public and app headers.
