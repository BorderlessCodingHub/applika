# E2E specs

Read this before changing a spec under `e2e/`, or a screen a spec walks: what each spec covers, the data it makes and how it cleans up. Running the suite, the stack and the shared helpers are in [testing.md](testing.md).

## `e2e/language.spec.ts`

**Languages in E2E.** Every spec runs in an `en-US` browser
(`playwright.config.ts`); `e2e/language.spec.ts` (serial) is the only one
with `test.use({ locale: "pt-BR" })`. It proves: a pt browser gets Portuguese
with `html[lang="pt-BR"]` and no cookie written; the switcher on `/`,
`/cookie-policy` (and its `NEXT_LOCALE` row) and `/login`; EN writes
`NEXT_LOCALE=en` (`Path=/`, `SameSite=Lax`, about one year) and survives a
reload and `loginAs`; BR in the header switches `/applications` in place (same
URL, no `framenavigated`, a `window` marker and a half-typed search survive);
JOB-1004 and JOB-1003 (`params.max`) in Portuguese in the saved-search
dialog (it tops e2e-user up to 10 saved searches through the API while the
dialog is open, and deletes every `lang-e2e*` search before, after and in
`afterAll`); `/admin` and `/admin/features` in Portuguese; a garbage cookie
loses to the browser language (pt and en); no sideways scroll at 320px on
landing, login and signed-in pages, both languages. **The pt-BR sweep** reads
`smoke.spec.ts`'s `PAGES` rows from the file (a route added there is swept
with no edit) and opens each in a pt context as its first visitor; it polls
until no visible text node, and no visible `aria-label`/`placeholder`/
`title`/`alt`, equals an `en` message whose `pt-BR` twin differs. Excluded:
messages with ICU arguments or tags, words that are also a `pt-BR` value,
brand names and endonyms, and elements under a non-Portuguese `lang` (the
"English" radio), and every string of the page's 2xx JSON API answers (data
is shown as sent and can equal a message: a job's `location_text` "Europe"
is the `en` timezone region; 4xx bodies are never excluded, so a raw `detail`
on screen still fails).

## `e2e/devices.spec.ts`

**Devices in E2E.** The seed also opens an `mcp` session for `e2e-user`
named "e2e-mcp" (read scope, `mcp_token`); its token is minted at seed time
and lives only in the env: `frontend/scripts/e2e.sh` exports it as
`E2E_MCP_TOKEN`, `e2e/support/auth.ts`'s `seededMcpToken()` returns it and
`mcpBearerHeader()` is its `Authorization: Bearer` value.
`e2e/support/mcp.ts` holds `mcpCall()` (one JSON-RPC call to `POST
<api>/mcp`, a failed call never prints the bearer) and `MCP_TOKEN_REFUSED`
(401 AUTH-1051). `e2e/devices.spec.ts` (serial; trace, screenshot and
video off, `PLAYWRIGHT_NO_COPY_PROMPT=1`, no assertion compares a token):
`whoami` answers as e2e-user and the token opens no REST route (401); the
Devices tab lists "This device" and "e2e-mcp" (MCP token, AI app (MCP),
Read only, "Ends if unused"), Revoke (Cancel first) moves it to Ended and
its next call gets 401 AUTH-1051 — so **"e2e-mcp" is dead for the rest of
the run**; nothing after it may use `seededMcpToken()`. It never revokes
e2e-user's web session (every later spec signs in with it). Then a token
created with the page's cookie (`POST /users/me/mcp-tokens`, its name
carries the run's mark) is the other device: "Sign out all other devices"
moves it to Ended, its next call gets 401 AUTH-1051, and "This device" is
the only active row. `/device` and `/cli/code` left with the CLI
(ADR-0028): `smoke.spec.ts` and `phone.spec.ts` check that they answer like
any unknown address (`e2e/support/unknown-page.ts`).

## `e2e/mcp.spec.ts`

