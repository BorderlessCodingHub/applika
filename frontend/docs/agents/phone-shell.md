# Phone shell (below md, ADR-0027, PRD 0021)

Read this before changing anything below md: the switch, the shell and its map, the pattern sheet, the primitives, the core screens, the account area, the public screens and the locator traps.

The owner: "all futures components and pages needs also to be designed for
mobile as well". **A new page or component ships its phone layout below md,
from its own design** (PRD 0021 Q4: "new screens gets its own artifact"), the
same way the V2 boards drive today's phone screens; desktop stays as it is.

## The shell

- **The switch.** `hooks/use-is-phone.ts` `useIsPhone()` is
  `useSyncExternalStore` over `matchMedia(PHONE_QUERY)`
  (`"(max-width: 47.99rem)"`, so 768px is desktop), server snapshot `false`.
  The width alone decides: never the user agent, never the account. Protected
  pages render after auth, so nothing flashes. `AppShell` calls it after its
  own hooks and returns `<PhoneShell/>` below md: the desktop branch is
  untouched. Crossing md remounts the page (a half-filled quick add is lost;
  a draft keeps every edit, since `useDebouncedAutosave` sends the change
  still waiting out its delay as the page unmounts; the master CV editor has
  no autosave, so its unsaved edits are lost). `hooks/use-mobile.ts` (shadcn)
  is unused and is not the switch.
- **`components/layout/phone-shell.tsx`** `PhoneShell`: a `relative
min-h-viewport overflow-clip` column (no rail, no navigation sheet, no
  `Header`). **The DOCUMENT scrolls, never `<main>`**: Edge and Safari on
  iOS collapse their toolbars only on a document scroll, so a scrolling box
  kept them on screen on every signed-in page. Never put a height or
  `overflow-hidden`/`auto` back on the root or `<main>` (`clip` opens no
  scroll container). The back bar is `sticky top-0 z-30`, ABOVE exactly ONE
  `<main>`, holding
  `data-slot="app-content"` with, on Today only, `McpPromoBanner` first
  (in the board's `px-5 pt-5` margins), then the page; the
  tab bar after `<main>`; the FAB; ONE hoisted `FeedbackDialog`.
  `usePhoneShell()` gives a screen inside it `{navItems, openFeedback,
openQuickAdd}` (the Account hub's rows, its Send feedback, the Pipeline's
  "Create your first application"); `useOptionalPhoneShell()` is the same or
  `null` outside the shell (a screen rendered alone in a test).
  `<PhoneChromeless />` (renders `null`) hides the tab bar, the FAB and their
  bottom reservation while it is mounted: the Application screen renders it
  (v2/Application draws neither and owns its sticky header and fixed bar).
  It is COUNTED in a layout effect, the `FullWidthContent` shape, and a
  no-op outside the shell.
- **`components/layout/phone-nav.ts`** is the map, one place: `TAB_ROOTS`
  (`/dashboard` Today, `/applications` Pipeline, `/agenda` Agenda),
  `FAB_PATHS` (`/dashboard`, `/applications`),
  `phoneBackFor(pathname)` (the back bar: tab roots and `/welcome` none;
  `/account` "Back" → `/dashboard`; `/companies` `/jobs` `/cvs` `/cycles`
  `/reports` `/profile` `/admin` and `/admin/*` "Account" → `/account`
  (`/companies?from=today`, opened from Today's Companies card, "Today" →
  `/dashboard` through the screen's `PhoneBackHref`);
  `BOARD_PARENTS`, the back bars the boards draw: `/jobs/view` "Jobs",
  `/cvs/editor` and `/cvs/new` "CVs", `/applications/new-with-cv`
  "Applications", `/applications/cv` "Application" (the screen's
  `PhoneBackHref` makes it `/applications?focus=<id>`),
  `/admin/features/view` "Features", `/companies/view` "Companies" (the
  screen's `PhoneBackHref` makes it "Application",
  `/applications?focus=<id>`, when it was opened from one, and
  `/companies?from=today` when it was opened from that search),
  `/insights/platforms` "Today" → `/dashboard`; `/reports/<day>`
  "Reports";
  `PHONE_PARENTS` for the two addresses with no board, the redirects
  `/admin/supports` and `/admin/discord-webhooks` "Admin"; any other address
  (the tests use `/somewhere/new`) "Back" → `/dashboard`),
  `PHONE_SCREEN_PATHS` (screens rendered from their board, which own the
  board's padding: `/dashboard`, `/applications`, `/agenda`, `/account`,
  `/welcome`, `/profile`, `/cycles`, `/reports`,
  `/admin`, `/jobs`, `/jobs/view`, `/cvs`, `/cvs/editor`, `/cvs/new`,
  `/applications/new-with-cv`, `/applications/cv`, `/companies`,
  `/companies/view`, `/insights/platforms` — add a route when its board
  lands) plus
  `PHONE_SCREEN_PREFIXES` (`/reports/` every report day, `/admin/` every
  admin section; `isPhoneScreen` checks both) and `accountRows(navItems)`.
  Words are getters over `word()`, so the shell also calls `useTranslations`.
- **The back bar's right-hand item** (a board's Edit, "System" pill, status
  pill): `<PhoneTopBarEnd>` (`phone-shell.tsx`) portals its children into
  the shell's bar (`[data-slot="phone-top-bar-end"]`, after the back link,
  before `<main>`), so the back link stays the shell's and the bar keeps
  exactly one link. It renders nothing on a screen with no back bar (a tab
  root) and in place outside the shell (a screen tested alone). A status
  item gets `role="status"` itself.
