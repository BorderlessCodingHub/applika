# Companies and platforms

Read this before changing companies, platforms, their visibility and publishing, company metrics and pages, platform insights or `/supports`.

## Companies (`/companies`) and Platforms (`/platforms`), ADR-0014

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/companies` | Yes | List/search companies visible to the caller |
| POST | `/companies` | Yes | `{name, url}` → 201 new private company, or 200 reusing an existing visible one |
| GET | `/companies/top` | Yes | (ADR-0032) ten public companies with most applications, only those with 3+ users: `{id, name, applications, score, average_score}`; the score is `lib/company_score.py` |
| GET | `/companies/{id}/metrics` | Yes | (ADR-0032) score and average, total applications, the three most applied roles (no floor of their own), response rate, offer rate, share reaching each report stage, median days to first reply; below `COMPANY_METRICS_MIN_USERS` (3) distinct users only `{enough_data: false, min_users}`; never a user count; 404 for a private company |
| GET | `/platforms` | Yes | (S7) List/search platforms visible to the caller, ordered by name - the web platform picker; [`/supports`](#support-data-supports) keeps its own order |
| POST | `/platforms` | Yes | `{name, url?}` → 201, private to the caller; url is optional |

**One row per company (ADR-0032).** `lib/company_names.py` gives the comparison key; `company_aliases` holds other
spellings. `resolve_company` and `POST /companies` link a spelling of a known public company
(`CompanyRepository.find_public_by_key`); `company_name` keeps the typed text.
`python -m app.scripts.normalize_companies` backfills old rows (dry run unless `--apply`).

**Private until published.** `CompanyModel.is_public` / `PlatformModel.is_public`
(default `True`, migration `3b78c3cd2a71`'s `server_default true` - every row
that existed before private catalog rows stays public) and `PlatformModel.created_by`
(nullable FK `users.id`, **`ON DELETE SET NULL`**) are the two columns this
change maps onto the ORM; Release A only added them to the schema.
A row a user adds through `POST /companies`, `POST /platforms` or inline on
`POST /applications` is **private**: visible and selectable only by its
creator, until an admin publishes it. **There is no admin branch** - an admin
adding a company/platform while tracking their own applications gets a
private row exactly like anyone else (owner decision, 2026-09-25: "an admin
user is like any other non admin user but with permissions to access some
areas"). Only the admin screens (`POST /admin/companies`, `POST
/admin/platforms`) create a row public at once, and it still records
`created_by` = that admin.

`visible_to(model, user_id)` (`app/domain/repositories/catalog_visibility.py`)
is the one predicate every visibility check shares: `is_public OR created_by
== user_id`. `GET /companies` and `GET /supports` ([below](#support-data-supports)) list public rows
plus the caller's own private ones; `CompanyRepository`/`PlatformRepository`
expose it as `get_visible`/`list_visible`/`find_visible_by_name`/
`find_visible_match`. `POST /applications` and `PUT /applications/{id}`
resolve `platform_id` and a company id the same way
(`use_cases/catalog/resolve.py`: `ensure_platform_visible`,
`resolve_company`) - an id the caller cannot see is `ResourceNotFound`
(`"Platform not found"` / `"Company not found"`), checked before either
write, so a 404 leaves nothing written. A `{name, url}` company input reuses
a visible match (public preferred over private) on the normalised url and
lower-cased name, else creates a new **private** row owned by the submitting
user; `{name}` with no url stays free text, never a row, as before. A
platform name that matches, ignoring case, one the caller already sees is a
409 naming that platform, before any insert; the database's own partial
unique indexes (`uq_companies_public_name_url`,
`uq_companies_private_owner_name_url`, `uq_platforms_private_owner_name`,
migration `3b78c3cd2a71`) turn a same-instant race into the same conflict
instead of a duplicate row - two different users may still hold a private
company or platform with the identical name (and, for companies, url).

**Admin publish** (`POST /admin/companies/{id}/publish`, `POST
/admin/platforms/{id}/publish`, `AdminUserDp`, `PublishCompanyUseCase`/
`PublishPlatformUseCase`): flips a private row to `is_public=True`, keeping
`created_by` untouched - publishing never re-parents a row to the admin who
approved it. Idempotent: publishing an already-public row is a no-op 200.
Refused with a 409 naming the public row it would duplicate: on `(lower(name),
url)` for a company, on `lower(name)` alone for a platform (there is
deliberately no uniqueness among existing public platform names - production
may already hold duplicates, migration `3b78c3cd2a71`'s own note). `GET
/admin/companies` and `GET /admin/platforms` (the latter paginated since S7,
on the same shape as companies) both take `?search=&visibility=
public|private&sort_by=name|created_at|applications_count&sort_order=asc|
desc&page&per_page` and answer `{items, total, page, per_page, total_pages}`,
every row adding `is_public`, `created_by {id, username} | null` and
`applications_count` (drafts excluded, `NOT_DRAFT`, R-035).

## Company pages: stage reports (ADR-0029, ADR-0033)

A company page reads a public company's stage reports, from every user,
without their author (the ADR-0029 exception to ADR-0004, content only), once
they come from `REPORT_MIN_AUTHORS` (3) different users
(`api/stage_reports.py`, `use_cases/stage_reports/`). Users write their reports
through `PUT /applications/{id}/timeline/{event_id}/report`
([applications-and-timeline.md](applications-and-timeline.md#application-timeline-applicationsidtimeline)).
Not gated (ADR-0033).

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/companies/{id}/profile` | Yes | The company's name and its reports' summary; below the floor only `enough_reports: false` (no count, no summary, for every caller); `min_authors` in both shapes; 404 GEN-1001 for a private or unknown company |
| GET | `/companies/{id}/reports` | Yes | `?stage` (a report stage type key, or `outcomes` for offer and denied reports), `offset`, `limit` (1..20, default 4) → the visible reports, newest stage first, without their author, the ones the caller flagged left out; below the floor `{enough_reports: false, items: []}`; 404 GEN-1001 for a private or unknown company |
| POST | `/stage-reports/{public_id}/flags` | Yes | `{reason, details?}` (`FlagReason`, details ≤ 500) → 204, once: a repeat changes nothing. The caller stops seeing it; open flags from `REPORT_HIDE_FLAGS` (3) different users hide it for everyone; its author is not told; 404 EVT-1018 for a report the caller cannot see |

