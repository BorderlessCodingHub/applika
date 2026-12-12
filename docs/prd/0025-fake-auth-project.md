---
PRD: 0025
title: The fake Borderless as its own project, with a dev sign-in page
status: Approved
approved: 2026-12-11 by LuisMSoares ("yes approve")
owner: LuisMSoares
created: 2026-12-11
related-adrs: [0018, 0026, 0030]
related-prds: [0020-borderless-oidc-sign-in.md]
design: docs/artifacts/fake-borderless-dev-signin/   # workspace root, outside git; Approved 2026-12-11
---

# PRD 0025 — The fake Borderless as its own project, with a dev sign-in page

## In the owner's words

> i want to use this artifact to create a new project in a folder fake-auth alongside backend and frontend, use fastapi and build the frontend in jinja2 using daisy ui, remove all files related to this fake auth inside backend test folder and move to this new one

"this artifact" is the approved design of the fake Borderless dev sign-in page. Its own brief, from the design session (verbatim):

> i want a redesign of the borderless fake page were we select which user to sign in, create a card for every user, displaying a fake avatar, name, memberships and more, you can keep the current version to be use during e2e tests, but create a new version only to be used during development testing

Round 1 of the design (verbatim): "change to retangular shapes with all cards symetrical and with equal spacing, in the current artifact each card have its own size and the buttons are not alligned from ine card to another"

## Clarifications

