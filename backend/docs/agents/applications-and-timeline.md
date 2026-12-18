# Applications and timeline

Read this before changing applications, closing and reopening, drafts, cycles, the timeline, interview types, stage reports, statistics, biweekly reports, feedback, the agenda or the admin statistics.

## Applications (`/applications`)
| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| POST | `/applications` | Yes | Create application (201) |
| GET | `/applications` | Yes | List all user applications |
| PUT | `/applications/{id}` | Yes | Update application |
| DELETE | `/applications/{id}` | Yes | Delete application (204); its events go with it |
| POST | `/applications/{id}/finalize` | Yes | Close it. No body, `{}` or `null` → 200, idempotent. Optional outcome body → 200. The retired 0.1.4 body (`step_id`, `feedback_id`, …) → 422 GEN-1003, nothing closes |
| POST | `/applications/{id}/reopen` | Yes | Reopen a closed application (200, idempotent) |

**Closed is reversible** (PRD 0008). `finalized_at` set = closed, NULL = open;
`finalized` is `finalized_at is not null`. Closing asks for no step, feedback
or salary: the outcome is an `offer` or `denied` timeline event, and there is
no Offer ⇔ Accepted rule. Writes to a closed application's timeline are
`ApplicationFinalized` (409, "Reopen the application to edit it (it is
currently closed)"); anything on an application archived in a cycle is
`BusinessRuleViolation` (422), checked **first** (`use_cases/applications/
guards.py`: `ensure_mutable` for event writes, `ensure_not_archived` for
finalize/reopen). A closed application swept into a cycle stays closed for
good.

`/finalize` reads its body itself (`_finalize_body`,
`presentation/api/application.py`): no body, an empty body, `null` or `{}`
is the close; any other object is the optional outcome body (R-032),
validated by `FinalizeWithOutcome` (`extra='forbid'`). The applika-cli 0.1.4
body `{step_id, feedback_id, finalize_date, salary_offer?, observation?}`
is therefore a 422 GEN-1003 (`extra_forbidden`) since ADR-0028, and nothing
closes. Its OpenAPI request body is the outcome schema alone.

