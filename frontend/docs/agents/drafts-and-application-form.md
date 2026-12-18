# Application drafts and the application form

Read this before changing `/applications/new-with-cv`, the drafts, the application form's fields or the company and platform pickers.

## Application drafts (`src/components/application-drafts/`, PRD 0010)

The owner: "i want to add option to the user to create a job application and a
cv together (this option will be available only in the web app, no support to
the cli) … open a new page where the user selects a master cv to use as
template, let the user edit the cv to the job and then in the next step the
user fills the data about the application." Clarified: step order reversed —
"the user first fill the data related to the application and then in the
second step select a master cv to edit, this way i can create a draft
application entry."

- **Two steps, one draft, one page.** `/applications/new-with-cv?id=&step=`
  (`new-with-cv-page.tsx`) owns BOTH react-hook-form instances (the
  application fields and the CV fields) and both autosave loops, mirroring
  `application-cv-page.tsx`'s "the page owns the schema, the presentational
  components render it" convention. `draft-cv-step.tsx` is the same
  picker/editor split as `application-cv-page.tsx`, reused against a DRAFT id
  — the backend accepts a draft id under `/applications/{id}/cv` exactly like
  a real application id.
- **The draft carries a date from the moment step 1 exists (AC1,
  R-003).** `showDate` is GONE from `ApplicationFields` — both callers ask for
  the application date now. A new draft presets it to the browser's own
  calendar day, never `toISOString()` (`localCalendarDay()` in
  `draft-copy.ts`); a resumed draft shows its STORED value
  (`applicationValuesFromDraft`, `services/types/application-drafts.ts`'s
  `DraftInput.application_date`); every autosave POST/PUT sends it, like every
  other field; and Finish flushes the current value with one more PUT and
  sends THAT SAME value to `POST /applications/drafts/{id}/finish` — never a
  freshly computed "now", even if "now" has moved on since the draft was
  created. `maxDate={new Date()}` refuses a future pick client-side; the
  server's own `ensure_not_in_future` is the real gate (a 422 shows "Not
  saved", the sheet's and the draft page's existing failed-autosave copy,
  unchanged).
- **`application-fields.tsx` is the field set the side sheet and the draft
  page share.** It was extracted from `application-form-sheet.tsx`
  (characterized first in `application-form-sheet.test.tsx` — the payload
  shapes for an existing company id, a brand-new `{name, url}` company and a
  name-only company, plus the validation messages — so the extraction could
  not silently change any of them). The sheet still owns its own zod schema,
  its own submit and its own Sheet chrome; `ApplicationFields` owns only the
  fields. The first section's third line is the application date and then the
  job link, side by side (AC3/AC4, R-037) — same `ROW2` grid both
  fields before it use, not a full-width row of its own any more.