Admin "Flagged reports" (`api/admin/flagged_reports.py`, `AdminUserDp`: 403
ADM-1001; not gated). An admin sees each flagged report's company, content,
reasons and details, never its author or its flaggers.

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/admin/flagged-reports` | Admin | `?status=open\|hidden\|all` (default `open`) → flagged reports, the latest flag first |
| POST | `/admin/flagged-reports/{public_id}/restore` | Admin | Show it again: its flags stop counting; the users who flagged it still do not see it; 404 EVT-1018; 409 ADM-1024 when its flags are already resolved |
| POST | `/admin/flagged-reports/{public_id}/remove` | Admin | Hide it for good; it stays stored; 404 EVT-1018; 409 ADM-1024 |

## Platform insights (`/insights`, ADR-0029, ADR-0031)

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/insights/platforms` | Yes | `{min_users, items: [{platform_id, name, is_public, everyone, you}]}`: each platform's reply rate for everyone (`null` unless its applications come from `INSIGHTS_MIN_USERS` (3) different users) and for the caller (every cycle, no floor; `null` when they never applied there). A reply is any interview, offer or denial, except a denial marked ghosted; drafts never count. Every public platform and the caller's private ones, best for everyone first |

Gated by `platform_insights` on the router (`require_feature`, `add_slash_twins`,
`api/insights.py`): without it the route is the unknown-route 404 GEN-1001
([beta-features.md](beta-features.md)).

## Support Data (`/supports`)
| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/supports` | Yes | `{platforms: [{id, name, url, is_public}]}` |

`/supports` answers the platforms only. Its `steps` and `feedbacks` lists,
served only so applika-cli 0.1.4 could resolve step and feedback names, left
with the CLI (ADR-0028); clients use the `EventType`/`InterviewType` enums.
The catalogs stay frozen (PRD 0008): nothing writes them, and the admin
catalog routes `/admin/step-definitions*` and `/admin/feedback-definitions*`
are gone (404). The `platforms` list is **not** frozen
(ADR-0014): it is the caller's visible platforms (`list_visible`, above), a
platform's `url` is nullable (a platform may have none, whoever added it),
and each row adds `is_public`. **Unchanged by S7**: `/supports`
still calls `list_visible(user_id)` with no `name` or `order_by_name`, so its
content and `ORDER BY id` are unchanged (R-036) - the web platform picker reads the new `GET /platforms`
instead, ordered by name and searchable, above.
