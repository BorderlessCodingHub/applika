# Data model

Read this before changing a model, a relationship, an enum or a migration.

## Migration commands
```bash
# Create new migration (auto-generate from models)
uv run task autorevision

# Apply migrations
uv run task auhead

# Rollback all migrations: known to break at the FK from revision
# b28d5134631f, so it is no rollback check
uv run task adbase

# The local rollback check (one step down, then back to head)
uv run alembic downgrade -1 && uv run alembic upgrade head
```

## Domain Model Relationships

### Core Entities
- **User**: signs in with Borderless (ADR-0024); profile (company, role, salary, tech stack, seniority, availability). The Borderless binding, the badges and the GitHub-era identity are rows of their own (below); `users.github_id_old`, `users.encrypted_github_token_old` and `users.is_org_member_old` stay in the database, unmapped (`.claude/rules/non-destructive-migrations.md` rule 7)
- **UserSession** (ADR-0019, table `user_sessions`, revision `ed39a0fad1e5`): one sign-in = one device. `client_type` `web`|`cli` (applika-cli history rows, ADR-0028)|`mcp`, `sign_in_method` `github_web` (pre-ADR-0024 rows)|`borderless`|`cli_browser`|`cli_device`|`cli_legacy` (history rows)|`mcp_token`, `device_name` (given ≤ 100, else from the user agent), `user_agent` (≤ 512), `created_ip`/`last_ip`, `last_used_at` (copied from Redis on refresh and on end), `expires_at` (slides), `ended_at` + `end_reason` (`logout`|`revoked`|`expired`|`github_revoked`|`replaced`|`borderless_revoked`, set together). `__table_args__` mirror the revision (four CHECKs, `ix_user_sessions_user_id_created_at`, partial `ix_user_sessions_open`). No refresh value column. The live half is in Redis (see [Authentication](auth-sessions-and-mcp.md#authentication))
- **BorderlessAccount** (table `borderless_accounts`, revisions `d9e0b46dd7e1`, `f823e8c34e01`): the Borderless account bound to a user, `user_id` and `borderless_user_id` (the `sub`) each UNIQUE, `email`, `encrypted_refresh_token` (Fernet, NULL with no grant), `status` `active`|`needs_reconnect`, `linked_at`, `profile_read_at`, `profile_read_failed_at`. The password-era `encrypted_access_token_old` and `access_token_expires_at_old` stay in the database, unmapped; the access token lives in Redis only
- **UserBadge** (`user_badges`): `badge` `borderless_base`|`borderless_psp`, `source` `borderless`, `granted_at`, `revoked_at`; partial unique `uq_user_badges_live (user_id, badge) WHERE revoked_at IS NULL`
- **GithubConnection** (`github_connections`): the GitHub-era identity (`github_id` UNIQUE, `username`, `linked_at`), read only by the restore; seeded by `d9e0b46dd7e1`, topped up from `users.github_id` by `4d3bbb20127f`
- **ReportWebhook** (`report_webhooks`): admin catalog, `url` UNIQUE, `label`; its badges are `report_webhook_badges` rows (none, one or both), `ReportWebhookModel.badges`
- Release C (revision `4d3bbb20127f`, ADR-0024 §8) renamed the GitHub-era and Discord objects: `users.github_id_old`, `users.encrypted_github_token_old`, `discord_connections_old` and `discord_report_webhooks_old` stay in the database with their data, unmapped; no code reads or writes them, and they are removed only on an explicit owner order. Its downgrade renames them back and must run before the image is rolled back past Release B
- **Company**: Job companies (ADR-0014). `is_public` (default `True`) and `created_by` (nullable, `ON DELETE SET NULL`) decide visibility - see [Companies and Platforms](companies-and-platforms.md#companies-companies-and-platforms-platforms-adr-0014). Uniqueness is two scoped partial indexes, not one global one: `uq_companies_public_name_url` (`lower(name), url` where public) and `uq_companies_private_owner_name_url` (`created_by, lower(name), url` where private) - two users may hold a private company with the same name and url
- **Application**: Job applications with tracking, salary info, and country. `is_draft` (ADR-0014) marks a "new application with CV" draft, excluded from every read model by default (`NOT_DRAFT`, see [Application drafts](applications-and-timeline.md#application-drafts-applicationsdrafts-adr-0014-web-only))
- **TimelineEvent**: one entry of an application's timeline (`timeline_events`), typed by `EventType`, with `interview_type` on interviews (mapped onto `interview_type_key`, a FK to `interview_types.key`; the legacy enum column is unmapped and kept filled by the transitional sync trigger until Release C) and the salary triple on offers; rows migrated from `application_steps` kept the step's id
- **InterviewType (table `interview_types`)** and **ReportStageType (`report_stage_types`, topics in `report_stage_topics`)**: shared, admin-managed lists (ADR-0029, `/admin/interview-types`, `/admin/report-stage-types`), addressed by a key made from the English name and fixed at creation; `unknown` and `other` are system rows (never archived or deleted, `unknown` pre-fills `other`); a used row is archived, never deleted; until Release C the seven seeded interview types are never deleted (the previous image writes them through the sync trigger). Tests get the revision's seeds in every database (`tests/interview_types_seed.py`, run by `async_engine`)
- **StageReport (`stage_reports`)**: mapped as revision `8064c71d218a` creates it; written by `PUT /applications/{id}/timeline/{event_id}/report` (`use_cases/stage_reports/put_report.py`)
- **StepDefinition**: the frozen legacy step catalog; no code reads it any more and the table stays (`StepDefinitionModel`); `event_type`/`interview_type` are its mapping onto the timeline (`strict=True` steps were the finalize-only ones)
- The legacy feedback catalog is `feedbacks_definition_old` since revision `11a92f3a9dc1` (ADR-0012 Delta 3, ADR-0028), with its rows and the FK from `applications.feedback_id_old`; no model maps it and no code reads it. Its downgrade renames it back and must run before the image goes back to release B
- **Platform**: Job platforms (LinkedIn, Indeed, etc.), same private-until-published shape as Company (ADR-0014): `is_public` (default `True`) and `created_by` (nullable, `ON DELETE SET NULL`). `url` is optional - a platform may have none, whoever adds it. Only *private* platform names are scoped unique per creator (`uq_platforms_private_owner_name`, `created_by, lower(name)`) - there is deliberately no uniqueness among public platform names, since production may already hold duplicates
- **QuinzenalReport**: Biweekly progress reports with fortnight + accumulated metrics
  - Report days: 1, 14, 28, 42, 56, 70, 84, 98, 112, 120
  - Phases: 1-4
  - Includes manual metrics (mock interviews, LinkedIn posts, strategic connections)
  - Posted to the report webhooks of the author's badges
- **UserFeedback**: In-app feedback from users (score 1-5 + optional text)
- **BaseCV**: A user's master CV
  - Identity and contact (`name` label, `full_name`, `headline`, `location`, `email`, optional `phone`) plus a `summary`
  - Seven repeatable sections stored as JSONB arrays, never NULL: `links`, `skills`, `experience`, `projects`, `education`, `certifications`, `languages`
  - `skills` is a list of **categories**, not tags: `{id, category, keywords[]}`. The owner: *"skills isn't simply a section where i put "tags" or just "keywords" it's a section where i can create a category and inside this caregory add keywords"*.
  - `experience` is `{id, company, company_description?, role, start, end?, location?, bullets[]}` and `education` is `{id, institution, degree, area?, start, end?}`
  - **`start` is required on both, `end` is optional**, and both are ISO `YYYY-MM` in storage and on the wire (regex `^\d{4}-(0[1-9]|1[0-2])$`). An absent `end` means the entry is current and the PDF prints `present`. A finish earlier than its start is a 422, enforced on the item model so create, PATCH and the tailored-CV copy all refuse it. The owner: *"instead of a bare text input it needs to ask when started and when finished (finish is optional, when empty is counted as Present), it's a date input but only for month and year "MM/yyyy""* — `MM/yyyy` is the **input and display** format and lives in the frontend; ISO is what the API stores, because ISO is what RenderCV's `start_date`/`end_date` take
  - The free-text `period` both sections used to carry is retired: revision `d3f7b1c9e2a4` renamed the columns to `experience_old` / `education_old` on `base_cvs` and `tailored_cvs` and seeded every migrated item with `start` and `end` of `2026-01`. Nothing was parsed; the original text lives on in the `_old` columns, which no application code and no ORM model touches
  - Section sub-item `id`s are **client-generated strings** preserved round-trip, never minted server-side
  - Read and written whole (a document aggregate), so there are no child tables
- **TailoredCV**: an application's CV copy — at most one per application
  - A **full snapshot** of the master CV it was made from: same identity, contact, summary and seven sections, stored on its own row
  - Editing or deleting the master never changes it; when the master is deleted `base_cv_id` becomes NULL and the copy keeps every field ("source CV deleted")
  - `was_ai_generated` / `adjustments` are the tailoring port's provenance fields: `was_ai_generated` is always `false`; `adjustments` is `[]` for a verbatim copy and filled by the keyword binding (one `{section, description}` per reordered section, ADR-0017)
  - Created through `TailoringService`, never assembled in the use case

- **JobSource** (table `job_sources`, revision `b28d5134631f`): the admin-managed catalog of job boards (`himalayas`, `remoteok`, seeded by the migration), no owner. `code` UNIQUE; `platform_id` → the public platform named after the source (`ON DELETE SET NULL`, but the admin delete refuses it); `is_enabled`; `last_run_at/status/error/found/saved` (status CHECK `ok`/`failed`/`blocked`)
- **Job** (table `jobs`): one shared posting per `(source_id, external_id)` (`uq_jobs_source_external`): title, company, company url, location (default `Remote`), job url, plain-text description, employment type, salary text, `tags TEXT[]` (GIN `ix_jobs_tags`), `keywords` JSONB (ADR-0017), `content_hash`, `posted_at`, `first_seen_at`, `last_seen_at`, `is_active` (`ix_jobs_active_posted`). Never deleted
- **JobFitScore** (table `job_fit_scores`): the fit 0..100 (CHECK) of one master CV for one job, UNIQUE `(base_cv_id, job_id)`, `user_id` = the CV's owner, `computed_at`; `ix_job_fit_scores_user_job`
- **JobDismissal** (table `job_dismissals`): a job one user took off their own list, UNIQUE `(user_id, job_id)` (`uq_job_dismissals_user_job`), both FKs CASCADE. Per user, no admin access
- **SavedJobSearch** (table `saved_job_searches`): a user's named `JobFilters` (`filters` JSONB), at most 10 per user, `uq_saved_job_searches_user_name` on `(user_id, lower(name))`, user FK CASCADE. Never notifies
- `Application.job_id`: nullable FK `jobs.id` `ON DELETE SET NULL` (`fk_applications_job_id`); one application per user per job (`uq_applications_user_job`, partial on `job_id IS NOT NULL`); on `Draft` only, absent from `GET /applications` and the `Application` schema
- Fits, dismissals and saved searches are per user; no admin route reads another user's (ADR-0004)
- **Feature** (ADR-0018, table `features`, revision `641001baff09`): the beta-feature registry, admin-managed, no owner. `key` UNIQUE (`uq_features_key`), `name`, `description` (nullable), `stage` `beta`|`general` (`ck_features_stage`, server default `beta`), `released_at`. Seeded by migrations only (`jobs` / "Job board", `cvs` / "CV builder", `platform_insights` / "Job platform insights"). A key the code no longer gates leaves the registry to `_old` copies: `features_old`, `feature_beta_users_old` and `feature_admin_opt_outs_old` hold the `interview_reports` rows (revision `cfba66148df7`, ADR-0033), unmapped (`.claude/rules/non-destructive-migrations.md` rule 7)
- **FeatureBetaUser** (table `feature_beta_users`): one user on one feature's beta list, UNIQUE `(feature_id, user_id)` (`uq_feature_beta_users_feature_user`), `ix_feature_beta_users_user_id`, `added_by` = the admin who added them
- **FeatureAdminOptOut** (table `feature_admin_opt_outs`): one admin who turned one feature off for themselves, UNIQUE `(feature_id, user_id)` (`uq_feature_admin_opt_outs_feature_user`), `ix_feature_admin_opt_outs_user_id`. Its own table, never a flag on the list

### Key Relationships
- Application → User (many-to-one, cascade delete)
- Application → Platform (many-to-one)
- Application → Company (many-to-one, optional)
- TimelineEvent → Application (many-to-one, cascade delete, `passive_deletes=True`)
- TimelineEvent → User (many-to-one, cascade delete)
- The contract migration (`ad747aba90fc`, R2) renamed the legacy `applications.last_step_id`, `last_step_date`, `feedback_id`, `feedback_date`, `salary_offer` columns to `*_old` and the `application_steps` table to `application_steps_old`, and dropped the two transitional sync triggers `afd4074c70c2` created. The renamed objects still exist in the database (rule: retire with `_old`, never drop) but **no model maps them** and no code reads them
- Company → User (many-to-one via created_by, **SET NULL** on delete - a deleted user's private companies stay, `created_by` becomes NULL)
- Platform → User (many-to-one via created_by, **SET NULL** on delete, same as Company)
- QuinzenalReport → User (many-to-one, cascade delete), unique on (user_id, report_day)
- UserFeedback → User (many-to-one, cascade delete)
- BaseCV → User (many-to-one, cascade delete), at most 3 per user
- TailoredCV → Application (one-to-one, cascade delete, `passive_deletes=True`), UNIQUE on application_id
- TailoredCV → User (many-to-one, cascade delete)
- TailoredCV → BaseCV (many-to-one, nullable, **SET NULL** on delete — the copy outlives its master)
- Job → JobSource (many-to-one, **RESTRICT** on delete)
- JobSource → Platform (many-to-one, nullable, SET NULL on delete; the admin platform delete refuses it)
- JobFitScore → User, Job and BaseCV (many-to-one, **CASCADE** on each - deleting a master CV removes its fit everywhere)
- JobDismissal → User and Job (many-to-one, **CASCADE** on each)
- SavedJobSearch → User (many-to-one, **CASCADE**)
- Application → Job (many-to-one, optional, **SET NULL** on delete - jobs are never deleted, so in practice the link stays)
- FeatureBetaUser → Feature and User (many-to-one, **CASCADE** on each); `added_by` → User (**SET NULL**)
- FeatureAdminOptOut → Feature and User (many-to-one, **CASCADE** on each)
- UserSession → User (many-to-one, **CASCADE**; `DELETE /users/me` also DELs the Redis keys first)
- BorderlessAccount, UserBadge, GithubConnection → User (CASCADE)

## Enums

Defined in `app/core/enums.py`:
- **Currency**: the 20 supported (applika's original 9 plus 11 added) — USD, BRL, EUR, GBP, CAD, AUD, JPY, CHF, INR, CNY, SEK, NOK, DKK, PLN, SGD, HKD, NZD, MXN, ZAR, AED
- **SalaryPeriod**: hourly, monthly, annually. `annual` (what `applika-cli` 0.1.4 sends) is accepted on every input **forever** and means annually: `SalaryPeriod._missing_` maps it, so Pydantic accepts it without OpenAPI advertising it. In the database the `salaryperiod` labels are member names (HOURLY, MONTHLY, ANNUAL, ANNUALLY); `SalaryPeriodType` (`domain/models.py`) writes ANNUALLY and reads both ANNUAL and ANNUALLY as annually, so the API never returns `annual`. The contract migration (`ad747aba90fc`, R2) remapped every row that still held the legacy `ANNUAL` label to `ANNUALLY` on `applications`, `users` and `timeline_events`; the PG enum keeps both labels (Postgres cannot drop one) so a not-yet-remapped row, should one ever appear, still reads as `annually`
- **EventType**: interview, offer, denied (ADR-0020). The PG type `event_type` keeps all five lower-case labels (`note`, `feedback` too); `ck_timeline_events_event_type` allows the three
- **InterviewType**: the seven seeded keys only (unknown, initial_screening, technical, cultural, hiring_manager, take_home, final; the PG type `interview_type` that `steps_definition` still uses). Interview types are the admin table `interview_types` since ADR-0029: every reader takes the key as a `str`, the order is `sort_order`, and an unknown or newly chosen archived key is 422 EVT-1014 (`timeline_events/rules.py` `ensure_interview_type`)
- **ExperienceLevel**: intern, junior, mid_level, senior, staff, lead, principal, specialist
- **WorkMode**: remote, hybrid, on_site
- **Availability**: open_to_work, casually_looking, not_looking