- **The back bar's address** (PRD 0022): `<PhoneBackHref href />`
  (`phone-shell.tsx`, renders `null`) sends the back bar to `href` instead of
  the map's address while it is mounted, keeping the map's label: a hold set
  in a layout effect, as `PhoneChromeless`; the last one mounted wins and
  unmounting it gives the map's address back. A no-op outside the shell and
  on a screen with no back bar. `/applications/cv` mounts it whenever `?id=`
  is there: back "Application" → `/applications?focus=<id>`.
- **Confirmations** on a phone screen are `PhoneConfirmSheet`
  (`components/phone/phone-confirm-sheet.tsx`): an `alertdialog` sheet,
  Cancel first and focused, then the action (`tone` `danger` or
  `primary`); both `aria-disabled` while `pending`; `fallbackFocus` takes
  focus when the opener left (a revoked card, a deleted row). The caller
  owns `open`: close it in `onConfirm`, or keep it open while `pending`
  (a cycle's delete, as today's dialog does). Desktop keeps its dialogs.
- **Padding.** A route not yet ported keeps today's content inside the phone
  layout with `px-4 pt-6` and a bottom reservation for the fixed chrome:
  `calc(170px + env(safe-area-inset-bottom, 0px))` with tab bar and FAB,
  `110px + …` with the tab bar alone, `40px` otherwise. A ported screen
  (`PHONE_SCREEN_PATHS`) gets no padding from the shell and reserves its own
  (`170px + …` on Today and the Pipeline, `110px + …` on the Agenda,
  `120px + …` above a `.ph-bar` or the Application bar). Each tab
  root's board header carries the avatar (the interim avatar row is gone).
  The root's `data-reserve` (`tab-and-fab` / `tab`, absent otherwise) and
  `data-back-bar` become the DOCUMENT's `scroll-padding-bottom` (170px /
  110px + the inset) and `scroll-padding-top` (56px) in `phone.css`
  (`html:has(.ph-shell[…])`), so a focused control is scrolled clear of the
  fixed chrome and the sticky bar (WCAG 2.4.11). A screen that saves and
  restores its scroll reads `document.scrollingElement` (the Pipeline);
  `scrollIntoContainer` falls back to the document and honours its
  `scroll-padding-top`. `e2e/support/phone.ts` `expectDocumentScrolls`
  proves it on the real stack. The FAB comes
  before the tab bar in the DOM, as on the boards.
