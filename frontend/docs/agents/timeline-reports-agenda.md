# Timeline, stage reports and agenda

Read this before changing an application's timeline, closing or reopening an application, the stage reports, or the agenda.

## Application Timeline (`src/components/timeline/`)

The components, a service layer, hooks and `lib/timeline-view.ts`;
`interview_type` and the R-030/R-032 behaviour below sit on top of that base.
When porting from a NAMED source into this area, port it WHOLE (a
prose-subset port cost a 40% deviation on a prior feature) and extend it,
rather than reimplementing from scratch.

- **Vocabulary.** `timeline-types.ts` is the single vocabulary: the hardcoded
  3-value `event_type` (`interview | offer | denied`, NOT a DB catalog — R-021
  removed the old step/feedback definition catalogs entirely; PRD 0015 /
  ADR 0020 removed `note` and `feedback`: the API refuses them with 422 and
  stored ones read as interviews of type unknown), `interview_type`, the key
  of an admin-managed interview type (ADR-0029; `INTERVIEW_TYPES` keeps only
  the seven seeded keys as constants: `unknown`, the default, and
  `initial_screening`, one per application), the 20 `SALARY_CURRENCIES` and the 3 `SALARY_PERIODS` (`hourly | monthly |
annually` — an OFFER's own period is further restricted to `monthly |
annually`; `hourly` survives only on a legacy offer migrated from a step or
  written by an old CLI). `timeline-options.ts` carries the presentation
  config (`EVENT_TYPE_CONFIG`, `interviewTypeOptions()`, `CURRENCY_OPTIONS`,
  `SALARY_PERIOD_OPTIONS`) and `timelineStages()` — the dashboard/API stages
  (each active managed interview type in the admins' order, an archived one
  only while the user has data in it, then offer, then denied) plus
  `stageLabel()` / `stageShortLabel()`.
- **Managed interview types (ADR-0029).** Names come from
  `GET /interview-types` wherever a type is named, the seven seeds included:
  the picker, the timeline, the agenda, the chart axes (`stageShortLabel`)
  and the phone titles (`stageTitle` wraps the name in
  `phone.stageTitle.interviewNamed`: "{name} interview" /
  "Entrevista: {name}"; `unknown` is "Interview"), so an admin's rename
  reaches every surface. `timeline.interviewType.*` is only the fallback
  for a seed key with no row yet, the name the row is seeded with, so no
  text changes when the catalog lands. `useInterviewTypes()`
  (`hooks/use-interview-types.ts`, `staleTime: 0`) is mounted by
  `AgendaNotificationsProvider` on every signed-in page and by
  `TimelineEventForm` (so an admin's change reaches the picker at once); each
  answer fills the catalog in `lib/interview-type-label.ts`, which
  module-level code reads like `word()` (`interviewTypeName`,
  `stageLabel`, `stageShortLabel`, `stageTitle`, `stagePill`). A
  component that shows a name calls `useInterviewTypeCatalog()` (no query
  client needed) so it re-renders when the catalog changes. The picker offers
  the active types only, plus the type the edited event holds as saved
  (`current`, marked "Archived" when its row is), even after the user picks
  another. Tests start with the seven seeded rows in the catalog
  (`src/test/setup.ts`, `src/test/interview-types.ts`); a test that needs an
  admin-created type calls `setInterviewTypeCatalog`.
- **AC9 (R-031): one source of the 20 currencies and the 3 periods.**
  `src/services/types/users.ts`'s `SalaryPeriodValues`/`SalaryCurrencyValues`
  and `src/options.ts`'s `CURRENCY`/`SALARY_PERIOD` are DERIVED from
  `timeline-options.ts`/`timeline-types.ts`, not redefined — every currency or
  period list in the app (profile, application create/edit, the timeline
  offer form and its close mode) is therefore the same 20/3 list, and
  the stale `"annual"` (vs. the API's `"annually"`) cannot resurface on the
  web. Never hand-roll a second currency or period list.
- **Data layer.** `src/services/types/timeline.ts` is the wire DTO
  (`TimelineEvent`, `CreateTimelineEventPayload` — a discriminated union on
  `event_type` so `interview_type` only ever rides with `interview` and the
  salary trio only with `offer`). `src/lib/timeline-view.ts` maps the DTO to
  `TimelineEventView` (camelCase) and sorts newest-first — components never
  see the raw DTO. `src/hooks/use-timeline.ts` (+ the create/update/delete
  mutation hooks) own the `["timeline","list",applicationId]` query key.
  The web must never call `/applications/{id}/steps*` or
  `/admin/{step,feedback}-definitions*` (all 404 since ADR-0028).
- **`TimelineSection`** (mounted directly inside `application-item.tsx`'s
  expanded area, not passed in as `children`) owns the add/edit dialog and the
  delete confirmation, and derives read-only from TWO signals:
  `application.finalized_at != null` (closed) OR
  `useCycleContext().isViewingPastCycle` (archived) — the same
  `isViewingPastCycle` convention the tailored-CV page already uses, since
  applika's `Application` carries no per-row `cycle_id` on the wire.
- **R-030 (at most one initial-screening interview).** `TimelineEventForm`
  takes `otherEvents` (every event but the one being edited) and disables
  `initial_screening` in `InterviewTypeSelect` — disabled, not hidden, with
  `TIMELINE_COPY.initialScreeningTaken` under the trigger — whenever another event is
  already `interview`/`initial_screening`. The API 409s the same rule
  server-side; its detail reaches the user through the mutation's toast
  (`getApiError`).
- **A new event opens as an interview of type unknown (PRD 0015).**
  `emptyTimelineEventValues()` seeds `event_type: "interview"` and
  `interview_type: "unknown"`; `EventTypeSelector` shows the three types in
  one row at every width (`grid-cols-3`, the close dialog's shape too).
- **The interview type select needs an explicit default.** Its trigger DISPLAYS
  "Unknown" the moment `event_type` becomes `interview` (a presentational
  fallback in `InterviewTypeSelect`), but nothing writes that back into
  react-hook-form state until the user touches the control — `TimelineEventForm`
  has a small `useEffect` that seeds `interview_type` to `DEFAULT_INTERVIEW_TYPE`
  the moment the branch becomes active, precisely so a save with the select left
  untouched still validates instead of failing silently on a blank value. Keep
  this if you touch the form; deleting it reintroduces that bug invisibly (the
  select LOOKS fine, the save just fails).
- **Legacy hourly offers (R-031 WATCH).** `SalaryPeriodToggle` shows NOTHING
  selected when the loaded value is `hourly` (its own zod branch only accepts
  `monthly | annually`), and the edit form renders `TIMELINE_COPY.legacyHourlyOffer`
  under it — the user must actively repick a period before the edit can save.
  Never default a legacy hourly offer to monthly/annually silently.
- **Closing is the event dialog in close mode (PRD 0016).** The owner: "Just
  one component for both uses". The row's flag opens
  `TimelineEventForm purpose="close"` (mounted by `applications-page.tsx`
  under its `"finalize"` action) — there is no separate close dialog and no
  close `alertdialog`. Close mode is a `dialog` named "Close application"
  (`TimelineEventDialog mode="close"`), offering `CLOSE_TYPE_OPTIONS` — None,
  Offer, Denied, never Interview — with the picked choice explained under
  the chips (`EventTypeSelector showHint`, `FINALIZE_OUTCOME_COPY`, wired as
  the group's description). It opens on None (`emptyCloseValues()` on every
  open), shows no checkbox and always closes. None shows no other field (the
  form passes `null` for the date and notes slots; the zod `none` branch
  validates nothing, so a stale note never blocks it) and sends a bodyless
  `POST /applications/{id}/finalize`. Offer/Denied show exactly Add event's
  fields and send the outcome body (`toFinalizeOutcomePayload`): the server
  writes the event and closes in one commit, so both happen or neither does.
  A save that closes caps the date at today (`DatePickerInput maxDate` plus
  the schema's "Pick today or an earlier date to close the application",
  keyed on Offer/Denied + `close_application`, which is `true` in close mode,
  `true` on every Add event open (the box below) and `false` for Edit event).
  Toasts: "Application closed";
  `getApiError` (fallback "Could not close it", the dialog stays open — a 409
  reopen message reaches the user this way); "Please fix the highlighted
  fields before closing". The description always contains the word
  "reversible" (`APPLICATION_CLOSE_COPY.reversible`) beside a muted `RotateCcw`,
  because `useReopenApplication` makes the promise real.
  `useFinalizeApplication` takes an OPTIONAL payload
  (`{applicationId, payload?}`) and invalidates `["applications"]`,
  `["statistics"]` and that application's timeline key (an outcome lands as
  a new event).
- **Add event closes with an Offer or Denied unless the box is unticked
  (PRD 0016).** The owner: "i want a checkbox - that is checked by default -
  this checkbox tells that opon creation this this event type, the job
  application will be closed automatically, the user can uncheck this
  checkbox to keep the application open". In create mode only, an Offer or
  Denied renders the `close_application` `FormField` with `ui/checkbox.tsx`
  FIRST in the dialog's footer, before Cancel: label "Close the application",
  `FormDescription` "You can reopen it later." (no `FormMessage`; a date
  error stays on the date field). `basis-full` below `sm` puts it on its own
  row above Cancel and "Add event"; `sm:basis-auto sm:mr-auto` keeps it left
  on the same row from `sm`. Because the footer sits OUTSIDE the `<form>`,
  `<Form {...form}>` wraps the whole `TimelineEventDialog`, not just the
  form — keep it lifted, or the footer `FormField` loses its context.
  `emptyTimelineEventValues()` seeds `close_application: true` and the
  open-effect's `form.reset` re-ticks it on every open; the field is
  UNMOUNTED for Interview but RHF keeps its value (no `shouldUnregister`), so
  Offer, untick, Interview, Offer shows it still unticked. Ticked, the save
  is ONE `POST /applications/{id}/finalize` with `toFinalizeOutcomePayload`
  — never a create then a finalize — toasting "Application closed" (an error
  toasts `getApiError` and the dialog stays open); unticked, or an Interview,
  it is `POST /applications/{id}/timeline` as before ("Event added"). Ticked
  also caps the date at today (`maxDate` + the closing message), and
  unticking lifts the cap. The submit stays "Add event"; `isSaving` (create,
  update or finalize) disables the box too. Edit event never shows the box
  and never finalizes (`timelineEventToFormValues` sets `false`, and the
  submit and `maxDate` both check `mode === "create"`). Tests toggle it by
  `getByRole("checkbox", { name: "Close the application" })`; Playwright's
  `.uncheck()` works on the Radix checkbox. Any e2e that adds an Offer or
  Denied to an application that must stay open unticks it first.
- **Closed application UI.** `application.finalized_at` (not the `finalized`
  boolean) is the source of truth for "closed" everywhere (PRD 0008, ADR 0012):
  both fields are set together server-side, but every read-only derivation on
  the web keys on `finalized_at != null`. `ApplicationStatusPill`
  (`application-status-pill.tsx`; a row's "Closed" pill, keyed on
  `finalized_at`) and `ApplicationReopenButton` (accessible name composed as `` `Reopen
${role} at ${company}` ``, WCAG 2.5.3) live in `src/components/applications/`.
  A closed row hides Add/Edit/Close entirely — not merely disables them — and
  shows Reopen instead; the CV link always stays (a closed application's CV
  copy is still readable, mirroring the [tailored-CV read-only pattern](tailored-cvs.md)).
- **Dashboard + agenda read from `timelineStages`/`stageLabel`, never
  `step_name`/`step_color`.** Both statistics endpoints answer in
  `timelineStages()` order (above); `step-conversion-chart.tsx` and
  `avg-days-per-step-chart.tsx` map every stage of `timelineStages(rows)` to a row (defaulting to 0 when
  the API omits one, never a missing bar) rather than rendering only the rows
  the API happens to send. The agenda item's `step_name`/`step_color` are now
  nullable, legacy, reverse-mapped fields the web no longer reads; the agenda
  page, the agenda dropdown, agenda notifications and `lib/calendar.ts`'s ICS
  generation all label from `stageLabel(event_type, interview_type)` instead.
  `.ics` export lives only on the agenda page
  (`genAgendaStepIcsFile`). Porting it to the timeline form is an open owner
  call, not an oversight.
- **On a phone (PRD 0021).** The Application screen
  (`/applications?focus=<id>` below md) and Today's "Needs your attention"
  mount this module's `TimelineEventForm` through
  `components/phone/phone-timeline-dialog.tsx`: "Log update" is Add event
  (it reads the application's events for R-030), "Close it" / "Close" is
  close mode. A closed application (`finalized_at`) shows Reopen only
  (`useReopenApplication`), an archived cycle nothing to write. The history
  reads the timeline itself (`lib/application-history.ts`): a future event
  is "scheduled", a past interview followed by a later event "passed",
  anything else past "done"; the stage reached is the furthest of the
  events (`reachedStage`).
- **jsdom polyfills for Radix in `src/test/setup.ts`.** `hasPointerCapture` /
  `setPointerCapture` / `releasePointerCapture` / `scrollIntoView` and a
  `ResizeObserver` stub were added here — jsdom implements none of
  them, and Radix `Select`/`RadioGroup` (the interview type select, the event
  type selector and its close-mode chips, the salary period toggle) reach
  for all of them when opening or measuring. Any future test that opens a
  Radix `Select` needs nothing extra; these are global.
- **The event dialog is `max-w-3xl`, top-anchored, only its body
  scrolls.** `timeline-event-dialog.tsx`'s `DialogContent` is
  `top-4 translate-y-0 … sm:top-[8dvh] sm:max-h-[84dvh] sm:max-w-3xl` with
  `flex flex-col gap-0 p-0`; the header and footer are fixed `px-6` bands and
  only the middle `overflow-y-auto` div scrolls. Picking an event type grows
  or shrinks the form (schedule group, offer salary group, denied-reason box)
  without moving the footer's submit button off screen. Any other dialog whose
  body can grow tall should copy this shape rather than centring + `max-h` on
  the whole `DialogContent`.
- **A type-specific field group is UNMOUNTED, never CSS-hidden, and its
  payload is nulled or omitted from the wire side, not just left
  unfilled.** The interview-only schedule
  (start/end/`TimezoneSelect`) and the denied-only `DeniedReasonSelect`
  follow the same shape as the offer salary group before them:
  `TimelineEventFormFields` takes an
  `isInterview`/`isDenied`/`isOffer` flag and render the group or `null`, so a
  value the user typed before switching types never sits in an invisible
  control. **A non-interview event never sends a schedule, on CREATE or
  EDIT, whatever was stored.** `toTimelineEventPayload` takes only
  the form values — no `original`/stored-event argument any more — and reads
  the CURRENT `event_type`: for `interview` it sends `start_time`/`end_time`/
  `timezone` (nulling `timezone` whenever `start_time` is blank, because
  `TimezoneSelect` cannot be cleared and always holds a real zone); for every
  other type it OMITS the three keys from the payload ENTIRELY — not `null`,
  ABSENT — even when editing an event that already carries a legacy stored
  schedule. `toFinalizeOutcomePayload` is unaffected: it never had a
  stored-schedule case.
- **The response mirrors the rule: `start_time`/`end_time`/`timezone` are
  ABSENT (not `null`) on a non-interview `TimelineEvent`, never REQUIRED
  fields.** `services/types/timeline.ts`'s `TimelineEvent` marks
  all three optional (`?:`); `toHourMinute` in `lib/timeline-view.ts` passes
  `undefined` through unchanged rather than crashing or coercing it to
  `null`, and `timelineEventToFormValues`'s `event.startTime ?? ""` /
  `event.timezone || browserTimeZone()` already tolerate a missing key the
  same way they tolerate `null`. Nothing may crash or render the string
  `"undefined"` when the keys are absent — see
  `timeline-event-card.test.tsx` and `lib/timeline-view.test.ts`.
- **A card shows the zone READABLE, exactly like
  `TimezoneSelect`.** `formatTimeRange` (`timeline-format.ts`) renders the zone
  through `timeZoneLabel` from `timezone-options.ts` — the SAME formatter the
  select's trigger and options use (underscores as spaces, e.g.
  `America/Sao Paulo`) — never the raw IANA id and never a second
  implementation of the same substitution. The STORED and SENT value is
  always the raw id (`America/Sao_Paulo`); only the on-screen label is
  reformatted.
- **`TimezoneSelect` (`timezone-select.tsx`) and `timezone-options.ts`**
  are the pattern for any future searchable single-choice
  combobox: a `Popover` + `Command` over `Intl.supportedValuesOf("timeZone")`
  (`UTC` force-included), grouped by region via `groupTimeZones`, with a
  stored value the browser does not list shown FIRST in its own `"Selected"`
  group — never dropped. It is not clearable (a schedule with no zone is the
  times left blank, not an empty zone). `browserTimeZone()` — wrapping
  `Intl.DateTimeFormat().resolvedOptions().timeZone` in a try/catch —
  pre-fills a new event; the stored value always wins on edit
  (`timelineEventToFormValues`), falling back to `browserTimeZone()` only when
  nothing is stored. `timeZoneFilter` is a literal case-insensitive substring
  match (id + offset), never cmdk's fuzzy default — fuzzy would match `"zzzz"`
  into `Brazzaville`.
- **`DeniedReasonSelect`/`DeniedReasonBadge`** are the
  `denied_reason` counterpart of `InterviewTypeSelect`/`InterviewTypeBadge`:
  a plain Radix `Select` (not a combobox — only 10 fixed values), grouped
  Unknown | the 8 named reasons | Other, defaulting to `unknown`
  (`DEFAULT_DENIED_REASON`) via the same "seed on the effect that flips
  `isDenied`" pattern `interview_type` already used. The card badge reads
  `null`/absent as `unknown` and carries a `sr-only` `"Reason: "` prefix —
  assert on `/reason:\s*<label>/i`, never an exact string, the same convention
  `InterviewTypeBadge` already set.

## Stage reports (`src/components/stage-report/`, ADR-0029, PRD 0024)

Every user's since ADR-0033 (the `interview_reports` flag is gone); the API
is the rule (it refuses an update with 409 EVT-1017 while the last stage has
no answer), the web only asks first.

- **`LogUpdateFlow`** wraps `TimelineEventForm` wherever an update is logged
  or an application closed: `TimelineSection` (desktop), the list's close
  (`applications-page.tsx`) and `PhoneTimelineDialog` (Application and
  Today). `useLogUpdateFlow` runs: the last stage's report when it is due
  (`dueStage`: the timeline's last event in the API's order, status
  `pending` or `not_yet`), then the form, then the new event's own report
  (a created event the API answers `pending`; after a close with an
  outcome, the timeline is read again and the newest offer or denial is
  reported). Dismissing step 1 cancels the update; each report saves on
  its own button.
- **`TimelineEventForm`** takes `reportStep` (set by the flow only) to ask
  "Has it happened?" on an interview (`occurred`, required when adding via
  `occurred_required` in the zod values)
  and to show the step eyebrow; `onSaved` tells the flow what a save did.
- **`ReportSheet`** is one body at both widths: `PhoneSheetFrame` below md,
  a 600px `Dialog` without a close button at md and up. It looks required
  (marks, `aria-disabled` share button, a `role="status"` hint naming what
  is missing, outcomes included) and the "Skip this report" box after the
  notes turns the button into "Continue". `RequiredMark announce` adds an
  sr-only "(required)" to the label of a group of buttons (a native control
  carries `aria-required` instead). Until the user picks a stage, the stage
  follows the pre-fill (`initialStage`), so a catalog that lands late still
  pre-fills it; a report filed under an archived stage shows that stage as
  a chip before Other, named from the report (`stageRows`). Its controls
  are Tailwind on the app's tokens (`report-ui.ts`), 44px tall below md.
  `onAnswered` given, the caller moves on; absent, the sheet closes. Esc or
  the scrim answer nothing; no sheet in the app follows a swipe.
- **Statuses** (`ReportStageActions`, `ReportStatusPill`) ride on the
  timeline card's `report` slot (`TimelinePanel renderReport`, kept on a
  closed or archived application) and on the phone history rows; "Add
  report", "Report it after all" and "View or edit your report" open the
  sheet in its `later` context.
- **E2E**: every seeded user gets the flow; `e2e/support/reports.ts` has
  `answerHappened` and `skipReport` for specs about something else.

## Agenda (`src/components/agenda/`, `app/(protected)/agenda/agenda-page.tsx`)

Rewritten after [`applika/docs/refs/agenda-rework.png`](../../../docs/refs/agenda-rework.png): Upcoming | Past tabs (Upcoming
always selected on open), date groups, rich cards, a toolbar search + stage
filter with tab counts. `GET /users/me/agenda` is UNCHANGED — same ±30-day
window, same `AgendaStep` fields (R-014/R-012).

- **`agenda-view.ts` is pure — no React, no I/O — and every zone computation
  goes through ONE Intl-based primitive, `zonedTimeToUtc`/`timeZoneOffsetMs`.**
  `parseTime`, `convertToLocalTime`, `getDisplayTime` and `isStepPast` were
  moved here from the old page component, but `isStepPast`/`convertToLocalTime`
  were REWRITTEN on top of `Intl.DateTimeFormat` with an explicit `timeZone`
  rather than `Date#toLocaleString()`/`Date#getHours()` with none: the old pair
  silently reads the PROCESS's own `TZ`, which made both the "today" boundary
  and the converted HH:mm depend on the machine running the test — real under
  a developer's local zone, wrong the moment CI (UTC) or any other zone runs
  it. `now`/`localTz` are INJECTABLE parameters on top of that fix, so a test
  pins both the clock AND the zone rather than relying on the process's
  ambient ones. Verify a change here against more than one zone:
  `TZ=UTC pnpm vitest run src/components/agenda` and `TZ=Asia/Tokyo …` must
  both stay green.
  `splitAgenda(items, now, localTz)` returns `{upcoming, past}`: Upcoming is
  not-yet-started, soonest first; Past is already-started, most recent first.
  An untimed step (no `start_time`) stays Upcoming until its calendar day is
  over (R-005) — it is never "past" on its own date. Within one tab, cards are
  ordered by `step_date` FIRST (so a group's cards never interleave with
  another date's) and by each step's own real START INSTANT second — never by
  comparing the raw `HH:mm` strings, which gets a same-day, cross-timezone
  pair backwards (a 10:00 New York card is later in real time than a 10:30
  São Paulo one). `groupByDate(items)` groups an ALREADY-ordered list by
  `step_date`, preserving order both across and within groups (R-006).
  `filterAgenda(items, {search, interviewType})` is case-insensitive substring
  on `company_name` OR `role` SEPARATELY (R-009) — never concatenated, or a
  search matching one word from each field would wrongly match neither — plus
  an exact `interview_type` match (R-010), `"all"` or omitted keeping
  everything. **`agenda-page.tsx` runs `filterAgenda` BEFORE
  `splitAgenda`/`groupByDate`**, so both tabs' counts and contents already
  reflect the search and the stage filter — never filter after splitting, or a
  match in one tab could still show the other tab's stale, unfiltered count.
- **The card anatomy is `AgendaItemCard`** (`components/agenda/agenda-item-card.tsx`,
  ui-designer-delivered): a left time column (bold start, muted end, or "All
  day" when `displayTime` is `null`), an `IconTile` company tile, company +
  role, a meta row (date, time range + "(converted)", readable timezone via
  `timeZoneLabel`), a stage pill (`EVENT_TYPE_CONFIG[type].badgeClass` + dot +
  `stageLabel`), an alert button, a calendar button and a `CollapsibleTrigger`
  chevron, then a nested note row (`FileText` + the trimmed `observation` or
  "No notes" + an `ExternalLink` to `/applications?focus=<application_id>`).
  `AgendaDateGroup` wraps a date's cards with a header bar
  (`formatAgendaDate` + `agendaGroupCountLabel`). Both components are
  presentational: the PAGE wires `onDownloadCalendar` (`genAgendaStepIcsFile`
  - a `"Calendar event downloaded"` toast) and the `alert` prop. The
    chevron's `CollapsibleContent` reveals `AgendaCardTimeline`
    (`components/agenda/agenda-card-timeline.tsx`, ui-designer-delivered,
    R-012) — loaded on open, read-only (no `renderActions`, no
    actions menu, ever). `agenda-page.tsx` wires it as a small child,
    `AgendaCardTimelineBody`, passed as `AgendaItemCard`'s `children`: it
    calls `useTimeline(step.application_id)` unconditionally, and it is
    Radix `CollapsibleContent` unmounting while closed (`ui/collapsible.tsx`,
    no `forceMount`) that makes the fetch happen only once the card opens —
    no `open` state is lifted into the page for this. Reopening a card shows
    the CACHED result immediately (TanStack Query's 5-minute stale time), no
    skeleton flash.
- **The sound alert button is Upcoming-only, and only with a `start_time`
  (R-013, AC11).** `agenda-page.tsx` passes `alert` to `AgendaItemCard` ONLY
  from the Upcoming panel AND only when the step has a `start_time` —
  `undefined` on every Past card and on an untimed Upcoming card, which hides
  the button entirely rather than disabling it.
  `useAgendaNotifications().isEnabled`/`toggle` are unchanged (still
  `localStorage`-backed, still firing at 30/15/5 minutes before).
- **The hyphenated stage label is R-027; the calendar UID is R-008, and the
  two never merge.** `stageLabel()` (`timeline/timeline-options.ts`) now joins
  with `" - "` (`"Interview - Initial screening"`), not `"·"` — every reader
  (the agenda pill, the header `agenda-dropdown`, agenda sound-alert
  notifications, dashboard chart tooltips, `TimelineEventActionsMenu`'s
  accessible name, and the calendar file's SUMMARY/file name) gets the hyphen
  for free since they all call this one function. **The calendar event's
  IDENTITY does not follow it.** `lib/calendar.ts` has a local, UNEXPORTED
  `legacyStageLabel()` — a byte-for-byte copy of the OLD `"·"`-joined
  logic — used ONLY in the ICS `UID:` line, so re-downloading and
  re-importing the same event still updates the same calendar entry instead
  of creating a duplicate. Every other line in the file (`SUMMARY`, the
  downloaded file's name) calls the real `stageLabel()`. `calendar.test.ts`
  pins both halves independently and is written to fail if either is
  reverted onto the other.
- **Empty and error states (R-015, AC13).** Three distinct messages, never
  conflated: "No upcoming interviews" / "No past interviews in the last 30
  days" (the tab is genuinely empty, before any filter — each with a "Go to
  Applications" action) vs. "No interviews match your search" (the tab had
  items before `filterAgenda` ran, shown with no action). A load error
  renders `getApiError(error)` verbatim inside `role="alert"`, with the tabs
  themselves showing no counts (`countsReady` is `false` while `isLoading` or
  `isError`) rather than a stale or fabricated number.
- **Tab state is never in the URL.** `Tabs defaultValue="upcoming"` means a
  fresh page load — including a hard refresh — always opens on Upcoming,
  which is the owner's explicit ask ("upcoming first and active by default").
- **Below md the page is the Schedule board** (`AgendaPage` returns
  `screens/agenda-screen.tsx` `AgendaScreen`; the desktop body is
  `AgendaDesktopPage`, unchanged). It reuses this module's primitives:
  `agenda-view.ts` now also exports `agendaStartInstant(step, localTz)` (a
  timed step's start in its own zone, an untimed one's local midnight),
  `calendarDayIn` and `getUserTimezone`; `isStepPast` decides "Done" and
  the bell (timed upcoming only), `getDisplayTime` the local times. The
  window is the shown week plus 60 days (`useAgenda({from_date, to_date})`,
  so the phone's request differs from the desktop's ±30 days default).