- **Card-free, flat sections (AC10-AC16, R-043..R-049).**
  `form-section.tsx`'s `FormSection` dropped its `icon` prop and its `Card`
  shell: a section is now a bare `<section>`, a title (`as="h2"` on the page,
  `as="h3"` in the sheet, under the sheet's own `h2` title) plus a muted
  description, and its fields — no card, no icon, anywhere, in either caller.
  A `FormSection` immediately after another one gets
  `border-t border-border/60 pt-5` from a CSS sibling selector
  (`[[data-slot=form-section]+&]`) — the hairline AND the whitespace AC12
  asks for, on TOP of the `application-fields.tsx` root's own `gap-5` between
  sections. Rows inside a section are `gap-3` (`ROW2`/`ROW3`), still
  `grid-cols-1` narrow and `@md/app-form:grid-cols-2|3` wide — nothing here
  needed a media query, `application-fields.tsx`'s root was already
  `@container/app-form`. Neither caller puts a width limit of its own on the
  form any more (AC5) — `draft-application-step.tsx` dropped the `max-w-4xl`
  it used to pass, and the new-with-cv PAGE (not the fields) is what bounds
  the content column, same as any other page.
- **Step 1's bottom row is Cancel + Continue to CV (AC15).**
  `DraftFooterActions`' step-1 branch grew a `LinkButton` to `/applications`
  beside the existing Continue button. Cancel never deletes an existing
  draft — it is a plain navigation, not a mutation. Its one piece of behaviour
  is the `hasUnsavedRisk` prop (the SAME condition `new-with-cv-page.tsx`'s
  own `beforeunload` guard already computes): risky, the click is intercepted
  and replaced with `window.location.assign("/applications")` — a REAL
  top-level navigation, so the browser's native `beforeunload` prompt gets a
  chance to fire, which a Next.js client-side transition would skip
  entirely; with nothing at risk it is left as a plain link. This is
  deliberately narrower than `draft-page-states.tsx`'s "Back to applications"
  link, which stays exactly as it was.
- **The autosave contract (`use-debounced-autosave.ts`).** One request in
  flight, the latest value always wins: a change mid-flight is queued and
  fires the instant the first request settles, with NO extra debounce wait.
  ~1000ms after the last change, `PUT` is always a FULL replace of
  `DraftInput` — never a partial, exactly like the application's own update.
  **Unmounting sends the save still waiting out its delay** (leaving the
  page, or crossing md, which remounts it), with the last value: nothing
  when no save waits (no change, or not ready), and a change queued behind
  the request in flight goes once that request settles, never two at once.
  After unmount `onSave` is the last rendered one and no state is set; the
  effect marks itself mounted again on Strict Mode's second mount. A draft
  created by such a save takes its `?id=` only while the address is still
  `/applications/new-with-cv` (a remount across md), never after the user
  left. The page that mounts next seeded from the cache, so it shows a LATER
  save it did not make (`savedAt`: `updated_at`, else `created_at`) while its
  form still holds what it last seeded or saved, for the application form and
  the CV copy alike; a stale refetch is never later, so it never stomps an
  edit.
  `AutosaveStatus` treats the debounce WAIT itself as `"saving"` so `Saved`
  never shows over unsaved typing; the flip happens during RENDER (React's own
  "adjust state when a prop changes" pattern), never inside a `useEffect` body
  — a synchronous `setState` in an effect is a lint error in this repo
  (`react-hooks/set-state-in-effect`), and this project's `react-compiler`
  ESLint plugin ALSO forbids reading or writing a `ref.current` during render;
  keep every piece of render-visible derived state in `useState`, and move
  ref-only bookkeeping (things only an async callback reads) into refs
  updated from effects or event handlers, never from the render body.
- **No draft until company, role and platform are all set (AC6).** Before
  that, what the user types lives only in the page's own React state — nothing
  is ever written to `localStorage`/`sessionStorage`/IndexedDB — and a
  `beforeunload` listener warns before closing or reloading while typing is
  unsaved (before the draft exists, or while an autosave is `saving`/`error`).
  The first successful save is a `POST /applications/drafts` that mints the
  draft id and `router.replace`s `?id=` onto the URL; every later save on
  either step is a `PUT`.
- **Company/platform resolution on the draft is NOT the sheet's.** The
  sheet's `CreateApplicationPayload.company` accepts an id OR a bare
  `{name, url}` object and lets the SERVER decide; `DraftInput` requires an
  explicit `company_id: string | null` and `company_name`. So the draft page
  resolves a brand-new company itself: a URL confirmed for it calls
  `POST /companies` (`useCreateCompany`) and takes the 201/200 id back
  (AC18); no URL means `company_id: null` and the typed name stays free text
  forever (AC16, matches the sheet). `CompanySelect` gained an optional
  `onCompanyChange` callback (existing pick, inline create, or clear) purely
  so the draft page can recover the NAME of an existing selection, which the
  polymorphic form field alone does not carry — the sheet ignores it.
- **The platform picker (`components/applications/platform-select.tsx`,
  AC14).** A Popover+Command combobox, the `CompanySelect`/`TimezoneSelect`
  pattern: an exact case-insensitive match is offered instead of "Create"
  (AC17); "Create "X"" swaps the list for a name + optional URL form
  (`POST /platforms`); a 409 refetches `["supports"]` and selects the
  colliding row with the server's `detail` shown verbatim (`useCreatePlatformOutcome`
  in `hooks/use-create-platform.ts`). It replaces the plain `<Select>` in
  `application-fields.tsx`, so both the sheet and the draft page get it for
  free. A platform may have no URL, whoever adds it — every list renders a
  `url: null` row without error.
- **Private rows (AC15).** `OnlyYouBadge` (`components/applications/only-you-badge.tsx`)
  marks a `is_public === false` company or platform in both pickers with
  "Only you"; the admin screens pass `label="Private"`. The backend already
  filters visibility; this is the UI half only.
