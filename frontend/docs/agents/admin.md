# Admin

Read this before changing an `/admin` page or the admin header below md.

## Admin — private company/platform rows (`components/admin/catalog-visibility.tsx`, `approve-catalog-button.tsx`, PRD 0010, AC19/AC20)

The public companies/platforms admin screens (`admin/companies/companies-page.tsx`,
`admin/platforms/platforms-page.tsx`) gained a `VisibilityFilter` (All/Public/Private,
sends `visibility=public|private`, `all` sends no param), an "Added by" column
reading the row's nested `created_by.username` (a dash when absent — the
LEGACY flat `created_by_username` field is still on the wire but the web
no longer reads it) and, on private rows only, `ApproveCatalogButton` —
`Approve` behind an `AlertDialog` confirm, calling
`POST /admin/{companies|platforms}/{id}/publish`. A 409 (the row would
duplicate a public one) keeps the dialog open and shows the server's `detail`
VERBATIM in `[data-slot="approve-catalog-error"]`, naming the colliding public
row — never a generic message. A private row's own name carries `OnlyYouBadge`
with `label="Private"`.

**Below md** (PRD 0022) `/admin/companies` and `/admin/platforms` are
v3/AdminCompanies and v3/AdminPlatforms, one view (`CatalogScreenView`,
`components/phone/screens/admin-catalog-screen.tsx`) on each page's own
query, forms, schema and mutations: search, the All / Public / Private chips,
a card per row (the name with a Private pill, the address without its
scheme, who added it and how many applications use it; Companies adds the
status pill and switch), `PhonePager`, and Add, Edit, Approve and Delete in
sheets. A refused Add, Edit or Delete is said once, inside its sheet
(`[data-slot="catalog-form-error"]`, `[data-slot="catalog-delete-error"]`):
the pages pass `toastError: !isPhone` to the shared mutations, so no toast
repeats it; the desktop keeps today's toast. The company status switch has
no sheet, so its refusal stays a toast (a per-call `onError` on the phone).
Approve shows "Approve" and is named "Approve <name>"; its sheet (an
`alertdialog` with the row's address) keeps a 409 `detail` VERBATIM inside
it (`[data-slot="approve-catalog-error"]`). A used row's Delete is
`aria-disabled` on a phone, still focusable and described by its reason
(`[data-slot="catalog-delete-reason"]`); the desktop table keeps `disabled`.

## A paginated admin Platforms page (PRD 0010)

- **`components/admin/catalog-table.tsx`** is the shared admin table
  `companies-page.tsx` and `platforms-page.tsx` both render: search,
  `VisibilityFilter`, paging, Added by, Apps and Approve, plus a Status
  column only when a caller passes `onToggleActive` (companies only).
- **`/admin/platforms`** replaced `/admin/supports` (the step/feedback
  definition catalogs were already gone, R-021 — a lone "Platforms" tab is
  now the page itself) and is now PAGINATED like `/admin/companies`, with an
  `applications_count` that excludes drafts. `admin/supports/page.tsx` is a
  client-side `router.replace("/admin/platforms")` so a saved link still
  works — this is a static export, so there is no server-side rewrite.

## Admin — Report webhooks (`app/(protected)/admin/report-webhooks/`, ADR-0024)

The owner: "i must be able to configure a webhook for a pair of badges (1 or
more). Example, one webhook for "base" badge and another no "psp". Remove any
wording to Discord in admin area." A webhook holds one or more badges (BASE,
PSP or both); a report goes to every webhook holding a badge its author holds.
Nav tab "Report webhooks" (lucide `Webhook`) in `admin-nav.tsx`;
`admin/discord-webhooks/page.tsx` is a client `router.replace` to it (a saved
link still works; static export, no rewrite).