**MCP in E2E (PRD 0023, ADR-0028).** `e2e/mcp.spec.ts` (serial) mints real
MCP tokens for `e2e-user` in Profile › MCP and calls `POST <api>/mcp`
(JSON-RPC, `Accept: application/json, text/event-stream`) as an AI app does:
a Read only token lists no write or delete tool, `whoami` answers
`e2e-user`, `create_application` is `isError` with `AUTH-1052`, the REST API
refuses it (401), and revoked in Devices its next call is 401 `AUTH-1051`; a
Read and write token lists the write tools and no delete tool, and is revoked
in the MCP tab; at 390×844 `/mcp` (44px, no sideways scroll, light and dark)
and the phone tab as `e2e-admin`, who holds no MCP connection in any spec
order (McpEmpty, a Full access token through the create and result sheets,
revoked behind its confirm sheet). The JSON-RPC call is
`e2e/support/mcp.ts`'s `mcpCall()`. A token lives in one local
variable only: the spec turns trace, screenshot and video off, sets
`PLAYWRIGHT_NO_COPY_PROMPT` for its own tests (no failure page snapshot),
compares tokens through booleans only (a failure message would print one)
and closes the result dialog before asserting. Each token's name carries the
run's mark and the spec revokes exactly those, so no active-device count in
another spec moves; it never revokes the web session and never confirms
"Sign out all other devices".

## `e2e/jobs.spec.ts`

`e2e/jobs.spec.ts` (serial) runs the admin's "Run now" and polls by reload
until both sources read OK, turns RemoteOK off (and proves the next run skips
it by its unchanged `last_run_at`) and back on, then drives the user half:
fits (the worker recomputes them after the master CV is seeded, so poll),
search + source filter in the URL, a saved search, the job's fit, Start
application with "Tailor by keywords", the reorder under "Show changes", the
CV fit panel, Finish → "Applied", start again → "Open application", dismiss
and restore — plus no sideways scroll at 375px with a long CV name on the job
pages. It wipes the seeded user's drafts, applications, saved searches and
master CVs before it starts, and `afterAll` restores dismissals and turns
every source back on.

## `e2e/beta-features.spec.ts`

**Beta features in E2E.** `e2e/beta-features.spec.ts` (serial)
drives `/admin/features` against the real beta features API and the `jobs` gate,
with two browser sessions (`e2e-admin` and `e2e-discord`, a second
`browser.newContext()`): the features row (count, "Yes, as an admin"); the
admin turns `jobs` off for themselves (the rail loses Jobs, `/jobs`
"Oops! Page not found", `GET /jobs` 404, `/admin/jobs` still opens, `e2e-user`
unaffected) and back on; `e2e-discord`'s rail has no Jobs (it
has no `cvs` either), the
admin adds them by username and a RELOAD shows Jobs + "Beta" — that step is
timed and asserted under 60 s (AC7) — then removes them; release (Cancel
first, then confirm) gives everyone Jobs without "Beta" while the admin's
stored opt-out shows locked, the list stays editable, and move back to beta
(the "lose access" sentence asserted) hides it again with the list unchanged
and the opt-out counting again; an admin on the list keeps it after opting
out (AC11). The seed resets the state every run (`seed_e2e.py`
`reset_beta_features`: `jobs` in beta with `released_at` NULL, `e2e-user`
listed, `e2e-discord` off the list, no `e2e-admin` opt-out), and the spec's
`afterAll` (runs even after a failure) PATCHes `beta`, DELETEs `e2e-discord`
and `e2e-admin` from the list and DELETEs the admin's opt-out. The feature's
NAME is "Job board" (migration `641001baff09`); its rail entry is "Jobs".

## `e2e/cvs-beta.spec.ts`