**R-032, the new optional outcome body** `{outcome?: "offer"|"denied",
event_date?, observation?, salary_amount?, salary_currency?,
salary_period?}` (`presentation/schemas/application.py:
FinalizeWithOutcome`, `use_cases/applications/finalize_application.py:
FinalizeApplicationWithOutcomeUseCase`): 200.
Validated before any I/O, same as the timeline write schema: an invalid
`outcome` is 422; `outcome=offer` requires the salary triad, else 422;
the salary fields are refused when `outcome` is `denied` or absent, else
422; `event_date`/`observation` without an `outcome` are refused too (the
orchestrator's pin — never silently dropped). A body whose fields are all
absent or null is the same idempotent close as no body at all (no outcome
event). With an outcome: 404 if not owned, `BusinessRuleViolation` (422) if
archived, `ApplicationFinalized` (409, "Reopen the application to edit it")
if already closed, then `event_date` defaults to today and is refused in
the future (`validators/application_date.ensure_not_in_future`), then one
`offer`/`denied` timeline event (`interview_type` NULL) and `finalized_at`
are written through one shared session and a single commit
(`TimelineEventRepository.create`'s commit persists both; a failed insert leaves `finalized_at` unwritten). The
offer's `salary_period` is `monthly` or `annually`, same restriction and
same message as the timeline write schema (`hourly` is a 422) —
`timeline_events/rules.OFFER_PERIODS`/`OFFER_PERIOD_INVALID`, enforced in
`FinalizeWithOutcome` and again in `FinalizeApplicationWithOutcomeUseCase`
via `rules.ensure_offer_period_allowed`. `ensure_offer_period_allowed` is called explicitly, on top of
`normalize_event`, by each path that writes an offer. An offer event the
retired 0.1.4 body wrote with `salary_period=hourly` (owner decision (b)'s
convention) cannot be re-submitted unchanged through `PUT /timeline` — the
timeline write schema refuses `hourly` on an offer regardless of how the
event got there.

The `Application` response carries `finalized_at`, `finalized` and
`last_event`, **derived from the timeline** by
`use_cases/applications/read_model.py` (one query for the latest events of
any list, no N+1): `last_event` = the latest event (timeline order,
reversed) as `{id, event_type, interview_type, denied_reason, date}`, or
null. `feedback` and `salary_offer`, read only by
applika-cli, left with it (ADR-0028); an offer's salary is its timeline
event's.

`job_description` (optional, max 50 000 chars) carries the pasted job posting.
On `PUT /applications/{id}` it is the **one** sticky field: omitting the key
keeps the stored text, sending `null` clears it. Every other optional field is
still a full replace and clears when omitted — the PUT contract every client
relies on. `app/presentation/api/application.py`
carries the distinction by dropping the key from the DTO when it is absent from
`payload.model_fields_set`.

## Cycles (`/cycles`)

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| POST | `/cycles` | Yes | `{name}` → 201 `{id, name, created_at, updated_at}`; archives the caller's current (`cycle_id` NULL, drafts excluded) applications and reports into it; 422 CYC-1001 with fewer than 10 current applications |
| GET | `/cycles` | Yes | The caller's own cycles, newest first |
| DELETE | `/cycles/{id}` | Yes | 204; deletes the cycle, its applications with their timeline events, and its reports; 404 CYC-1002 when not found or not owned |

`api/cycle.py`, `use_cases/cycles/`, `CycleRepository`.

## Application drafts (`/applications/drafts`, ADR-0014, web only)

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| POST | `/applications/drafts` | Yes | Create a draft (201); optional `application_date` |
| GET | `/applications/drafts` | Yes | List the caller's own drafts, most recently saved first, `[]` when none |
| GET | `/applications/drafts/{id}` | Yes | Get one own draft (404 otherwise) |
| PUT | `/applications/drafts/{id}` | Yes | Full replace of the draft's data; never touches its CV copy |
| DELETE | `/applications/drafts/{id}` | Yes | Delete it (204); its CV copy is cascade-deleted |
| POST | `/applications/drafts/from-job` | Yes | PRD 0012: `{job_id, base_cv_id?, tailoring?: 'copy' \| 'keywords' = 'copy', application_date?}` → 201 `Draft` filled from the job, dated `application_date` (the caller's local day) or the server's UTC day; 422 `application_date` outside UTC today ± 1; 404 job unknown or off the list, or base CV not own; 409 `"You already have an application for this job"`; 422 `keywords` without a job description |
| POST | `/applications/drafts/{id}/finish` | Yes | Body optional - no body, `{}` or `{application_date}` - → 200 `Application` (same shape `GET /applications` returns); 422 with no CV copy; 422 past `UTC today + 1` |

**Gate (ADR-0018, ADR-0021):** every drafts route needs the `cvs` beta
feature, else the unknown-route 404; `POST /applications/drafts/from-job`
needs `jobs` too. A draft started from a job keeps working without `jobs`.

**`is_draft` and the `NOT_DRAFT` rule.** A draft is a plain `applications` row
with `is_draft = true` (`ApplicationModel.is_draft`, migration `3b78c3cd2a71`
column, mapped by this ticket; `ix_applications_user_id_drafts` mirrored in
`__table_args__` because the test schema is built with `create_all`). It is
the "new application with CV" flow: create the draft with its data, attach a
CV copy through the ordinary `/applications/{id}/cv*` routes (`tailored_cvs/
guards.load_owned_application` passes `include_drafts=True`, the **one**
caller that ever sees a draft through the application repository), then
`finish` it. Finishing needs a CV copy (422 `"Pick a master CV before
finishing"` otherwise), applies `ensure_not_in_future` to the date that will
be used, flips `is_draft` to `false` and leaves `cycle_id` NULL - the row
then behaves like any application created the ordinary way.

**`application_date` is saved with the draft** (R-003, reusing the
existing `applications.application_date` column - no migration).
`DraftInput.application_date` is optional: a POST that omits it defaults to
the server's own day (`ApplicationRepository.create_draft`); a PUT that omits
the key, **or sends it explicit `null`**, keeps the stored value - it never
clears, unlike every other draft field (which is a full replace, same as
`job_description` being the one exception on `PUT /applications/{id}`,
except here *every* absence/`null` of this one field means "leave it alone").
A given value on create or update is refused past `UTC today + 1`
(`ensure_not_in_future`) **before** the draft is even read, so a future date
writes nothing. `Draft`, the response shape, **always** carries
`application_date` - never null. The finish body's own `application_date` is
optional too: given, it wins; absent (no body or `{}`), the draft's own
stored date is used - either way still refused in the future.

`app/domain/repositories/application_filters.NOT_DRAFT` (`ApplicationModel
.is_draft.is_(False)`) is the one condition every other application read
path applies: `ApplicationRepository.get_all_by_user_id`/
`get_by_id_and_user_id` (default; `include_drafts=True` is the one opt-in,
above), `UserStatsRepository._cycle_filter`, `QuinzenalReportRepository
._app_cycle_filter`, `CycleRepository.count_current_applications`/
`archive_current_applications` (a draft is never swept into a new cycle),
`TimelineEventRepository.list_agenda`, and every `ApplicationModel` query in
`AdminRepository` **except** `count_entity_references` - a platform or
company a draft uses still blocks the admin delete, on purpose. A draft id on
any ordinary application route (`PUT`/`DELETE /applications/{id}`, timeline,
finalize, reopen) is a 404, exactly like an
application owned by someone else - a draft has no timeline and is changed
only through the drafts routes above.

## Application Timeline (`/applications/{id}/timeline`)
| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/{id}/timeline` | Yes | Events, ordered `event_date, start_time NULLS FIRST, created_at` |
| POST | `/{id}/timeline` | Yes | Add an event (201) |
| PUT | `/{id}/timeline/{event_id}` | Yes | Replace an event (full body) |
| DELETE | `/{id}/timeline/{event_id}` | Yes | Delete an event (204) |
| PUT | `/{id}/timeline/{event_id}/report` | Yes | Share, change or skip the event's stage report (ADR-0029, `api/stage_reports.py`, `use_cases/stage_reports/put_report.py`) → 200 the caller's own report; allowed on a closed or archived application; the event decides the report's kind; 404 EVT-1001 for a missing or another user's event, admins included; 422 EVT-1013, EVT-1014, EVT-1016 for the content |

A timeline event (`TimelineEventModel`, table `timeline_events`) is
exactly one of `interview`, `offer`, `denied` (ADR-0020). `note` and
`feedback` are refused as an invalid value (422) on create and on edit, and
by `ck_timeline_events_event_type` in the database (mirrored in
`__table_args__`). Release A's revision `f28e3d9705dd` turned every stored
note and feedback into an interview of type `unknown` and kept the original
in `timeline_events.event_type_old`, which no model maps and no code reads;
its switch-over trigger is dropped by `647a047921ec`. Former notes count in
the `unknown` stage, in new reports' `interviews_completed_fortnight` and in
the agenda. `interview_type` (the key of a managed interview type,
ADR-0029: the seven seeds `unknown`, `initial_screening`, `technical`,
`cultural`, `hiring_manager`, `take_home`, `final`, plus any an admin adds)
is set on interviews only and defaults to `unknown`; on any other type it is
a 422; an unknown key, or an archived one newly chosen, is 422 EVT-1014. An offer needs
`salary_amount` (≥ 0, 2-decimal string on the way out), `salary_currency`
and `salary_period` (`monthly` or `annually` for an offer); every other type
refuses all three, so turning an offer into something else drops the salary
in the same PUT. `start_time`/`end_time` come together, end after start;
`timezone` ≤ 100, `observation` ≤ 5000. **`start_time`/`end_time`/`timezone`
are allowed on an interview event only** (R-038/R-039,
`ck_timeline_events_schedule_interview_only`; owner: "if event type is
different from interview, these attributes must be blocked"), same pattern
as `interview_type`: a non-null value on any other type is a 422, an
explicit null or an absent key is always fine. A non-interview event's
response **omits** the three keys entirely (not null — absent,
`TimelineEventOut`'s own `model_serializer`) everywhere an event is
serialized. There is **no** date-order rule against the application date or
the previous event. An application holds **one** `initial_screening`
interview at most: a second one is a `ResourceConflict` 409 (use-case
pre-check, and the partial unique index
`uq_timeline_events_one_initial_screening` turns a race into the same 409).
The rules live in three places on purpose: the request schema (422 before
I/O), `use_cases/timeline_events/rules.py` (so every use case that writes an event obeys them)
and the database CHECKs. Reads are allowed on closed and archived
applications; another user's application or event is a 404.

## Interview types and report stage types (ADR-0029)

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/interview-types` | Yes | Every interview type, archived ones too, in the admins' order; the picker offers the rows with `archived` false (`api/interview_types.py`). Not gated |
| GET | `/report-stage-types` | Yes | The stages a new report may name, with their suggested topics: active rows, in the admins' order, `other` last (`api/stage_reports.py`) |

Admin routes (`api/admin/interview_types.py`, `AdminUserDp`: 403 ADM-1001; not
gated). Rows are addressed by key; an unknown key in the path is 404 GEN-1001.

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/admin/interview-types` | Admin | List |
| POST | `/admin/interview-types` | Admin | Create → 201, the key made from `name_en`; 409 ADM-1019 key taken |
| PUT | `/admin/interview-types/order` | Admin | Reorder → 204; an unknown key 422 EVT-1014 |
| PATCH | `/admin/interview-types/{key}` | Admin | Rename and remap; an unknown or archived report stage type 422 EVT-1014 |
| POST | `/admin/interview-types/{key}/archive`, `/restore` | Admin | Archive or restore; 409 ADM-1021 on `unknown` |
| DELETE | `/admin/interview-types/{key}` | Admin | Delete an unused one → 204; 409 ADM-1020 in use, ADM-1021 system row |
| GET | `/admin/report-stage-types` | Admin | List |
| POST | `/admin/report-stage-types` | Admin | Create with its suggested topics → 201; 409 ADM-1019; 422 ADM-1023 past 12 topics |
| PUT | `/admin/report-stage-types/order` | Admin | Reorder → 204; an unknown key 422 EVT-1014 |
| PATCH | `/admin/report-stage-types/{key}` | Admin | Rename, replace the topics; 422 ADM-1023 |
| POST | `/admin/report-stage-types/{key}/archive`, `/restore` | Admin | Archive or restore; archive is 409 ADM-1022 while an interview type pre-fills the stage type, 409 ADM-1021 on `other` |
| DELETE | `/admin/report-stage-types/{key}` | Admin | Delete an unused one → 204; 409 ADM-1020, ADM-1021 |

## Statistics (`/applications/statistics`)
| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/statistics` | Yes | General statistics |
| GET | `/statistics/steps/conversion_rate` | Yes | `[{event_type, interview_type, total_applications, conversion_rate}]` per stage |
| GET | `/statistics/steps/avarage_days` | Yes | `[{event_type, interview_type, average_days}]` per stage |
| GET | `/statistics/platforms` | Yes | Applications per platform |
| GET | `/statistics/mode` | Yes | Active vs passive split |
| GET | `/statistics/trends` | Yes | Last month daily trends |

Statistics read the timeline. A **stage** is each interview type in the
admins' order, then `offer`, then `denied`; an archived interview type is a
stage only while the user has events of it (`use_cases/user_stats/stages.py`,
ADR-0029). Conversion = distinct applications with at
least one event of the stage over all in-scope applications; average days =
mean of `event_date - application_date` over the stage's events. `offers` and
`denials` in `/statistics` are applications with at least one offer / denied
event, counted independently.

## Biweekly Reports (`/reports`)
| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/reports` | Yes | List all reports |
| GET | `/reports/{day}` | Yes | Get report details |
| POST | `/reports/{day}/submit` | Yes | Submit report (201) |

New reports are computed from the timeline
(`QuinzenalReportRepository.calculate_*_metrics`): `initial_screenings_count`
= distinct applications with an interview of type `initial_screening`
**only** (an `unknown` or any other interview never counts — the owner's
"explicit only"); `interviews_completed_fortnight` = interview events of any
type; `offers_count` = distinct applications with an offer event;
`active_processes_count` = open applications (`finalized_at` NULL) past their
initial screening. A submitted report is a stored row and is **never**
recomputed.

## Reports and webhooks (ADR-0024)
- `/reports*` carry `RequireReportsBadgeDp` (`require_reports_badge`, the ONE dependency for every membership-gated route): `RefreshBadgesUseCase` first (a live access key → no Borderless call; missing → one refresh, ≤ `BORDERLESS_REFRESH_TIMEOUT_SECONDS`), then no live badge → 403 `{detail: "Reports are for Borderless BASE and PSP members", code: "RPT-1001"}` (administrators included); a live badge on a binding Borderless refused (`needs_reconnect`) → 403 `{detail: "Your Borderless sign-in has ended. Sign in again on the applika website to use member features", code: "AUTH-1050"}` (`MembershipLocked`). RPT-1002 is not raised since ADR-0026. Reports are never deleted; they come back when the badge counts again. No beta gate (ADR-0024 §9)
- `ResolveReportWebhooksUseCase` → the URLs of every `report_webhooks` row holding a badge the author holds (`report_webhook_badges`), each address once, oldest first; a webhook holding both is reached by either member; a webhook with no badge receives nothing. `SubmitReportUseCase` saves first, answers 201 whatever the webhooks answer
- `DiscordService.post_report_message(message, webhook_url=None)` posts `{"content", "allowed_mentions": {"parse": []}}`: report and feedback posts carry `@<username>` and mention nobody. Feedback posts to `DISCORD_FEEDBACK_WEBHOOK`

## User Feedback (`/feedbacks`)
| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| POST | `/feedbacks` | Yes | Submit app feedback (201) |

## Agenda (`/users/me/agenda`)
Every **interview** event dated inside the window (`from_date`/`to_date`,
default 30 days either side of today), ordered by date then start time — the
window and order the steps agenda had. Narrowed to interview events only by
R-038/R-039: a non-interview event carries no schedule any more,
so an agenda entry with nothing to show would be pointless. An item is
`{id, step_date, event_type, interview_type, start_time, end_time, timezone,
observation, application_id, company_name, role}` (`schemas/agenda.py`:
`id` is the event id, `step_date` its date).

## Admin statistics

Admin statistics (`/admin/stats*`, `/admin/users*`, admin-only) read the
timeline too: offers/accepted = applications with an offer event,
denials/rejected = with a denied event, open/active = `finalized_at` NULL,
finalized = `finalized_at` set, and activity (30-day active users, the
heatmap) comes from `timeline_events.created_at`.

## Admin report webhooks (`/admin/report-webhooks`, ADR-0024)

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/admin/report-webhooks` | Admin | `[{id, label, badges: ('borderless_base' \| 'borderless_psp')[], webhook_url_masked, created_at, updated_at}]` (`badges` `[]` for a carried-over row) |
| POST | `/admin/report-webhooks` | Admin | `{webhook_url, badges: [1..2 distinct], label?}` → 201; 409 "This webhook is already configured"; 422 |
| PATCH | `/admin/report-webhooks/{id}` | Admin | Partial; `badges` replaces the set, non-empty and distinct, never null; blank `webhook_url` keeps it; `label: null` clears → 200; 404 "Report webhook not found" |
| DELETE | `/admin/report-webhooks/{id}` | Admin | 204; 404 |

Tables `report_webhooks` (`ReportWebhookModel`, carried over from `discord_report_webhooks` with no badge by `d9e0b46dd7e1`, topped up by `4d3bbb20127f`; the source is now `discord_report_webhooks_old`) and `report_webhook_badges` (`ReportWebhookBadgeModel`, PK `(report_webhook_id, badge)`, CASCADE; revision `b86d7ee66d94`). The repository writes a webhook and its badges in one commit. A badge accepts `borderless_base`/`borderless_psp` or `BASE`/`PSP`, any case; an empty list is 422 "Choose at least one badge: BASE or PSP", a repeat 422 "Each badge can be chosen once", anything else 422 "Badge must be BASE or PSP". Only `webhook_url_masked` is ever returned (`validators/report_webhook.mask`), logs name the id, and the router's `NoInputEchoRoute` (`app/presentation/no_input_echo.py`, also on `/auth/borderless/*`) strips `input` from every 422, so the URL is never echoed. `/admin/discord-webhooks*` answer 404.