- `services/types/admin.ts` `AdminReportWebhook` (`id`, `label`, `badges`
  `("borderless_base"|"borderless_psp")[]` ordered base, psp — `[]` on a
  carried-over row, `webhook_url_masked`, `created_at`, `updated_at`);
  `CreateReportWebhook` (`badges` 1..2 distinct) / `UpdateReportWebhook`
  (optional `badges` REPLACES the set, never empty); there is no `badge`
  field. `admin-service.ts` CRUD on `/admin/report-webhooks`; `use-admin.ts`
  key `["admin","report-webhooks"]` (`ADMIN_REPORT_WEBHOOKS_KEY`).
  Create/update hooks raise no error toast: the page shows the 404/409/422
  `detail` verbatim in `[data-slot="report-webhook-form-error"]`; delete
  toasts its own.
- `components/admin/report-webhook-list.tsx` / `report-webhook-form-dialog.tsx`
  (four list states; one chip per badge, or "No badge, receives nothing";
  `li[data-slot="report-webhook-row"][data-webhook-id][data-badges]` with the
  keys space-separated or `none`, chips `[data-slot="report-webhook-badge"]`).
  The dialog's badges are a `role="group"` named "Badges" of two `ui/checkbox`
  (each named BASE / PSP, its one-line hint as description), kept in base, psp
  order by `toggleBadge`. `report-webhooks-page.tsx` owns the zod schema,
  mirroring `backend/app/application/validators/report_webhook.py` (the webhook
  URL regex, BIGINT as `BigInt`, label ≤ 100 code points) plus at least one
  badge ("Choose at least one badge: BASE or PSP", the API's words) on create
  AND edit — a carried-over row opens with none checked and Edit must pick one.
- The URL is a secret: the edit form reopens blank, a blank URL keeps the
  stored one, and only changed fields are sent (`badges` only when the set
  differs from the stored one). Only the masked form is ever shown.
- **Below md** the page draws v3/AdminWebhook (PRD 0022) under the admin
  header, which heads it "Report webhooks" with its lead (see [Phone](#phone)
  below): one card per webhook (label, a pill per badge, the masked
  address, Edit and Delete with today's names), Delete confirmed in the
  board's `alertdialog` sheet, "Add webhook" after the cards, today's words
  in the empty and failed-load cards. The delete sheet stays open while the
  DELETE runs (Delete busy, Cancel and Escape refused, the card dimmed
  behind it) and shows a refusal inside it
  (`[data-slot="report-webhook-delete-error"]`, `.ph-notice.ph-wh-refusal`,
  `getApiError`'s words) with no toast; the page's phone `onDelete` resolves
  with those words, or nothing once deleted. At md and up delete toasts as
  today. Add and edit open
  `PhoneReportWebhookSheet` (`components/phone/phone-report-webhook-sheet.tsx`),
  which takes `ReportWebhookFormDialog`'s props, so the page swaps one for
  the other on the same form, zod schema, submit and server refusal: the URL
  field opens blank, the edit sheet shows "Current:" with the masked
  address, the badges are two `PhoneCheckOption`s (`role="checkbox"`, named
  BASE / PSP, described by their line) in a fieldset "Badges", field errors
  sit under their fields and the refusal
  (`[data-slot="report-webhook-form-error"]`) above the buttons. The same
  query and handlers. The row hooks
  (`li[data-slot="report-webhook-row"][data-webhook-id][data-badges]`,
  `[data-slot="report-webhook-badge"]`, `[data-slot="report-webhook-url"]`)
  are the same at both widths.
- **No Discord wording in the admin area** except the address field: its
  add-mode placeholder `https://discord.com/api/webhooks/…` and "Invalid
  Discord webhook URL" (the stored masked address naturally reads
  `discord.com` too). `report-webhooks-page.test.tsx` asserts it.
  Playwright: `.check()`/`.uncheck()` the checkboxes.

## Admin — Jobs (`app/(protected)/admin/jobs/`, PRD 0012, R-033..R-035)

`/admin/jobs` (`page.tsx` shell over `jobs-page.tsx`), nav tab "Jobs" (lucide
`Search`, after Platforms) in `admin-nav.tsx`. Pattern:
`admin/report-webhooks/`. The h1 is "Job sources".

- `services/types/admin.ts` carries `AdminJobSource` (`id`, `code`, `name`,
  `base_url`, `platform_id`, `is_enabled`, `last_run_at`, `last_run_status`
  `"ok"|"failed"|"blocked"|null`, `last_run_error`, `last_run_found`,
  `last_run_saved`, `active_jobs`). `admin-service.ts`: `getJobSources()`,
  `updateJobSource(id, {is_enabled})` (a strict bool, `extra=forbid`),
  `startJobRun()`. `use-admin.ts`: key `["admin", "job-sources"]`
  (`ADMIN_JOB_SOURCES_KEY`).
- The presentational components are `components/admin/job-sources-table.tsx`
  (loading/error/empty/ready, one row per source: Source | On | Last run |
  Status | Found | Saved | Listed jobs | Last error, the table scrolling in its
  own focusable region), `job-run-controls.tsx` (`JobSourcesHeader`: h1, Run
  now, the always-mounted notice live region) and `job-sources-copy.ts` (every
  string, `formatJobLastRun` in UTC, the outcome words "OK"/"Failed"/
  "Blocked"/"Not run yet"). Row hook:
  `tr[data-slot="job-source-row"][data-source-code][data-enabled]`; outcome
  hook `[data-slot="job-source-outcome"][data-status]`. "OK" is also a
  substring of "RemoteOK" — use `exact: true` or the hooks.
- **The switch PATCH is optimistic** (`useUpdateAdminJobSource`): the cache
  flips at once, the switch is `aria-disabled`/`aria-busy` with a spinner
  while its own PATCH is in flight (the page tracks `pendingIds`), and a
  failure rolls back and toasts `getApiError`. A source that is off keeps its
  last outcome; there is no "Off" status.
- **Below md** the same page draws v2/Admin's Jobs under the admin header:
  one card per source (`li[data-slot="job-source-row"]` with the same
  `data-source-code`/`data-enabled`; `tr` at md and up, so a locator that
  must work at both widths drops the tag), a `PhoneSwitch` "Collect from
  <name>", Last run / Status / Listed jobs, the last error, then Run now and
  the same notice region. Same query, `pendingIds` and handlers.
- **Run now** (`useStartJobRun`, no toast in the hook): the page clears the
  notice BEFORE each POST (or the same words twice are not re-announced). 202
  → toast "Run started", the list refetches, and then refetches every 3 s for
  60 s (`JOB_RUN_POLL_*`) — the API has no "running" state or end signal. 409
  → an info notice with the server's `detail` ("A run is already in
  progress"); 503 and anything else → an error notice with the `detail`
  ("Background service unavailable"), or "Could not start a run. Try again."
  when there is no string `detail`. Pending uses the job board's pattern
  (`aria-disabled` + `aria-busy`, focus stays).

## Admin — Interview types (`app/(protected)/admin/interview-types/`, ADR-0029)

Two addresses, one tab: `/admin/interview-types` (boards AdminTypes /
DeskAdminTypes) and `/admin/interview-types/stages` (AdminStages /
DeskAdminStages); the "Interview setup" segmented control is a `nav` of
two links, the current one `aria-current="page"`. Admin only, not
beta-gated (R-036). `useInterviewTypesAdmin`
(`components/admin/interview-types/`) holds the state of both widths; the
phone screen is `components/phone/screens/admin-interview-types-screen.tsx`
(classes `ph-it-*`). A type row's stage select saves at once and says what
changed in the `role="status"` notice, and holds the new stage until the
refetched list lands (every write's `onSettled` returns the invalidations);
reorder is drag or the grip with Arrow Up / Down at md and up, ⋯ ("Actions
for {name}") → Move up / Move down below; Other never moves. A row has one
action besides Edit: Restore (archived), Delete (the API's `deletable`:
never `unknown`, the seven seeds or a used row), else Archive (a stage type
an interview type pre-fills shows it `aria-disabled` with the reason). The
edit sheets (`InterviewTypeForm`, `StageTypeForm`) render in a `Dialog` at md
and up and a `PhoneSheetFrame` below: the key is previewed from the English
name on create (`typeKeyOf`, the backend's rule) and fixed after; topics are
rows of English + Português inputs, at most 12; Cancel and Save are
`FormFootButtons` (the `Button` component at md and up). Every write
invalidates both admin lists and the users' `["interview-types"]` catalog.

## Admin — Flagged reports (`app/(protected)/admin/flagged-reports/`, ADR-0029)

Admin only, not beta-gated (R-036); no board (V2 patterns). Open (the
default), Hidden and All (`useFlaggedReports(status)`); each
`FlaggedReportCard` shows the company, the report (with the meta line the
company page's card shows, `useReportMeta`), its state (Open, Hidden,
Restored, Removed: `flaggedState`) and every flag's reason, details and
date, never who wrote or flagged it. Restore runs at once; Remove asks first
(`ConfirmDialog` at md and up, `PhoneConfirmSheet` below). At md and up a
toast says what happened; below md the screen says it once, in place
(`phone/screens/admin-flagged-reports-screen.tsx`, under the admin header's
chips, `SECTION_HEADS`). A resolution invalidates the lists and every
company page.

## Admin — Features (`app/(protected)/admin/features/`, PRD 0013)

The owner: "with the jobs featurw implemented i would like to block this
feature under beta features and release only to selected beta users". Nav
tab "Features" (lucide `FlaskConical`, after Jobs) in `admin-nav.tsx`.

| Route                       | Shell                                     | Component                                                               |
| --------------------------- | ----------------------------------------- | ----------------------------------------------------------------------- |
| `/admin/features`           | `admin/features/page.tsx`                 | `features-page.tsx` — key, name, stage, beta users, released, You       |
| `/admin/features/view?key=` | `admin/features/view/page.tsx` (Suspense) | `feature-view-page.tsx` — header + stage action, Your access, beta list |

- **The rows have no `id`: `key` is the identity** in URLs, React keys and
  every `/admin/features/{key}*` call. Types in `services/types/features.ts`
  (`AdminFeature`, `AdminFeatureMe`, `AdminFeatureUser`,
  `AdminFeatureUsersPage`); calls in `admin-service.ts` (`getFeatures`,
  `getFeatureUsers`, `addFeatureUser`, `removeFeatureUser`, `setFeatureStage`,
  `optOutFeature`, `optInFeature`).
- **Keys** (`hooks/use-admin.ts`): `["admin","features"]`
  (`ADMIN_FEATURES_KEY`) and `["admin","feature-users",key,params]`
  (`keepPreviousData`, so the search input never unmounts). EVERY feature
  mutation invalidates both AND `["user","features"]` — a release, a list
  change or an opt-out can change the admin's own nav — and its `onSuccess`
  RETURNS that promise, so the mutation (and the switch's pending state)
  lasts until the new `me` is on screen. No toast in the list/stage hooks:
  the components show the server's `detail` in place. Only
  `useSetFeatureOptOut` toasts (`getApiError`), since the switch has no error
  slot.
- **The presentational components are `components/admin/feature-*.tsx` and
  `feature-copy.ts`** (every word, `formatFeatureDate`, `featureHref`). Their
  promise callbacks (`onConfirm`, `onRemove`, `onAdd`) resolve with nothing
  on success, with the server's string `detail` to show it verbatim, and
  reject for anything else (a generic message); `feature-view-page.tsx`'s
  `detailOrThrow` is that adapter.
- **Not found.** No `?key=`, a features list without the key, or a 404 on
  the beta-list GET renders `FeatureNotFound` (the 404 `detail` as its h1).
- **Beta list.** Search (username only, debounced 250 ms, back to page 1;
  a CLEARED search applies at once, so the cached full list shows without an
  "empty" flash), 25 per page, remove behind an AlertDialog. A page that
  emptied under the admin offers "Go to page N". Added / Added by fold into
  the username cell below `lg`, not `sm`: from `md` the rail takes 240px and
  Remove would scroll off. A failed features load shows only the header
  error — Your access and the list need the stage and name to word themselves.
- **"Add user" dialog** searches `GET /admin/users?search=` (username or
  email, `useAdminUserSearch`, 10 rows, debounced; idle when blank).
  `GET /admin/users` has no "already listed" flag, so `listedUserIds` is
  DERIVED: the beta list searched with the same text (`per_page=100`) plus
  the page on screen. A listed user found only by email can still show
  "Add" — harmless, the PUT is idempotent (AC3).
- **Stage.** `FeatureStageAction`: beta → "Release to everyone", general →
  "Move back to beta", each behind an AlertDialog; the move-back body says
  "Users who are neither on this list nor admins lose access." The list is
  kept and editable in both stages.
- **Your access** (`FeatureOwnAccess`): "Use this feature myself", on = no
  opt-out (`true` → `DELETE …/opt-out`, `false` → `PUT …/opt-out`), the
  reason from `me.via`/`me.opted_out`. LOCKED (`aria-disabled`, still
  focusable, still showing the STORED choice) in general and while the
  admin is on the beta list (Plan corrections 9), with the words "Released
  to everyone. Your choice applies again if it moves back to beta." / "You're
  on the beta list, so you keep access. Remove yourself from the list to
  hide it." Pending passes `pendingValue` (the asked-for value) with
  `aria-busy`; focus stays.
- **Disabled checks.** Every disabled control here is `aria-disabled`, never
  `disabled`: jest-dom's `toBeDisabled()` does not see it, assert
  `toHaveAttribute("aria-disabled","true")`.
- **Name clashes** for e2e (substring match): "Release to everyone" / "Move
  back to beta" are both trigger and confirm, "Remove" is inside "Remove
  <user>" — scope confirms to `getByRole("alertdialog")` and use
  `exact: true`; "Beta list" is inside "Add users to the beta list"; reason
  vs hint sentences ("…released to everyone." / "Released to everyone. …")
  — assert the full strings.
- **Below md** (PRD 0022): `/admin/features` is v3/AdminFeatures
  (`AdminFeaturesScreenView`, `components/phone/screens/admin-features-screen.tsx`)
  under the admin header, which heads it "Features" with its lead: one card
  per feature, a link to its page named by the feature name, the stage pill,
  Key / Beta users / Released and the "You" row; today's words in the empty
  and failed-load cards (`PhoneEmptyCard`, `PhoneAlertCard`, "Try again").
  `/admin/features/view?key=` is v3/AdminFeatureView
  (`AdminFeatureViewScreenView`) on the page's own queries, mutations,
  search and page state, the not-found rule included: back "Features" and
  the System pill (no chips), the h1 and the stage pill, Key / Released, the
  stage button with its confirm sheet (Move back to beta confirms with the
  primary button), Your access (locked as above, showing the stored choice),
  the beta list (count, search, Add user, Remove in a sheet, `PhonePager` at
  25), the Add user sheet (it focuses its search; "Add <user>", then "<user>
  is on the list"; Done) and the not-found card ("Back to features"). Every
  confirm sheet is an `alertdialog` with the server's `detail` in place.

## Phone

- **Admin**: `admin/layout.tsx` (a client layout now) renders
  `AdminPhoneHeader` below md inside `AdminGuard`: "System" in the top
  bar, a title and its lead, the nine sections as `PhoneChipLink`
  chips (`ADMIN_TABS` from `admin-nav.tsx`; `aria-current="page"`, exact
  on `/admin`, by prefix elsewhere; the current chip scrolled into view).
  The title is "Admin Console" on the Dashboard and Jobs; each v3 section
  in `SECTION_HEADS` (Users, Companies, Platforms, Features, Report
  webhooks, PRD 0022; Interview types and Flagged reports, ADR-0029) puts today's page title (26px, `.ph-h1-26`) and
  subtitle there instead; a feature's page (`PILL_ONLY_PATHS`,
  `/admin/features/view`) gets the pill alone and heads itself. The title
  is the `h1` on every board (`ADMIN_BOARD_PATHS`: `/admin`,
  `/admin/users`, `/admin/companies`, `/admin/platforms`, `/admin/jobs`,
  `/admin/features`, `/admin/features/view`, `/admin/report-webhooks`,
  `/admin/interview-types`, `/admin/interview-types/stages`,
  `/admin/flagged-reports`) and
  a `p` with the same look over the two redirect shells (Supports, Discord
  webhooks), which keep today's content in `AdminPhoneContent` (20px
  sides). The Jobs board draws no title, so it carries a visually hidden
  `h2`. `/admin/users` is v3/AdminUsers (`AdminUsersScreenView`: search,
  five sort chips, the count, a row per user with the administrator
  switch, `PhonePager` at 15, a user's details sheet); the other v3
  sections are under [Admin — private company/platform rows](#admin--private-companyplatform-rows-componentsadmincatalog-visibilitytsx-approve-catalog-buttontsx-prd-0010-ac19ac20), [Admin —
  Report webhooks](#admin--report-webhooks-appprotectedadminreport-webhooks-adr-0024) and [Admin — Features](#admin--features-appprotectedadminfeatures-prd-0013).
- Hooks: `data-slot` `admin-phone-header`,
  `admin-phone-title`, `admin-phone-chips`, `admin-phone-content`,
  `phone-admin-dashboard`, `admin-stats`, `phone-admin-jobs`,
  `job-source-row` (now an `li` below md, same `data-source-code` and
  `data-enabled`), `job-run-now`, `job-run-notice-region`,
  `phone-admin-webhooks`, `report-webhook-row`, `report-webhook-url`
  (the masked address only); `data-action` `add-webhook`,
  `edit-webhook`, `delete-webhook`,
  `confirm-delete-webhook`. The v3 admin boards add `data-slot`
  `phone-admin-users`, `user-sort`, `user-count`, `admin-users`,
  `admin-user-row`, `users-empty`, `user-detail-facts`,
  `user-detail-stats`, `phone-admin-catalog`, `visibility-filter`,
  `catalog-count`, `catalog-list`, `catalog-row`, `catalog-url`,
  `catalog-meta`, `catalog-empty`, `catalog-delete-reason`,
  `approve-catalog-row`, `approve-catalog-sheet`, `approve-catalog-error`,
  `delete-catalog-sheet`, `catalog-delete-error`, `catalog-form`,
  `catalog-form-error`, `phone-admin-features`, `features`, `feature-row`,
  `feature-link`, `feature-you`, `features-empty`, `features-error`,
  `phone-admin-feature`, `feature-own-access`, `feature-beta-list`,
  `feature-beta-user`, `feature-add-user-sheet`, `feature-not-found`,
  `report-webhooks`, `report-webhooks-empty`, `report-webhooks-error`,
  `delete-webhook-sheet`, `report-webhook-form`,
  `report-webhook-url-current`, `report-webhook-badge-options`;
  `data-action` `view-user`, `toggle-admin`, `add-catalog`,
  `edit-catalog`, `save-catalog`, `toggle-active`, `approve-catalog`,
  `confirm-approve-catalog`, `delete-catalog`, `confirm-delete-catalog`,
  `use-feature`, `add-user-done`, `save-webhook`.
