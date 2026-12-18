# Jobs and the background worker

Read this before changing the job board, saved job searches, drafts from a job, job sources, the scrapers or the taskiq worker.

## Running the worker
```bash
# The worker (consumes the `applika:tasks` queue) and the single scheduler
# (enqueues `ingest_jobs` on JOBS_INGEST_CRON); both need REDIS_URL/DATABASE_URL
uv run taskiq worker app.worker.broker:broker app.worker.tasks
uv run taskiq scheduler app.worker.broker:scheduler app.worker.tasks

# In the dev compose stack: `worker` and `scheduler` services
docker compose logs -f worker
```

## Background worker (ADR-0016)

Job collection and fit recompute run in a **taskiq** worker, a delivery layer
of its own (`app/worker/`, next to `app/presentation/`), never in the API
process. The API only produces tasks.

- **Broker** (`app/worker/broker.py`): `ListQueueBroker` on
  `TASKIQ_BROKER_URL` (unset → `REDIS_URL`), queue `applika:tasks`, **no
  result backend** - a run's outcome lives in `job_sources.last_run_*`.
  `socket_timeout=None` is deliberate: redis-py 8 reads with a 5-second
  default and the worker's `BRPOP` would die every 5 seconds; connecting is
  bounded (2 s). `TaskiqScheduler` + `LabelScheduleSource` reads the tasks'
  `schedule` labels; run **exactly one** scheduler. Under
  `ENVIRONMENT=TEST` the broker is `InMemoryBroker(await_inplace=True)`, so
  `.kiq()` runs the task inline in a test.
- **Tasks** (`app/worker/tasks.py`, thin): `ingest_jobs` on
  `JOBS_INGEST_CRON` (default hourly, UTC) takes the lock
  `applika:jobs:ingest:lock` with `SET NX EX JOBS_INGEST_LOCK_SECONDS` on the
  API's own `REDIS_URL` Redis; held → logs and returns (R-009); released in
  `finally` by a compare-and-delete, so a run that outlived its lock never
  frees the next run's. `recompute_fit(base_cv_id)`. Each task opens its own
  session (`AsyncLocalSession`) - never a request's.
- **Port**: `JobQueue` (`app/application/services/job_queue.py`:
  `enqueue_ingest`, `enqueue_recompute_fit`, `ingest_running`) bound by
  `TaskiqJobQueue` (`app/worker/queue.py`, every call under a 2-second
  timeout, raises on failure). `JobQueueDp` in `dependencies.py`;
  `tests/conftest.py` overrides it with `FakeJobQueue` (the `job_queue`
  fixture) for `async_client`/`admin_client`.
- **Lifespan** (`app/main.py`): starts/stops the broker client
  (`start_client`/`stop_client`); a failure is a WARNING, **never** a failed
  boot. Redis down = runs and recomputes pause, the API keeps serving.
- **What a run does** (`use_cases/jobs/ingest_jobs.py`): for each enabled
  source that has a scraper, fetch the last `JOBS_LOOKBACK_DAYS` (undated
  postings too), upsert on `(source_id, external_id)` (new → insert;
  same `content_hash` → only `last_seen_at`; changed → every field, fresh
  `keywords`, `is_active` back on; fields cut to their columns; `keywords`
  are part of the hash, so a matcher change refreshes every posting), and
  record `last_run_at`/`status` (`ok`|`failed`|`blocked`)/`found`/`saved`
  (= inserted + changed)/`error` (the scraper's own fixed text, or
  `Unexpected error: <Type>` - never a stack or a message that could quote
  a secret). One source failing never stops the other. Then postings past
  `coalesce(posted_at, first_seen_at) + JOBS_RETENTION_DAYS` get
  `is_active=false` (rows kept, R-007) and lose their fit rows, and
  `RecomputeFitUseCase` scores new/changed jobs × every master CV, then every
  stale CV (`coalesce(updated_at, created_at)` past its newest
  `computed_at`, or no row) × every listed job. The stale list is read
  **before** the new jobs are scored - scoring them stamps every CV's
  `computed_at`, which would hide an edit whose enqueue was lost. `score_fit(...)` `None` → no
  row. The worker writes jobs, sources and fit scores only - nothing under
  `app/worker/` or `use_cases/jobs/` imports an application, CV copy or
  saved search repository (a test greps for it).