- **Tab bar** (`PhoneTabBar`): `nav` named "Primary", three links, the current
  one `aria-current="page"` (assert on that only), labels truncate. Below md
  it is the only "Primary" landmark; at md and up the rail's nav has the same
  name, so a test crossing md looks for `[data-slot="phone-tab-bar"]`.
- **FAB** ("Add", `aria-haspopup="dialog"`) on `/dashboard` and
  `/applications` only, and not on an archived cycle's Pipeline (read-only,
  as the desktop hides "New application"; Today keeps it). It opens the
  quick-add sheet (`screens/quick-add-sheet.tsx` `QuickAddSheet`, v2/QuickAdd
  on `PhoneSheetFrame`), mounted in the shell on the first press, so the
  closed sheet fetches nothing before and crossing md unmounts a half-filled
  one (it is not autosaved). Company is `CompanySelect`, Role, "Where did you
  apply?" is up to three platform chips (the ones the user's current-cycle
  applications use most, then by name; the first is picked) plus "Other"
  (`PlatformSelect`), "Applied on" is Today / Yesterday / Pick a date
  (`DatePickerInput`, `maxDate` today; days are LOCAL calendar days, never
  `toISOString`), and "More details" folds the link, the work mode and the
  salary (from/to sent as `salary_range_min/max` in the PROFILE's
  `salary_currency`/`salary_period`; without both a salary is refused with
  "Set your salary currency and period in your profile first, or leave the
  salary empty"). "Add to pipeline" creates with `mode: "active"` through
  `useApplicationMutate` (its `onSuccess` now receives the saved row), puts
  the app back on the current cycle (`setSelectedCycleId(null)`) and opens
  `/applications?focus=<id>`. "Start with a CV instead" (`/applications/new-with-cv`)
  only with `cvs`.
- **Avatar** (`PhoneAvatar`): the initials (`lib/phone-format.ts`
  `initials()`: first + last name's first letters, else the username's first
  two, uppercased — the desktop avatar's rule) in a link named "Account" to
  `/account`. `displayName()` is "first last", else the username.
- **The Account hub** (`/account`, `components/phone/screens/account-screen.tsx`
  `AccountScreen` over the presentational `AccountScreenView`): name, initials,
  one pill per held badge, View profile; Workspace (Jobs, CVs, Companies,
  Reports, Cycles) and Account (Profile, MCP, Devices, Admin) rows
  from `accountRows(navItems)` — the rail's own entries, so feature keys, the
  Reports badge and `is_admin` decide exactly as on desktop and a feature
  taken away drops its row on the next load; metas from today's hooks
  (`useReports` only while the badge is held, `useSessions`, `useCycles` +
  the viewed cycle), nothing while loading or failed; Theme (`radiogroup`
  "Theme", Light / Dark, next-themes), then Language (`radiogroup`
  "Language", `useLocaleSwitch`); Send feedback (the shell's dialog); "Sign in again"
  while a badge waits for a sign-in (`logout("/login")`); Logout; the cookie
  policy. This is where the theme and language controls live on a signed-in
  phone page: below md there is no header.
- **The pattern sheet** is `src/styles/phone.css` (imported by `globals.css`):
  the V2 boards' shared classes ported whole with the `ph-` prefix, then the
  app's adaptations. Every selector needs a `ph-` class, so nothing matches
  at md and up (`styles/phone-css.test.ts`). Put `.ph-app` on the phone chrome
  and on a ported screen's root, never around today's content. The only token
  it added to `globals.css` is `--destructive-text`; `--ph-glow` is local.
  The v3 boards (PRD 0022) add no token: their shared modifiers
  (`.ph-h1-26`, `.ph-dl-*`, `.ph-box`, `.ph-opt[aria-checked]`, `.ph-pick`,
  `.ph-req`, `.ph-tag.ph-miss`, `aria-disabled` on `.ph-btn` and
  `.ph-iconbtn`, the pager and the state cards) follow the V2 classes, then
  one board-only prefix per board: `ph-au-` (Users), `ph-cat-` (Companies,
  Platforms), `ph-af-` (Features), `ph-fv-` (a feature), `ph-wh-` (Report
  webhooks), `ph-mcp-` (`/mcp`), `ph-mt-` (Profile › MCP and its sheets),
  `ph-cn-` (`/cvs/new`) and `ph-acv-` (`/applications/cv`); no `ph-cli-` class is declared, and the
  test pins that.
  `phone-css.test.ts` pins every one.
- **44px.** Every control on a phone screen has a box of at least 44×44
  (`getBoundingClientRect`), its visible shape the board's size: `.ph-hit`, or
  the `::before` shape of `.ph-btn.ph-sm`, `.ph-chip`, `.ph-seg > *`,
  `.ph-switch`. `McpPromoBanner` and `CookieConsent` get `max-md:` 44px boxes.
  An added CV list item's move and remove buttons (`CvRepeatableSection`,
  `[data-slot="cv-item-actions"]`) are 44px wide and, through
  `margin-block: -6px`, 44px tall with the item's header row kept at 32px,
  inside `.ph-ce-panel` only (`/cvs/editor`, `/cvs/new`, `/applications/cv`
  and the draft's CV step); at md and up they stay 32px.
- **Primitives** in `components/phone/` (thin wrappers over `ph-*`, words by
  props): top bar, tab bar, FAB, avatar, heading, sheet (Radix Dialog, closes
  itself when `PHONE_QUERY` stops matching), segmented, option, switch, pill, chip,
  group/row, field, action bar, stat grid; icons in `phone-icons.ts`. The v3
  boards added `PhonePager` (`phone-pager.tsx`: Previous, "Page N of M",
  Next; nothing with one page; the ends `aria-disabled`, so focus stays),
  `PhoneCheckOption` (`phone-check-option.tsx`: a `role="checkbox"` option
  named by its label, described by its line), `PhoneEmptyCard` and
  `PhoneAlertCard` (`phone-state-card.tsx`: a board's empty and failed-load
  cards) and `PhoneLoadable`'s optional `error` render (the board's own
  failed-load card, its retry the section's).

## The core screens

- **The core screens (v2/Today, v2/Pipeline, v2/QuickAdd,
  v2/Application, v2/Schedule).** Each `*-page.tsx` is a
  wrapper: `useIsPhone() ? <XScreen/> : <XDesktopPage/>`, the desktop body
  renamed and unchanged, so hook order never changes. Each screen file holds
  the presentational `XScreenView` (props in, board out) and the wired `XScreen`
  on today's hooks; pure logic is in `src/lib`: `pipeline.ts`
  (`pipelineStage` from `last_event` — closed once `finalized_at`, none →
  Applied, the initial screening → Screening, any other interview →
  Technical, an offer → Offer, a denial → Closed; `lastUpdate`, `STALE_DAYS = 14`, `isStale` more
  than 14 days, `ago`, `groupByStage`, `attentionList` — the stale ones,
  minus an open application whose latest event is a denial (nothing is
  awaited from it; the Pipeline still lists it under Closed, stale) —,
  `reachedStage`),
  `funnel.ts` (`funnel`: Applied, Screening, Technical and Offer, each a
  whole percent of Applied), `phone-format.ts` (greeting by hour and first name,
  `timeToStart`, `nextInterview`/`upcomingAgenda`/`agendaDay` through
  `agenda-view.ts`'s zone primitives, local `dayKey`/`parseDayKey`,
  `stageTitleKey`/`stagePillKey`), `application-history.ts` (the history's
  scheduled / passed / done). Every data section is a `PhoneLoad`
  (`components/phone/phone-load.tsx` `PhoneLoadable`; `phone-query-load.ts`
  `fromQuery` maps a query: `getApiError`, Retry refetches). Today reads
  `useApplications(null)`, `useGeneralStats(null)` and `useStepConversion(null)`
  (the Funnel) — the CURRENT cycle,
  whatever is viewed — and `useAgenda()`, which is not cycle-scoped (every
  application's interviews, as on the desktop). Pipeline and the Application screen
  read the viewed cycle (`CycleProvider`); a phone picks it on Cycles (View;
  the header's cycle selector is desktop only), and
  an archived cycle is read-only everywhere (no Add, no bar, no Edit,
  Delete or Reopen); a tap on an application link on Today or the Agenda,
  while an archive is viewed, views the current cycle again first when the
  application is in it (`phone/current-cycle-links.tsx`
  `OpensOnCurrentCycle`), else the archive stays. Log update / Close it / Close
  open today's `TimelineEventForm` (`phone/phone-timeline-dialog.tsx`, add
  or close), mounted open with no Radix trigger, so it hands focus back
  itself through the form's optional `onCloseAutoFocus` (threaded to
  `TimelineEventDialog`; the desktop passes none): to the button that opened
  it (found by its `data-action`, as Safari does not focus a tapped button),
  else — or when that button leaves soon after, a closed card leaving
  Today's list, Close turning into Reopen — to the screen's fallback. On
  close it also refreshes `["applications"]`: the timeline hooks refresh no
  list, and the phone's stage, Stale, "Denied" and Today's attention all
  read `last_event` from it;
  Edit opens today's `ApplicationFormSheet` (its optional
  `onCloseAutoFocus` returns focus to More). The Agenda's week is the
  viewer's: `agendaDay` puts a timed item on the local day of its start;
  `useAgenda({from_date, to_date})` asks for the shown week and 60 days
  after it ("Later" is the next five after the chosen day); the bell
  (`useAgendaNotifications`) only on a timed upcoming card. Drafts on the
  Pipeline: one "Drafts" pill after the stages, with `cvs`, on the current
  cycle, with at least one draft. `useMinuteClock()` (`hooks/`) refreshes
  "in 2h 15m" and "Done".

## The account area

- **The account area (v2/Profile, v2/Devices, v2/Cycles, v2/Reports,
  v2/ReportDay, v2/Admin).** Same wrapper shape: `profile-page.tsx`,
  `cycles-page.tsx`, `reports/page.tsx`, `reports/[day]/report-day-route.tsx`
  (the server `page.tsx` renders it) and `admin/admin-page.tsx` pick the
  screen in `components/phone/screens/` below md; `admin/jobs/jobs-page.tsx`
  and `admin/report-webhooks/report-webhooks-page.tsx` keep their state and
  handlers and only swap the render (`AdminJobSourcesScreenView`,
  `AdminReportWebhooksScreenView`; below md the add/edit form is
  `PhoneReportWebhookSheet` on `ReportWebhookFormDialog`'s props, PRD 0022).
  Pure logic moved to `src/lib`
  with the desktop unchanged: `profile-badges.ts` (`profileBadgeStates`),
  `profile-salary.ts` (`formatProfileSalary`), `reports.ts`
  (`REPORT_PHASE`, `effectiveReportStatus`), `cycles.ts`
  (`MIN_APPLICATIONS_FOR_CYCLE`); `hooks/use-report-form.ts`
  (`useReportForm`, both report forms) and `useGithubRestoreReturn`
  (`hooks/use-github-restore.ts`, the `?account=github&status=` notice at
  both widths). `useReports` also returns `data`, `isError` and `refetch`.
  - **Profile / MCP / Devices**: see [profile-devices-mcp.md](profile-devices-mcp.md#phone).
  - **Cycles**: the current cycle reads `useGeneralStats(null)` ("since" =
    the newest archived `created_at`; the API names no current cycle and
    counts no archived one), New Cycle from 10 applications (the desktop
    selector's rule) opens a sheet, View views the cycle and opens the
    Pipeline (`/applications`, the board's link; the desktop goes to
    `/dashboard`), the trash confirms in a sheet that stays open while the
    delete runs.
  - **Reports** sit inside `BadgeGate` at both widths; below md the gate
    gets `closed={renderReportsClosed}` (`BadgeGateView`'s optional
    `closed` draws the closed states instead of today's explanations; absent,
    it renders exactly as before): the lock tile, today's words, "Visit
    Borderless" + "Sign in again" for `none`, "Sign in again" alone for
    `needs_reconnect` (AUTH-1050). The current card is the one report the
    API marks pending or overdue (effective status), "due" = start + day − 1
    (local day); an archived cycle shows "Not available". ReportDay: the
    status pill in the top bar (the list's effective status), the start
    date picked only on day 1, number fields `inputMode="numeric"`, a
    counter on each textarea, the bar (Cancel / Submit Report) only while
    the report can be submitted; a day that is not a report day goes back
    to `/reports`.
  - **Admin** (the admin header, its chips and the v3 admin boards): see [admin.md](admin.md#phone).
  - Hooks: `data-slot` `phone-cycles`, `cycles-current`, `cycle-row`
    (`[data-cycle-id]`), `phone-reports`, `reports-current`
    (`[data-day][data-status]`), `reports-closed` (`[data-reason]`),
    `phone-report-day` (`[data-day][data-mode]`); `data-action`
    `new-cycle`, `start-cycle`, `view-cycle`, `delete-cycle`,
    `confirm-delete-cycle`, `fill-report`, `visit-borderless`,
    `badge-gate-sign-in-again`, `submit-report`, `cancel-report`.

## The v3 screens and the signed-in boards

- **The v3 screens (PRD 0022)**: `/admin/users`, `/admin/companies`,
  `/admin/platforms`, `/admin/features`, `/admin/features/view`,
  `/admin/report-webhooks`, `/cvs/new` and `/applications/cv`, each
  from its own v3 board (v3/Cli's `/cli` gave way to 0023's `/mcp`, below). The signed-in eight keep the account area's wrapper
  shape: the page keeps its hooks, calls `useIsPhone()` after them and
  returns the board's `…ScreenView` with its own queries, forms and
  mutations (`report-webhooks-page.tsx` swaps `ReportWebhookFormDialog` for
  `PhoneReportWebhookSheet`); `/mcp` switches by CSS (below). `/cvs/new` and
  `/applications/cv` stay inside their `FeatureGate feature="cvs"` with
  today's Beta mark. A sheet closes when the width crosses md, and a
  half-filled form in it is lost. Details: [Admin — private
  company/platform rows](admin.md#admin--private-companyplatform-rows-componentsadmincatalog-visibilitytsx-approve-catalog-buttontsx-prd-0010-ac19ac20), [Admin — Report webhooks](admin.md#admin--report-webhooks-appprotectedadminreport-webhooks-adr-0024), [Admin —
  Features](admin.md#admin--features-appprotectedadminfeatures-prd-0013), [Master CVs](master-cvs.md#phone) and [Tailored CVs](tailored-cvs.md#phone) ("On a phone").
- **Signed-in screens from their boards** switch with `useIsPhone()` and
  keep today's data wiring: `WelcomeScreen` returns `PhoneWelcomeScreen`
  below md (v2/Welcome: `radiogroup` "How to start" of two `PhoneOption
size="lg"`, restore preselected, ONE CTA that follows the choice —
  `[data-action="restore"]` or `[data-action="start-fresh"]` — on the same
  restore / dismiss calls).

## Public screens

- **Public screens switch by CSS**, one tree per width with a `data-slot`
  per tree, so the static HTML hydrates as is: `/` (`PhoneLanding`
  `[data-slot="landing-phone"]`, v2/Landing; today's sections in
  `[data-slot="landing-desktop"]`), `/cookie-policy` (`PhoneCookiePolicy`
  `[data-slot="cookie-policy-phone"]`, today's words in the board's cards
  `li[data-slot="cookie-row"][data-cookie]`; today's page in
  `[data-slot="cookie-policy-desktop"]`), `/mcp` (`PhoneMcp`
  `[data-slot="mcp-phone"]`, 0023/McpPage: the hero with "Create a token",
  three steps, the server address in `[data-slot="mcp-phone-address"]` with
  Copy (`data-action="copy-address"`, "Server address copied" in its status
  line; a refused clipboard selects the address), the apps, the scope pills,
  its own footer; DeskMcpPage in `[data-slot="mcp-desktop"]`) and `/login`
  (see [Sign-in](auth-and-sign-in.md#sign-in-welcome-membership-badge-adr-0024-adr-0026)). `/` and `/mcp`
  share `PhoneLandingHeader`
  (`components/phone/landing/phone-landing-header.tsx`, on one row from 320
  to 430): at the left the home link, the Applika icon alone
  (`.ph-landing-home`, a 44px box reaching 7px into the gutter so the 30px
  icon sits on it, named `header.home`); at the right
  (`.ph-landing-actions`) the theme toggle, the flags-only language toggle,
  then `[data-slot="landing-phone-sign-in"]`, a `Link` styled
  `ph-btn ph-pri ph-sm`: `landing.signIn` to `/login`, or `landing.dashboard`
  to `/dashboard` once `useAuth()` is settled and authenticated (the desktop
  `LandingHeader`'s words). Below 360px (`@media (max-width: 22.49rem)`)
  the header's gutter is 16px and the button sits 4px from the flags, so
  "Dashboard" (106px) still fits at 320. The shared `.ph-landing-footer`
  ends both pages, `calc(48px + env(safe-area-inset-bottom, 0px))` below
  it.
  `PhonePublicBar` (`components/phone/phone-public-bar.tsx`,
  `header[data-slot="phone-public-bar"]`, sticky: back "Home" → `/` and the
  pair) is `/cookie-policy`'s alone. The md-and-up trees
  use `hidden md:contents` (and `(public)/layout.tsx` wraps `LandingHeader`
  and `LandingFooter` the same way), never `md:block`: a block wrapper
  would make the sticky landing header stick to the wrapper.

## Locator traps and hooks

- **Locator traps.** "Profile" is inside "View profile"; "Account" names the
  avatar, a back link and the hub's region; "Add", "Back" and "Dark" are
  inside longer names — use `exact: true` in Playwright. A row's name is its
  label only; its meta is its description. On the core screens: "Close" (a
  sheet's X), "Close it" (Today) and the Application bar's "Close" — use
  `[data-action="close-application"]`; the "Today" date chip vs the "Today"
  tab; the "Agenda" link and h1 vs the tab; the Pipeline's pills are tabs
  named with their counts ("All 34"); "Offer" (pill) vs "Offers" (stat);
  the picked-date trigger is named "Applied on"; "Pipeline" is a tab and
  the Application screen's back link; the Agenda's day panel is a
  `tabpanel`, not a region. In the account area: "Profile" and "Devices"
  are both the section links and today's tab names at md and up; "Active"
  is Devices' h1, its status pill words and the Cycles pill; "Revoke
  access" is the sheet's confirm and inside a card's "Revoke access for
  <name>"; "Sign out" is a card's button and the sheet's confirm (scope to
  `getByRole("alertdialog")`); "Sign in again" is the closed Reports'
  button and the Account hub's row; "Edit" is the Profile bar's button and
  each webhook card's (named "Edit <target>");
  "Delete" is inside "Delete <cycle>" and "Delete your account". On the v3
  screens: "Approve" is a private row's visible word inside "Approve
  <name>"; "Features" is a feature page's back link, a chip and the h1 of
  `/admin/features`; "Application" is the CV copy's back link and inside
  "Application CV"; "Add user" opens the sheet and "Add <user>" adds;
  "Download PDF" is inside "Download PDF of <name>" on the copy's picker;
  "Create token" is both the empty state's button and the create form's
  submit on Profile › MCP (scope to the dialog or sheet). Hooks: `data-slot` `phone-today`,
  `today-next-interview`, `today-stats`, `today-attention(-item)`,
  `today-upcoming(-item)`, `phone-pipeline`, `pipeline-summary`,
  `pipeline-empty`, `phone-application` (`data-application-id`,
  `data-closed`, `data-archived`), `application-actions`, `phone-agenda`,
  `agenda-event`; `data-action` `log-update`,
  `close-application`, `reopen`, `more`, `back`,
  `previous-week`, `next-week`, `alert`; rows carry `data-application-id`,
  `data-stage`, `data-stale`.

The unit-test helpers for phone screens, and the specs that walk them: [testing.md](testing.md#unit-tests-on-a-phone).
