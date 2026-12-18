# Job board and beta features

Read this before changing the job board, a beta gate (`FeatureKey`, `FeatureGate`, `useHasFeature`), or a control that shows only with a feature.

## Job board (`src/components/jobs/`, PRD 0012)

- **Routes.** `/jobs` (`jobs-page.tsx`) and `/jobs/view?id=`
  (`job-view-page.tsx`), each a Suspense shell. A 404 on `GET /jobs/{id}` (or
  no `id`) renders `JobNotListed` — its own h1 "This job is no longer listed"
  and "Back to jobs".
- **Filters live in the URL** with the SAME keys `GET /jobs` takes (`search`,
  `source`, repeated `tags`, `min_fit`, `posted_within_days`, `sort`,
  `include_dismissed`, plus `page`). `job-filters-url.ts` is the single pure
  translation: `filtersFromSearchParams` (garbage reads as the default,
  numbers clamp to the server's ranges, tags trim/dedupe/cap at 10 x 100),
  `filtersToSearchParams` (defaults OMITTED, so `/jobs` is the default view and
  a saved search normalises to its shortest URL), `sameJobFilters`,
  `normalizeJobFilters`. The page reads with `useSearchParams` and writes with
  `window.history.pushState` (a page past the end: `replaceState` to the last
  one) — never `router.replace`, a no-op here (see [Profile — GitHub restore](auth-and-sign-in.md#profile--github-restore-and-membership-srccomponentsprofile-adr-0024)).
- **The tags TRAP.** axios serialises an array as `tags[]=a&tags[]=b`, a key
  the API ignores, so the tag filter would silently do nothing.
  `JobService.list` builds the query string itself (`jobListQuery`) from
  `filtersToSearchParams`: repeated `tags=` keys, `page`, `per_page=25`.
  `job-service.test.ts` pins the exact string.
- **Query keys** (`hooks/use-jobs.ts`): `["jobs", filters, page]`
  (`keepPreviousData`, so a filter change does not flash the skeleton) and
  `["job", id]`. `useDismissJob`/`useRestoreJob` are OPTIMISTIC: a list without
  dismissed jobs drops the job at once (total - 1), a "Show dismissed" list
  marks it, the detail flips; rollback + `getApiError` toast on failure;
  invalidate `["jobs"]` and `["job", id]` on settle.
  `useStartApplicationFromJob` invalidates `["jobs"]`, `["job"]` and
  `["application-drafts"]` and toasts nothing. `use-job-searches.ts` owns
  `["job-searches"]`; its mutations toast nothing either (the menu shows a 409
  inline). **`useCreateBaseCv`/`useUpdateBaseCv`/`useDeleteBaseCv` also
  invalidate `["jobs"]` and `["job"]`** (R-016, Plan corrections 14): a fit
  depends on the master CVs.
- **Fit words.** `FitBadge` reads `Fit 72%` (rounded, clamped 0..100) and
  never colour alone; bands strong >= 70, partial >= 40, low (neutral) below.
  The list item shows NO badge when `best_fit` is null; the detail lists one
  row per master CV, best first, and a CV missing from `fits` reads "No fit
  yet". The list shows the STORED score and the detail the LIVE one; they may
  differ until the worker recomputes. Do not "fix" that in the UI. A user with
  no master CV (`useBaseCvs()` loaded empty) gets `MasterCvInvitation`
  ("Create a master CV to see how well you fit each job", `/cvs/new`), no fit
  anywhere (the page strips `best_fit`) and a disabled "Minimum fit". Without
  `cvs` there is no fit at all, and no invitation: see [Beta features](#beta-features-prd-0013).
- **Draft / Applied.** `JobStatusBadge` links "Draft" to
  `/applications/new-with-cv?id=<id>` and "Applied" to
  `/applications?focus=<id>` (`jobApplicationHref`). "Start application" is
  rendered ALWAYS, beside the badge (orchestrator decision):
  starting again is how AC8's "offers to open the one that exists" is
  reached.
  That holds with `cvs`; without it (PRD 0015) there is no Start and "Draft"
  is plain text (`linkDraft={false}`), while "Applied" always links.
- **The start flow.** `StartApplicationFlow` (`start-application-flow.tsx`)
  is the data half of `StartApplicationDialog`, mounted once per page: master
  CVs from `useBaseCvs`, fit labels and `canTailor` from `useJob(job.id)` —
  `JobSummary` has no `description_text`, so the dialog MUST read the detail.
  "Verbatim copy" is preselected; "Tailor by keywords" is NOT RENDERED for a
  blank description (R-026), never just disabled. No CV picked sends
  `{job_id}`; a CV sends `{job_id, base_cv_id, tailoring}`; both always add
  `application_date: localCalendarDay()`, so the draft carries the
  user's local day, never the server's UTC one. Success
  `router.push("/applications/new-with-cv?id=<id>&step=cv")` and the dialog
  stays pending until the page changes. A 404/422 `detail` shows INLINE
  (`data-slot="start-application-error"`, e.g. "This job has no title to start
  from"); a 409 refetches the job and offers "Open draft" / "Open
  application". The success signal — Start, "Tailor by keywords", "Create
  draft" = 3 clicks after the CV is picked — is counted in
  `jobs-page.test.tsx`.
- **Saved searches** (`SavedSearchesMenu`, R-031/R-032): apply pushes the
  saved filters through `normalizeJobFilters` (the server returns them FULL,
  defaults included); save sends `normalizeJobFilters(current)` — only
  `JobFilters` keys, never `page` (an unknown key is a 422). At 10 "Save
  current search" is disabled with "You can keep up to 10 saved searches". A
  4xx `detail` resolves into the dialog inline. No notification control
  exists anywhere, by design (R-032).
- **Sources.** No user route lists them: `JOB_SOURCES` in
  `services/types/jobs.ts` fixes Himalayas and RemoteOK (Plan corrections 18).
- **Accessible-name collisions** for e2e (substring match): "Dismiss" /
  "Dismissed", "Draft" / "Open draft", nav "Jobs" / "Back to jobs", "Rename" /
  "Rename <name>". Use `exact: true`. A dialog has its own sr-only "Close", so
  the conflict panel's "Close" is not unique by name.

## Beta features (PRD 0013)

The owner: "with the jobs featurw implemented i would like to block this
feature under beta features and release only to selected beta users, all mew
features in the feature will follow the same pattern, start as beta and then
release to everyone". The workspace rule is `.claude/rules/beta-features.md`
(at the workspace root, outside this repo): every new feature users who are
not admins can see starts in beta, gated the way `jobs` is below.

- **The API is the rule; the web only hides.** `GET /users/me/features`
  (`services.features.getMine()`, `services/types/features.ts`) answers the
  caller's own `{key, stage}` list; an absent key is no access, and the
  server already 404s every gated route without it. `FeatureKey` is the union
  of the keys the web gates on (`"jobs" | "cvs" | "platform_insights"`
  today) — a new feature adds its key there.
- **`hooks/use-features.ts`.** `useMyFeatures(enabled?)` (key
  `["user", "features"]`) has `staleTime: 0` and `refetchOnWindowFocus: true`
  — an admin's change reaches the screens on the next mount, page load or
  focus, with no deploy (AC2). A failed call is NO features (a web deployed
  before the migration gets a 500), keeping the last good answer if there is
  one; no toast. `useHasFeature(key)` returns `{has, stage, isLoading}`, and
  while loading `has` is `false`, so nothing gated flashes in.
- **Nav.** A `NavItem` with `feature` renders only with that key:
  `navItemsFor(isAdmin, features, access)` drops it, and marks it `beta` while the
  stage is `beta`. Reports also needs `access.hasReportsBadge` (ADR-0024). `(protected)/layout.tsx` passes `useMyFeatures(isAuthenticated)`.
  The entry counts are in [Routing](routing.md). `SidebarNav` renders `BetaBadge` on a `beta` entry, `aria-hidden`
  and pointed at by `aria-describedby` — the link's accessible name stays
  exactly the label ("Jobs"), its description is "Beta", its TEXT is
  "Jobs Beta" (why `shell-responsive.spec.ts` pins Jobs with a regex).
- **`components/features/feature-gate.tsx`** (`<FeatureGate feature>`): the
  children with the feature, a `role="status"` spinner
  (`data-slot="feature-gate-loading"`) while loading, else
  `<NotFoundMessage variant="shell" />` — the SAME words as `app/not-found.tsx`
  (`components/layout/not-found-message.tsx`, h1 "404"), so a gated route
  never says the feature exists. Put the gate ABOVE the component that calls
  the feature's hooks: `jobs-page.tsx` and `job-view-page.tsx` export a
  `FeatureGate` wrapper over an inner component, so no job request goes out
  without `jobs`.
- **`components/features/beta-badge.tsx`** (`BetaBadge`, words in `features.beta`): the
  word "Beta", never colour alone; `size="sm"` in the nav, default beside an
  h1. Always a SIBLING of the h1, never inside it, so heading names stay
  exact (`jobs.spec.ts`). `JobDetailView` takes it through `titleBadge`.
- **Controls inside ungated screens.** "Tailor by keywords" and `CvFitPanel`
  on `application-cv-page.tsx` and `new-with-cv-page.tsx` (draft step 2)
  render only with `jobs`, and `useApplicationCvFit` is enabled only with it.
  NOT gated on `jobs`, by design: an existing keyword copy's "Reordered by job
  match" list, the Drafts tab, Finish, `/admin/jobs` and the admin-nav "Jobs"
  tab (admin-only screens are never gated). Losing a feature hides controls;
  it never deletes or alters what the user made with it.
- **`cvs` (PRD 0015)** gates the CV builder, the CV copies and the drafts.
  Without it: no CVs entry, the CV routes are "page not found" (see
  [Routing](routing.md)), no CV link on an application row (`showCvLink`), no Drafts tab
  and no "New with CV" (`applications-page.tsx` takes the archived-cycle shape,
  `NewApplicationActions` `showNewWithCv`), and `useDrafts(enabled)` and
  `useBaseCvs()` (enabled only with `cvs`) send nothing. On the job board, fit,
  "Start application" (and its "Tailor by keywords"), the master CV invitation
  and the draft link need both `jobs` and `cvs`: without `cvs` the page strips
  `best_fit`, hides the Sort select and "Minimum fit" (`showFit`) and drops
  `min_fit` / `sort=fit` from the filters (a stale URL or saved search),
  shows `JOBS_COPY.subtitleNoCvs`, and the detail renders no fit column. The
  server sends no fit without `cvs` anyway.
- Tests seed `["user", "features"]` with `client.setQueryData` before render
  (plus a `services.features.getMine` mock) so the gate opens on the first
  frame; the cases written before PRD 0013 run with `jobs`, and those needing
  CVs, drafts or fit also seed `cvs`.

## Phone

- **On a phone (PRD 0021).** Below md `/jobs` is v2/Jobs and `/jobs/view`
  v2/JobDetail, inside the same `jobs` gate, on the same hooks and URL keys
  (`use-job-board.ts` holds the URL writing and the saved-search wiring both
  widths use); "Show more" replaces the pager and writes no `?page=`; a card
  shows its Draft/Applied mark or Dismiss, and Start application is the job
  page's, as the StartApplication sheet on `useStartApplicationFlow`. The hooks and
  the locator traps are below.

- **Jobs, CVs and the draft (v2/Jobs, v2/JobDetail, v2/StartApplication,
  v2/Draft, v2/CVs, v2/CVEditor).** Each phone branch sits INSIDE the page's
  existing `FeatureGate` (`jobs` for `/jobs` and `/jobs/view`, `cvs` for
  `/cvs`, `/cvs/editor` and `/applications/new-with-cv`), so no gated request
  leaves without access; the draft's inner `jobs` checks stay.
  - **Jobs** (`screens/jobs-screen.tsx` `JobsScreen`): the URL's filters
    through `components/jobs/use-job-board.ts` (`useUrlJobFilters`,
    `writeJobsUrl` with `pushState`, `withoutFit`, `useSavedSearchesMenu` —
    the desktop board reads the same module); page 1 is `useJobs(filters, 1)`
    and every "Show more" page `useQueries` on the same `["jobs", filters,
page]` key, so the optimistic dismiss reaches all of them; the phone
    writes no `?page=` and a filter change starts again at page 1; a failed
    later page keeps the list, toasts and retries on the next tap. Search
    debounced 300 ms (Enter or blur flushes); Best fit / Newest are
    `aria-pressed` chips in a `toolbar` "Sort and filters"; the source is a
    sheet of buttons (a tap applies and closes); "More filters" is a sheet
    with tags, minimum fit, published within, Show dismissed and today's
    `SavedSearchesMenu` (desktop sizes). A card is an `article` named by its
    title; it shows its Draft/Applied mark OR Dismiss (the board), never
    Start application (that is on the job page). Without `cvs`: no fit, no
    Best fit, no invitation, "Draft" plain text.
  - **A job** (`screens/job-detail-screen.tsx` `JobDetailScreen`): "Your fit"
    is a `section` (`[data-slot="job-fit-list"]`) of Radix `Tabs` (tablist
    "Master CV", chips "Name · 82%" / "Name · No fit yet", best first); every
    panel is force-mounted with a visually hidden h3 = the CV's name, and the
    inactive ones are `display: none` (`.ph-jd-card[data-state="inactive"]`).
    The ring is `role="img"` "Fit 82%". Start application is
    `screens/start-application-sheet.tsx` `StartApplicationSheet` on
    `useStartApplicationFlow` (`components/jobs/start-application-flow.tsx`;
    the desktop dialog is `<StartApplicationDialog
{...useStartApplicationFlow(props)} />`), a `dialog` "Start an
    application" with the same radios, preselection, 409 and inline errors.
  - **CVs**, **the CV editor** and **the draft**: see [master-cvs.md](master-cvs.md#phone) and [drafts-and-application-form.md](drafts-and-application-form.md#phone).
  - Hooks: `data-slot` `phone-jobs`, `jobs-toolbar`, `job-list`,
    `job-list-item` (`article[data-job-id][data-dismissed]`), `fit-badge`
    (`[data-band][data-score]`), `job-status-badge[data-status]`,
    `job-dismissed-mark`, `job-list-empty`, `job-list-no-matches`,
    `job-source-options`, `job-filters-sheet`, `job-saved-searches`,
    `phone-job-detail[data-job-id]`, `job-fit-list`, `job-fit-tabs`,
    `fit-ring`, `fit-keyword-group[data-kind]`, `job-description`,
    `job-not-listed`, `start-application-form`, `start-application-error`,
    `start-application-conflict`, `phone-cvs`, `cv-list`,
    `cv-card[data-cv-id][data-deleting]`, `cv-new-tile`, `cvs-limit`,
    `cvs-empty`, `phone-cv-editor`, `cv-acc[data-section][data-open]`,
    `phone-draft[data-step]`, `draft-stepper`, `draft-application-step`,
    `draft-more-details`, `draft-cv-step`, `draft-cv-copy`,
    `draft-cv-editor`, `tailor-by-keywords`, `draft-no-master-cv`,
    `draft-not-found`, `draft-missing`, `draft-finish-error`,
    `autosave-status[data-state]`; `data-action` `sort-fit`, `sort-newest`,
    `choose-source`, `more-filters`, `dismiss-job`, `restore-job`,
    `show-more`, `clear-filters`, `company-website`, `view-on-source`,
    `start-application`, `create-draft`, `open-existing`, `edit-cv`,
    `delete-cv`, `confirm-delete-cv`, `new-cv`, `download-pdf`,
    `toggle-cv-section`, `cancel-cv`, `save-cv`, `more-details`,
    `continue-to-cv`, `cancel-draft`, `back`, `finish`, `create-cv-copy`,
    `edit-cv-copy`, `done-editing-cv`, `retry-autosave`.
  - Locator traps: "Jobs" is the back link on a job and the h1 of `/jobs`;
    "CVs" the back link of the editor and the h1 of `/cvs`; "Done" closes
    More filters and the draft's inline CV editor; "Close" is the start
    sheet's X and the 409 panel's own button; "Draft" is a card's mark and
    inside "Create draft" / "Open draft"; "Dismiss" is inside "Dismissed";
    "Edit the CV copy" is the draft's button and the inline editor's h2;
    "Delete" is the sheet's confirm and inside "Delete <name>"; "Links",
    "Skills" … are both an editor row's button and its heading; "PDF" is
    the visible text of "Download PDF". At md and up the same addresses
    render today's pages.