**CVs behind `cvs` in E2E (PRD 0015).** `e2e/cvs-beta.spec.ts` (serial,
`e2e-admin` and `e2e-discord` in two contexts): without `cvs`, e2e-discord's
rail is 7 links with no CVs, `/cvs`, `/cvs/new`, `/cvs/editor`,
`/applications/cv` and `/applications/new-with-cv` are "Oops! Page not found",
`/applications` has no tabs and no "New with CV", `GET /base-cvs` and
`GET /applications/drafts` are 404 and the browser sends no CV or draft
request. The admin adds e2e-discord at `/admin/features/view?key=cvs` (the
feature's NAME is "CV builder", migration `f28e3d9705dd`): a reload shows CVs
and "Beta" and `/cvs` opens with the badge beside its h1; e2e-discord then
makes a master CV, an application with its CV copy and a draft through the
API. With
`jobs` added (a collection run first if the board is empty) and `cvs` removed:
the browser's own `GET /jobs` carries `best_fit: null` everywhere, the board
shows no fit, no "Start application", no invitation and no Sort, the job page
no "Your fit", and `POST /applications/drafts/from-job` is 404. The data is
404 but kept; re-added, `GET` returns it unchanged, then removed again it
hides on reload. `e2e-user` (on the list from the seed) sees CVs and "Beta".
The seed resets `cvs` like `jobs` (beta, `e2e-user` listed, `e2e-discord`
off, no admin opt-out); `beforeAll`/`afterAll` delete e2e-discord's CVs,
drafts and applications (enrolling it for the wipe) and put that state back.

## `e2e/borderless-signin.spec.ts`

`e2e/borderless-signin.spec.ts` (serial; `beforeAll` AND `afterAll` delete
`e2e-free`, `e2e-starter`, `e2e-revoke`, `e2e-logout` through
`DELETE /users/me`, so a retry starts from new accounts; `afterAll` puts
`e2e-logout` back to PSP): `/login` has one button and no input; e2e-logout
through the fake's Email + Password form → `/welcome` → Start fresh → PSP
chip; the last `authorize` in `/__fake/log` has S256, a 43-char challenge, a
state, a nonce and no `prompt`; no web URL carried a code, state or token,
and script-readable storage and `document.cookie` hold none; logout of the
last session → exactly one `revokes` entry (`refresh_token`); signing in
again is one click (no fake page committed) with a new state;
e2e-logout PSP → BASE through the control → 2.5 s → reload → BASE chip, a
`refresh_token` grant logged → logout → one more revoke; e2e-free → `/welcome`
once → no chip, no Reports, `GET /reports` 403 `RPT-1001`; e2e-starter → no
chip; the profile restore aborted at `github.com` (`scope=read:user`, a
`state`) and its outcome notice; e2e-unverified → `/login?error=AUTH-1005`
(nothing else in the URL) with its words; seeded e2e-user's PSP chip;
a new account's welcome choice at 390×844 (STARTER deleted and signed in
again: the "How to start" radiogroup, Start fresh → the phone dashboard);
e2e-revoke signed in (new: `/welcome`, Start fresh) →
`/__fake/grants/{sub}/revoke` → 2.5 s → reload → `/auth/refresh` 401
AUTH-1049 → `/login?error=AUTH-1049` words, `GET /users/me` 401; the button
again (one click) → PSP chip → `GET /reports` 200 on the page's cookie, and
`GET /users/me/sessions` lists the ended web session `revoked` and this one
the only active web session. It never signs a seeded user in through the web
(that would add a web session `devices.spec.ts` lists).
Its last describe is read-only and signed out: option C's states at
390×844 (`/login` ready — the phone h1, the decoded badge image, the CTA
focused —, `?error=AUTH-1046`), C at 390
and 320 with the Borderless logo in its CTA (and in Portuguese, light), and
option A at 1280: the card, the tiles, focus on the CTA, the sign-up link, the
pair at top 20 / right 24, the fit at 768 and at 812×375 (the card below the
pair, the page scrolls to the button), the card centred with nothing to
scroll at 1280×450, Portuguese light, AUTH-1047, a stale `?cli=1` that
changes nothing (no terminal words; `?error=AUTH-1019&cli=1` reads the
generic line, ADR-0028); pending at 1280
and at 390, recorded in the page the moment it renders (a
`MutationObserver` writing to `sessionStorage`, no stub; the real API
answers, then the fake's page), then Back brings the page back ready.

## `e2e/headers.spec.ts`

**`e2e/headers.spec.ts`** (serial): the phone header of `/` and `/mcp` from
320 to 430 wide, signed out (the page) and signed in (a second context with
`loginAs`), English dark then Portuguese light switched from the flags: one
row, the order home (the icon, named "Applika.dev home", no words), theme,
English, Português, then the button ("Sign in" / "Entrar" → `/login`,
"Dashboard" / "Painel" → `/dashboard`), the button's words the only ones
drawn (no "applika.dev", "EN" or "BR"), every box 44×44 inside the
viewport, the floors (7 on `/`, 9 on `/mcp`), no sideways scroll at 320,
the header's button the page's one Sign in or Dashboard link, and both
targets clicked; the pair of `/login` at 390 and 1280 and
of `/cookie-policy`'s phone bar at 390 (theme, then language, in the DOM and
on screen; the back link at its left below md; `/login`'s at top 20 / right
24 at md and up); at 1280 the public header's order on `/`, `/mcp` and
`/cookie-policy` (logo, theme, language, Sign in or Dashboard) and the
signed-in app header's (the cycle selector at the left; the agenda, the
theme and the language at the right).