- **Master CV save** (`api/base_cv.py`): POST and PATCH call
  `request_fit_recompute` after the write - a queue failure is a WARNING,
  the answer is unchanged; DELETE queues nothing (FK CASCADE removes the
  fit rows).
- **Scrapers** (`app/application/services/job_ingestion/scrapers/`, ports of
  Ían Muliterno's, commits carry his `Co-authored-by`): `himalayas`
  (`cloudscraper` behind the one typed wrapper `cloudscraper_get`, paging
  in `anyio.to_thread`, 50 pages × 20 - about seven hours of Himalayas
  postings, a WARNING when the budget runs out), `remoteok` (`httpx`), each
  with `JOBS_SCRAPER_TIMEOUT_SECONDS`; a Cloudflare challenge, 403 or 429 is
  `SourceBlocked`, anything else `SourceFailed`. HTML descriptions go
  through the stdlib `HTMLParser` to plain text (script/style dropped).
  `fixture` serves every source code from `JOBS_FIXTURE_PATH`
  (`tests/fixtures/jobs/postings.json`, `posted_days_ago` dates relative to
  today's midnight UTC) and is **refused in PROD** by `Settings`.
  `registry.build_registry` builds them from `JOBS_SCRAPERS`.
- **Deploy** and the worker's environment: [operations.md](operations.md#deploy)
  and [operations.md](operations.md#environment-variables).

## Jobs (`/jobs`, PRD 0012, web only)

**Gate:** the whole router needs the `jobs` beta feature, else
every route is the unknown-route 404. The fit also needs `cvs` (ADR-0021):
without it `GET /jobs` sends `best_fit: null` on every item, `min_fit`
matches no job (`items: []`, `total: 0`) and `sort=fit` is `newest`; `GET
/jobs/{id}` sends `fits: []`, `best_fit: null` and reads no master CV. The
`application` mark and everything else are unchanged.

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/jobs` | Yes | `?search&source&tags&min_fit&posted_within_days&sort=newest\|fit&include_dismissed&page&per_page=1..100 (25)` → `{items: JobSummary[], total, page, per_page, total_pages}` |
| GET | `/jobs/{id}` | Yes | `JobDetail` = summary + `description_text`, `company_url`, `fits[]`; 404 unknown, or off the list unless the caller has an application from it |
| PUT | `/jobs/{id}/dismissal` | Yes | Dismiss for the caller (204, idempotent); unknown 404 |
| DELETE | `/jobs/{id}/dismissal` | Yes | Restore (204, idempotent); unknown 404 |

`JobSummary` is `{id, source {code, name}, title, company_name, location_text,
employment_type, salary_text, tags, posted_at, job_url, is_active, best_fit
{base_cv_id, score} | null, dismissed, application {id, is_draft} | null}`.
Every per-user part is the **caller's own**, admins included (ADR-0004, no
admin bypass): `best_fit` is the caller's highest `job_fit_scores` row (ties:
lowest master CV id), `dismissed` the caller's `job_dismissals` row,
`application` the caller's application with this `job_id` in any state (draft,
open, closed, archived - "Draft" vs "Applied"). The list shows active jobs
only (`JobRepository.list_for_user`): `search` is `ILIKE` on title, company
and description with `%`/`_` escaped; `tags` needs every chosen tag
(`tags @> :tags`, exact case); `min_fit` drops a job with no fit;
`posted_within_days` (1..15) and `newest` count from `coalesce(posted_at,
first_seen_at)`, then `id DESC`; `fit` sorts `best_fit DESC NULLS LAST`, then
newest. The detail's `fits` are computed **live** for each of the caller's
master CVs (`score_fit(job.keywords, cv_text(cv))`), with matched and missing
keywords; a job without keywords has none, and `best_fit` there is the best
live fit. `JobFilters` (`schemas/jobs.py`) is also the saved search body:
unknown keys 422 there; as `GET /jobs` query parameters unknown keys are
ignored (`JobListQuery`).

**Draft from a job** (`POST /applications/drafts/from-job`,
`use_cases/application_drafts/create_draft_from_job.py`, a port of Ían
Muliterno's `create_application_from_job.py`). Checks before any write: a sent
`application_date` within UTC today ± 1 (422, first), job
listed (404 `"Job not found"`), no application of the caller with that
`job_id` (409), a non-blank title (422 `"This job has no title to start
from"`), the source's `platform_id` visible (`ensure_platform_visible`,
R-019), the base CV the caller's own (404), `keywords` needs a description
(422). Then: a blank company name (scrapers may store `''`) → free text
`"Unknown company"`, never a company row, even with a `company_url`;
otherwise a valid http(s) `company_url` goes through `resolve_company`
unchanged (visible match reused, else a new **private** company, which
commits on its own and stays on a later failure); none or invalid → free
text. The draft: role = title (cut to 200), company name (200), platform,
`link_to_job` = `job_url` when a valid URL ≤ 2083, `job_description` =
description (cut to 50 000), `work_mode` remote, `mode` active, the sent `application_date` (checked first, within UTC today ± 1) else UTC today, no
country, `job_id`. With a base CV, `ApplicationRepository.create_draft(...,
commit=False)` flushes and `CreateTailoredCVUseCase` (same session) commits
both; any failure rolls the draft back. An `IntegrityError` on
`uq_applications_user_job` (double click) is the same 409. `job_id` appears on
`Draft` only - never on `Application` / `GET /applications`; `update_draft`
never touches it (not in `DraftInput`, a PUT naming it is 422) and finishing
keeps it.

## Job searches (`/job-searches`, R-030, R-032)

**Gate:** the whole router needs the `jobs` beta feature, else
every route is the unknown-route 404. The rows stay when a user loses it.

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/job-searches` | Yes | `[{id, name, filters, created_at, updated_at}]`, by name ignoring case |
| POST | `/job-searches` | Yes | `{name 1..100 (stripped), filters: JobFilters}` → 201; 409 `"A saved search with this name already exists"` (any case); 409 `"Saved search limit reached (max 10)"` |
| PUT | `/job-searches/{id}` | Yes | `{name?, filters?}` (at least one) → 200; 404; 409 name taken |
| DELETE | `/job-searches/{id}` | Yes | 204; 404 |

The cap of 10 is `CreateJobSearchUseCase` under a `SELECT ... FOR UPDATE` on
the user row (the `base_cvs/create.py` pattern); the name rule is checked
first and backed by `uq_saved_job_searches_user_name` (`user_id,
lower(name)`), whose violation the repository turns into the same 409.
Another user's search is a 404, admins included. `filters` is stored as the
keys the caller set and read back as a full `JobFilters`. A saved search has
no notification field, route or side effect (R-032).

## Admin job sources (`/admin/jobs`, ADR-0016)

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/admin/jobs/sources` | Admin | `[{id, code, name, base_url, platform_id, is_enabled, last_run_at, last_run_status \| null, last_run_error, last_run_found, last_run_saved, active_jobs}]` (ids are Snowflake strings) |
| PATCH | `/admin/jobs/sources/{id}` | Admin | `{is_enabled: bool}` (strict, extra fields 422) → 200 row; unknown 404 |
| POST | `/admin/jobs/runs` | Admin | 202 `{queued: true}`; 409 `"A run is already in progress"` while the lock is held; 503 `"Background service unavailable"` when the queue cannot be reached |

`active_jobs` counts the source's listed (`is_active`) jobs. A source that is
off is skipped by every run; its jobs stay listed until they expire. The
platform a source points at (R-019) cannot be deleted from
`/admin/platforms` - `count_entity_references('platform', id)` counts
`job_sources.platform_id` as well as applications.