- Q (design gate): "Do you approve [the fake Borderless dev sign-in canvas] as it is now?" → A: "Approve it as is (Recommended)". Saved as Approved 2026-12-11.
- Q1: "How should the backend tests reach the fake once it leaves backend/tests? Today 6 backend test files import FakeBorderless and run it in-process (no network), as ADR-0026 §12 says." → A: "over http with test containers for integration tests". The owner was told this changes ADR-0026 §12 ("Backend tests drive it in-process through an httpx transport") and needs a new ADR (ADR-0030).
- Q2: "What happens to the backend UNIT tests that use the fake today? tests/unit/test_borderless_oidc.py and test_refresh_badges.py drive the fake in-process: they sign bad id_tokens (wrong key, wrong aud, expired), rotate the signing key, mint refresh tokens and add accounts." → A: "use mocked data". Read as: unit tests stop using any fake and answer the provider's calls with canned data; only integration tests use the fake's container.
- Q3: "How do the Jinja2 pages get daisyUI?" → A: "Vendored daisyui.css (Recommended)". Option text: "Commit daisyUI's own prebuilt daisyui.css (pinned version, MIT licence kept) under fake-auth/static, plus a small app.css for layout (grid, flex, gaps). Real daisyUI classes (card, btn, badge, modal, toggle, tabs), works offline, no Node anywhere. Cost: no Tailwind utility classes; layout is written in app.css."
- Q4: "How is the new fake-auth project gated and checked in CI?" → A: "Own gate + own workflow (Recommended)". Option text: "make fake-auth-gate runs ruff format --check, ruff check, ty and pytest with coverage of at least 90% (the backend's floor), and joins make full-gate. A new .github/workflows/fake-auth-ci.yaml runs it on PRs that touch fake-auth/**. Backend CI builds the fake-auth image through testcontainers for its integration tests. Cost: one new workflow file."
- Design session, 2026-12-11 (answers recorded in the design's README, verbatim or the option chosen): accounts "New dev roster (Recommended)"; card actions "Sign in + quick controls (Recommended)"; card details answered by pasting the Borderless integration spec (credentials replaced), read as "a card shows the id_token claims"; look "Neutral dev-tool look", then "use tokens from daisy ui".

## Problem

The fake Borderless that every test and the local stack sign in through lives inside the backend's test folder, as one hand-written standard-library server with its accounts and its image recipe beside it. Backend tests run it inside their own process. Its sign-in page is a bare form made for the end-to-end specs: a developer on the local stack sees a list of e2e email addresses, cannot tell what each account will send to Applika, and once signed in the fake sends the browser straight back as the same person, so switching people means clearing cookies. The owner wants the fake to be a project of its own, on the frameworks he named, with a development page of one card per person, and nothing of it left in the backend's test folder.

## Users and stories

- US1 (P1) A developer on the local stack picks who signs in to Applika from one card per made-up person, in one click, and can switch person on the next sign-in.
- US2 (P1) The end-to-end suite signs in exactly as today, with no change to any spec.
- US3 (P1) The backend integration tests drive the fake over HTTP in a container the test run starts; the backend unit tests use canned replies and never start the fake.
- US4 (P1) The fake's project passes its own gate locally and in CI, and the full gate runs it.
- US5 (P2) A developer changes a person's membership, email verification or refusal, ends their sessions, undoes the changes, resets the fake, or makes the browser forget who it signed in as, from the page.
- US6 (P2) A developer reads the identity-token claims a person would send before signing in as them.
- US7 (P2) A developer on a phone gets the same page in one column, with bottom sheets.
- US8 (P3) A developer whose sign-in cannot start sees what Applika sent, what is registered and how to fix it.

## Requirements

- R-001 The fake Borderless lives in its own project, in a folder named fake-auth beside the backend and the web app. (owner: "create a new project in a folder fake-auth alongside backend and frontend")
- R-002 The fake's server is built with FastAPI, and its pages with Jinja2 templates styled with daisyUI. (owner: "use fastapi and build the frontend in jinja2 using daisy ui")
- R-003 No file of the fake remains in the backend's test folder: its server, its accounts, its image recipe and its own tests move to the new project. (owner: "remove all files related to this fake auth inside backend test folder and move to this new one")
- R-004 The fake keeps every behaviour Applika and the tests rely on today: discovery, keys, the sign-in page, the code exchange with its PKCE and client checks, refresh with rotation and reuse refusal, refusal on demand, revocation, the controllable clock, the log and the reset. (PRD 0020 R-024)
- R-005 The fake's pages need no network: daisyUI's own prebuilt stylesheet, at a pinned version with its licence, ships inside the project, and no page loads anything from outside the fake. (Q3)
- R-006 The fake never runs in production, and nothing of it enters the API's image. (ADR-0026 §12; PRD 0020 clarification: "never store this in the original api image, this is only used during testing")
- R-007 Backend integration tests reach the fake over HTTP, in a container that the test run builds from the fake's project and starts itself. (Q1)
- R-008 Backend unit tests never start or call the fake. They answer the provider's calls with canned data, including identity tokens they sign themselves. (Q2)
- R-009 Every case the backend tests cover against the fake today is still covered, by an integration test over HTTP or by a unit test on canned data. (Q1, Q2)
- R-010 Everything an integration test did to the fake inside its process it can do over HTTP: add an account, issue a refresh token for an account, read the accounts, change an account, end its grants, move the clock, read the log, reset, and ask whether the fake knows a given refresh token. No control lists token values. (Q1; PRD 0020 R-012)
- R-011 The end-to-end stack serves today's sign-in page unchanged: the heading "Sign in to Borderless (fake)", the Email and Password fields, one button per account named by its email, the same accounts and the same controls. No end-to-end spec changes. (design session: "you can keep the current version to be use during e2e tests"; design board E2EPage)
- R-012 The fake's project has its own gate (format, lint, type checks, and its tests with coverage of at least 90%), the full gate runs it, and a CI check runs it on every change to the project. Backend CI builds the fake's image for its integration tests. (Q4)
- R-013 The local stack serves a separate dev sign-in page. The end-to-end stack and the backend tests never see it. (design session: "create a new version only to be used during development testing"; board Wiring)
- R-014 The dev page lists a dev roster of eight made-up people, kept apart from the end-to-end accounts: one per membership, a second PSP member, one with no membership claim, one whose email is not verified and one whom Borderless refuses. (design answer "New dev roster"; board Main)
- R-015 Every card has the same size, in a grid of equal columns and rows with equal gaps, and the buttons line up from card to card. A filter that shows fewer people keeps the same card size. (round 1; board Anatomy)
- R-016 A card shows a face drawn from the person's id, the name, the username, the membership or "No membership", "Email not verified", "Refuses sign-in" and "Changed" when they apply, the email with a check when it is verified, the id, and a note of at most two lines on what the person is for. (owner: "displaying a fake avatar, name, memberships and more"; board Anatomy)
- R-017 A card never shows a password, a token value, an Applika admin flag or anything that lives in Applika. (board Anatomy)
- R-018 "Sign in" on a card sends that person back to Applika in one click, the same way the end-to-end page's account buttons do. Screen readers hear "Sign in as <first name>". (board Anatomy)
- R-019 The dev page never sends anyone back on its own. When the browser is already signed in to the fake, the page shows "Continue as <first name>" above the cards, and "Forget this browser". (design picks; board Main)
- R-020 The dev page has no email and password form. (design picks)
- R-021 From a card's menu, a developer changes for this run the person's membership (or removes the claim), whether the email is verified and whether Borderless refuses the sign-in; ends the person's sessions; and undoes the changes. A change lasts until the fake is reset or restarted. (design answer "Sign in + quick controls"; board DeskControls)
- R-022 A developer resets the whole fake from the page, after a confirmation that says what ends and how many changed people go back to the roster. (design answer "Sign in + quick controls"; board DeskReset)
- R-023 A developer reads a person's identity-token claims as the fake would sign them now, changes included, in a dialog that shows no token value and offers "Sign in as <first name>". (design answer 3; board DeskClaims)
- R-024 A developer finds people by name, username or email, and filters by membership or by edge case, each filter showing its count; when nobody matches, the page says so and offers to show everyone. (board Main)
- R-025 On the dev page, a person's face is also the picture the fake puts in that person's identity token. (boards Anatomy, Wiring)
- R-026 When the dev roster holds nobody, the page says so and how to add people. (board DeskEmpty)
- R-027 When a sign-in cannot start because the client or the return address is unknown, the dev page shows what Applika sent, what is registered and how to fix it. The end-to-end page keeps its one-line error. (board DeskError)
- R-028 The dev page follows the system's light or dark setting with daisyUI 5's light and dark tokens, square boxes, 44-pixel buttons and fields, and the system font. (design: "use tokens from daisy ui"; design README "Libraries")
- R-029 On a phone the dev page shows one column; search is full width and the filter row scrolls sideways; the menu, the claims and the reset confirmation open as bottom sheets, and "Reset fake" is an icon in the top bar. (boards PhoneMain, PhoneControls, PhoneClaims; rule mobile-design)
- R-030 The dev page states that it is a local fake, not Borderless, and that every account, membership and token on it is made up. (board Main)

## Permissions and tenancy

The fake has no users of its own and holds no Applika data. It holds only made-up people and a made-up client, and it never reaches the real Borderless. Anyone who can reach the fake's port can sign in as any of its people and use every control, with no password and no CSRF check, as today; the local and end-to-end stacks publish that port on the developer's own machine only. The fake runs on developers' machines, in the end-to-end stack and in test runs, and never in production. Applika's own permissions do not change: a person signed in through the fake is still resolved, refused or admitted by Applika's own rules. No beta gate applies, because no Applika user ever sees the fake.

## Edge cases

- The browser is signed in to the fake as a person the developer since changed to "Refuses sign-in": "Continue as" sends Applika the refusal, and Applika shows its sign-in error.
- A person whose email was turned to not verified signs in: the fake sends a code, and Applika refuses the sign-in with its own message.
- A reset or a restart of the fake ends every grant: anyone signed in to Applika through it signs in again at the next refresh.
- Applika asks for a sign-in without any page (`prompt=none`): the fake answers as today, with no page.
- A name, username, email or id longer than the card: cut with an ellipsis and shown whole on hover.
- The return address Applika sent contains markup: the error page shows it as plain text.
- A face is asked for an id the roster does not hold: the face is still drawn, so the route reveals nothing about who exists.
- Two tabs on the dev page: a change made in one shows in the other at its next load.
- A backend integration run on a machine without Docker fails, as the database tests already do.

## Non-goals

- Any change to Applika's sign-in, its API, its web app, or the claims it reads (`picture` stays unread, ADR-0026 Non-goals).
- Any change to the end-to-end page, the end-to-end accounts or the end-to-end specs.
- A light/dark switch on the dev page.
- Publishing the fake's image or deploying it anywhere.
- A Node or Tailwind build.
- Authentication or CSRF protection on the fake's controls.
- Browser tests of the dev page.

## Success signals

- Nothing of the fake is left under the backend's test folder.
- The backend gate passes, with the integration tests driving the fake's container and no unit test starting it.
- The end-to-end suite passes with no spec changed.
- The fake's own gate passes at 90% coverage or more, locally and in CI, and the full gate runs it.
- On the local stack, "Sign in with Borderless" in Applika opens the cards, and switching person takes one click.
- The API image holds no code of the fake.

## Assumptions

- Only the fake's own files move; backend test helpers that drive Applika's app (the sign-in round trip, the fixtures that bind users) stay in the backend as clients of the fake over HTTP.
- The end-to-end accounts move unchanged; backend tests still read them (synthetic client, the e2e seed's refresh tokens) from the fake's project.
- Integration tests see the fake under a fixed issuer address of their own, whatever port its container gets.
- One fake container per backend test session, reset before each test that uses it.
- Unit tests sign their canned identity tokens with a key they make; they import no code of the fake.
- The dev page is chosen when the fake starts; without that choice the fake serves today's page, so the end-to-end stack and the tests need no change.
- The dev roster carries the same synthetic client as the end-to-end accounts, and no passwords and no seed refresh tokens.
- Faces are drawn from a hash of the person's id, over the design's colours and its five hair shapes; a person's face may differ from the design's sample of that person.
- The quick controls use the fake's existing controls; only "Forget this browser" and the faces are new for the dev page.
- The dark primary button keeps daisyUI's own colour (about 3.8:1), as the approved design draws it.
- The phone layout starts below 768 pixels, as in Applika's web app.
- No browser test for the dev page: it is not part of Applika's web app, and the owner's gate for the fake is its own tests; the phone layout is checked in the owner's walk.
- No database change and no migration; the work reaches `develop` in one release and changes nothing in production.
- The fake's project keeps no changelog of its own; the backend changelog records the move of the tests.
- The fake's project uses the backend's Python version and package manager.
- Backend CI and the web's CI also run when the fake's project changes, since both build its image.