- **Applications | Drafts tabs (AC8/AC9, R-041/R-042).** On the
  current cycle, `applications-page.tsx` wraps the toolbar+filters+list in a
  shadcn `Tabs` (`variant="line"`): "Applications" (`defaultValue`, so it is
  always the one selected when the page opens — Tabs state is not persisted
  across a remount) holds the list, its filters and its empty state exactly as
  before this slice; "Drafts" holds `DraftsSection` and carries the draft
  count as a small pill PLUS one `sr-only` span reading the whole accessible
  name `` `Drafts (${n})` `` (the visible pill stays `aria-hidden` — do not
  read the count off it in a test, read the tab's accessible name). On an
  ARCHIVED cycle there is no `Tabs` at all — the toolbar and list render
  directly, with no drafts, unchanged from before tabs existed.
- **`drafts-section.tsx` (AC2) is now the Drafts tab's WHOLE body, not a
  section that floats beside the list.** It lost its own `h2`/description
  header (the tab trigger already says "Drafts") and its early-return on an
  empty list: with no drafts it renders "No drafts yet." plus a "New with CV"
  link (`applications.page.newWithCv`, the component subscribes through `useTranslations`) instead of `null` — including
  right after the LAST draft is deleted, so the tab never goes blank. It still
  returns `null` only while `isLoading`. Resume (`draftResumeHref`) always
  targets `/applications/new-with-cv?id=`; the PAGE decides step 1 vs step 2
  from `has_cv` (AC12). Delete is an `AlertDialog` confirm; deleting a draft
  takes its CV copy with it, same cascade as deleting a real application.
- **Finish (AC9/AC10).** Disabled with the missing list
  (`DRAFT_REQUIREMENT_ORDER`: company, role, platform, then "CV copy") shown
  via `missingLabel()`. Before calling `POST /applications/drafts/{id}/finish`
  it flushes both forms with one more full-replace `PUT` each, so nothing
  typed in the last debounce window is lost even if it has not fired yet. A
  422 (no CV copy, or a future date) surfaces as the server's own `detail` in
  `[data-slot="draft-finish-error"]`.

## Company picker = platform picker; a three-section application form (PRD 0010)

The owner: "i liked how you did the select input for platform, do the same for
company as well, same select component with same behavior." Both pickers are
now one component.

- **`components/applications/catalog-select.tsx`** is the WHOLE picker
  (`Popover` + `Command`, search, an exact-match rule, "Create "X"" → a name +
  optional URL form, `OnlyYouBadge`), extracted from what used to be
  `platform-select.tsx` alone. `platform-select.tsx` and `company-select.tsx`
  are now thin wrappers: `exactMatchReplacesCreate` is `true` for platforms
  (an exact match replaces Create, R-017/R-020 unchanged) and `false` for
  companies (a matching name is listed first but Create still shows, R-021 —
  the server only reuses a company when BOTH name and URL match). Confirming
  a URL calls `POST /companies`/`POST /platforms` from inside the picker
  itself and selects the id (201 new or 200 reused); a blank URL keeps the
  typed name as free text on that application only (`id: ""`). There is no
  more separate "Company URL" input or `onCompanyUrlBlur` — the picker owns
  the whole create flow now, for both catalogs.
- **`hooks/use-platforms.ts`** (`usePlatforms(name?)`) reads the new
  `GET /platforms?name=` for the web picker — visible platforms only, search
  substring, ordered by name. `GET /supports` answers the platforms only
  since ADR-0028; the web no longer uses it for the platform picker.
- **`components/applications/form-section.tsx`** (`FormSection`) is the flat
  section (no card, no icon) every application form section uses. `application-fields.tsx` groups
  its fields into three: "Role & company" (role+source, company+platform, the
  application date and the job link), "Details" (work
  mode+experience+country, currency+period, the salary trio), "Posting &
  notes" (job description, then additional notes). The sheet passes
  `as="h3"` sections (its own `SheetTitle` is the `h2`); the new-with-cv page
  keeps the default `h2` sections under its own page `h1`.

## Phone

- **On a phone (PRD 0021).** Below md the page renders v2/Draft
  (`DraftScreen`) from the SAME state, after all its hooks ran: both forms,
  both autosave loops, Finish and the beforeunload guard are unchanged. Step
  1 puts the board's six fields first and the rest (the application date
  included) under "More details"; step 2 summarises the copy as the board's
  rows and edits it in place ("Edit the CV copy"), see below.
  Crossing md remounts the page: the phone page sends the change typed in
  the last second as it unmounts, and the desktop page shows it once the
  server has it (and the reverse).
  - **The draft** (`screens/draft-screen.tsx`): step 1 is the board's
    Company, Role, Platform, Experience + Work mode, Job description, then
    "More details" (`[data-action="more-details"]`, hidden not unmounted, it
    opens itself when a field inside starts failing) with Source, the
    application date (`DatePickerInput` labelled "Application date"), link,
    country, salary and notes. Step 2 before a copy: the "Tailor by
    keywords" switch card (with `jobs` and a saved job description) and the
    master CV options; with a copy: the board's section rows
    (`li.ph-sec-row[data-section]`, "Reordered" from `adjustments`), today's
    `CvFitPanel` (`[data-slot="cv-fit-panel"]`, `jobs` only) and "Edit the
    CV copy", which edits the copy IN PLACE (`[data-slot="draft-cv-editor"]`,
    `PhoneCvSections` with h3 rows on the page's CV form, autosaved) — not
    `/applications/cv?id=`: that page reads the application from the
    cycle's list and the API lists no draft, so a draft id lands on "not in
    the cycle". `useBaseCvs` is called in `DraftScreen` only, so the
    desktop's step 1 sends nothing new. "Delete copy", "Show changes" and
    the diff downloads stay desktop-only.

The `data-slot` and `data-action` hooks and the locator traps of the jobs, CVs and draft boards are in [jobs-and-beta-features.md](jobs-and-beta-features.md#phone).