## `e2e/admin-report-webhooks.spec.ts`

`e2e/admin-report-webhooks.spec.ts`
(serial): add with BASE + PSP (both chips), masked row, the token never in
`page.content()`, narrow to PSP without resending the URL, delete as its own
cleanup.

## `e2e/phone.spec.ts`

`e2e/phone.spec.ts` at 390×844: the public screens
(signed out, read-only; `/mcp` is the 0023/McpPage board, its Copy says
"Server address copied", a refused clipboard says nothing and selects the
address, Create a token signed out stores `/profile?tab=mcp` and goes to
`/login`; the header of `/` and `/mcp` holds the
home link, the theme toggle, the flags and Sign in, the page's one sign-in
link; on every public screen the theme toggle sits left of the language
toggle); as `e2e-user`, Today → Add → the quick add → the
Application screen → the row under Applied on the Pipeline, the Agenda,
`/insights` landing on Today (no Insights h1 or tab; the Funnel's four
stages on the board), then the initials → the Account hub (Jobs and CVs, no Admin, Theme
above Language), Light
(held on `/cycles`) and back to Dark, Português (BR) (the hub, the tab bar's
"Hoje"/"Funil", `/cycles`' "Ciclos") and back to English, then 44px and no
sideways scroll at 360 and 320; one read-only check per account-area, job and
CV board — Profile (Edit, then Cancel), Devices (This device; Sign out's sheet
opened and cancelled, NEVER confirmed: every later spec signs in with that
session), Cycles, Reports and the current report day (never submitted; on day
1 in edit mode its date picker is opened and closed), Jobs, a job (Your fit, the Start application
sheet cancelled, no draft), the draft's step 1 (More details holds the
application date; nothing typed, no draft), CVs (Delete's sheet cancelled) and
the CV editor (one row open at a time, the PDF downloaded, no `cv-document`,
nothing saved), the new master CV (back "CVs" and Beta, Identity open, the
Live preview card, Cancel back to `/cvs`; nothing created), an application's
CV copy (the picker creates it with Tailor by keywords, the editor is read
and its PDF downloaded, Show changes draws today's markers, back
"Application" to `?focus=<id>`, then read-only once the application is
closed; its 44px checks exclude, by name and only where they show,
`[data-slot="cv-keywords-input"]` (`KEYWORD_CHIPS`, today's keyword chips)
with Skills open and `[data-slot="cv-diff-changed"]` beside a change), `/mcp`
signed in offering Dashboard (Create a token opens Profile › MCP), and
`/admin` sending e2e-user back to Today.
An added CV list item's move and remove buttons are measured, never
excluded: `expectItemActions44(scope, atLeast)` (in `phone.spec.ts`) checks
every `[data-slot="cv-item-actions"] > button` at 44×44 on `/cvs/editor`
(the seeded skill category, then a link added and never saved), `/cvs/new`
(a link added) and `/applications/cv` (Skills open); `/cvs/editor`'s 44px
checks also leave out v2/CVEditor's 32px "Add …" control (`EDITOR_ADD`).
`cv-builder.spec.ts` proves the same buttons stay 32×32 at 1280. Today also
shows a quiet open application whose latest event is a denial staying off
Needs your attention (still under Closed, stale, on the Pipeline). Below md
the Applika MCP banner is on Today only, so no other phone screen's floor
counts its two controls; as `e2e-admin`, the
Account hub's Admin row → nine chips, the Dashboard and Jobs (source cards)
boards under "Admin Console", then the v3 boards, each under its own h1:
Report webhooks (the masked address only; Edit's sheet cancelled, one
webhook added through the sheet and deleted through the delete sheet), Users
(the sort chips and a user's details sheet; the administrator toggle is
never pressed), Companies and Platforms (the Private filter, Add cancelled,
Delete unavailable on a used row), an administrator approving a private
company through the phone sheet with no sideways scroll while the sheet is
open and after, a refused Delete said once inside its sheet with no Sonner
toast (a company an application starts using after the list loaded: 409
"Cannot delete: 1 application(s) reference this company"; a webhook deleted
through the API under the open list: 404 "Report webhook not found"),
Features (one card per feature; the jobs card opens its
page) and a feature (back "Features" and the System pill, no chips; Your
access, the beta list, Add user searched then Done, the stage sheet
cancelled; Your access, Add and a stage confirm are never pressed), and its
own `jobs` opt-out (the Jobs row gone on reload, `/jobs` "Oops! Page not found", the opt-out deleted in a
`finally` and in `afterAll`). Its data: the applications the quick add and
Log update create are deleted in `afterAll`; one master CV is made through
the API in `beforeAll` and deleted in `afterAll`; an empty job board gets the
admin's collection run first (the `cvs-beta.spec.ts` shape; the jobs stay,
as `jobs.spec.ts`'s do); the one report webhook it lists is made and deleted
through the API, and the one the sheet adds is deleted through the delete
sheet and again in `afterAll`, both with a synthetic `discord.com` address
(`e2e-dummy-…-not-real`); the CV copy's application (a job description
naming PostgreSQL but not Python or FastAPI) is made through the API and
deleted, its copy with it, in `afterAll`; the two private companies (one
approved on the phone, one used by an application) are made by `e2e-user`
through the API in `beforeAll` and deleted with that application in
`afterAll`. **Logout ends
the session it runs in, so it never runs as a seeded user**: the disposable
fake account `e2e-free` (no membership, so no grant or badge state to put
back) is deleted in `beforeAll` AND `afterAll` (`deleteAccount` in
`e2e/support/auth.ts`, which `borderless-signin.spec.ts` shares), signs in
through the fake in its own 390×844 context, answers `/welcome` with Start
fresh, sees Companies and Cycles in Workspace and the closed Reports (`none`, no
report request sent), then Account → Logout lands on `/` and its
`GET /users/me` is 401. **Below-md cases elsewhere follow the phone boards**:
`jobs.spec.ts` at 375 (`sourceRow` is `[data-slot="job-source-row"]` with no
tag — a `tr` at md and up, an `li` card below; `/jobs` cards are still
articles named by their titles; `/jobs/view`'s "Your fit" is still a
`section` with a heading per master CV, visually hidden in its tab's panel;
the draft's step 2 still shows `[data-slot="cv-fit-panel"]` and is measured
at 44px with that panel excluded — today's `CvFitPanel`, desktop sized),
`application-with-cv.spec.ts` (the draft's step 1 at 390 opens "More details"
before `getByLabel(/application date/i)`), `cv-builder.spec.ts` (`/cvs/editor`
at 390 is the phone board: nine `cv-acc` rows, one open, "Download PDF", no
`cv-document`, no layout notice, no Markdown; `/cvs/new` at 390 is v3/CVNew:
the rows, then the Live preview card after the last row, its sheet 210px
wide and A4 tall, the page indicator outside the sheet's `scale()` at 12px,
the notice said once, never wider than the phone; the stacked-halves proof
runs there too, rows first).
