# Beta features

Read this before adding a user-facing feature, gating a route or changing `/admin/features`.

## Access (ADR-0018)

A user-facing feature starts in `beta` and is released to everyone later.
Binding for every new user-facing feature: the workspace rule
`.claude/rules/beta-features.md` (outside this repo, at the workspace root).
The rule (`app/core/features.py` `access_via`, mirrored as ONE SQL predicate
in `FeatureRepository.access_predicate`): a user has feature F when F is
`general`, OR a `(F, user)` row is on `feature_beta_users`, OR
`users.is_admin` is true and no `(F, user)` row is on
`feature_admin_opt_outs`. Nothing else grants F. An opt-out only removes the
admin access: a listed admin keeps F, everyone has a `general` F, and an
opt-out left by a former admin grants nothing. A key with no `features` row
is hidden from everyone, admins included (fail closed).

- **Keys**: one `StrEnum`, `FeatureKey` (`JOBS = 'jobs'`, `CVS = 'cvs'`,
  `PLATFORM_INSIGHTS = 'platform_insights'`, seeded by revision
  `8064c71d218a`). A
  new feature adds a member, its own Release A seed row, and
  `require_feature` on its routes. `cvs` (master CVs, CV copies, drafts) is
  a feature gated after it shipped (ADR-0021): its Release A revision
  `f28e3d9705dd` listed every CV owner, its Release B revision
  `647a047921ec` tops the list up with the users whose first CV came after
  Release A (`added_by` NULL both times). Only those two migrations write a
  beta list outside `/admin/features`.
- **Gate**: `require_feature(FeatureKey.X)` in `dependencies.py`, built on
  `CurrentUserDp` (anonymous gets today's 401 first) and `FeatureRepositoryDp`.
  Without the feature it raises `ResourceNotFound('Not Found', ErrorCode.GEN_NOT_FOUND)`,
  so the body is `{"detail": "Not Found", "code": "GEN-1001"}` - byte-equal
  to an unknown route (`NOT_FOUND_DETAIL`). Applied on the **router** when the whole router is
  gated (`api/jobs.py`, `api/job_searches.py` on `jobs`; `api/base_cv.py`,
  `api/tailored_cv.py`, `api/application_draft.py` on `cvs`;
  `api/insights.py` on `platform_insights`), on the
  **route** for a second key inside a gated router (`POST
  /applications/drafts/from-job` and `GET /applications/{id}/cv/fit` add
  `jobs`, so they need both), and **per value** for a gated option on a
  route (`POST /applications/{id}/cv` with `tailoring: "keywords"` →
  `BusinessRuleViolation('Unknown tailoring option')` 422 before the use case,
  through `user_has_feature` on `jobs`; `copy` or no field never queries;
  without `cvs` the router's 404 comes first). **Per request** in a handler:
  `GET /jobs` and `GET /jobs/{id}` call `user_has_feature(FeatureKey.CVS,
  ...)` and pass `with_fit` to the use case - without `cvs` no fit at all
  (`best_fit` null, `fits` [], `min_fit` → empty page, `sort=fit` = newest).
- **No cache**: one indexed query per gated request; `is_admin` comes from the
  database on every request (`get_current_user`), so an admin change applies
  on the next request, no deploy, no restart.
- **Never gated**: `app/worker/*` and `use_cases/jobs/` (they act for no
  user; a test greps for `require_feature` there; the worker scores every
  master CV whoever owns it), every `/admin/*` route (`AdminUserDp` guards
  them; `/admin/jobs/sources` stays open to an opted-out admin),
  `/applications*` (an application keeps working without its CV link), the
  timeline, `/finalize`, `/supports`, `Draft.job_id` and
  `TailoredCVOut.adjustments`. Losing a feature deletes nothing: CVs,
  copies, drafts, searches and dismissals come back unchanged.
- **What the gate cannot hide** (plan 0013 correction 5, owner-approved
  2026-10-14): FastAPI decodes the JSON body before any dependency runs, so a
  body that is not JSON answers its own 422 `json_invalid` on a gated route,
  and Starlette answers an undefined method with 405. Field validation runs
  after the dependencies, so a well-formed body with wrong fields is still the
  404. Both hold on the slash-suffixed path too (`POST /jobs/` is 405).
- **Trailing slash** (owner ruling 2026-10-14): Starlette redirects a path
  that matches no route but would match without its slash (307) before any
  dependency runs, which would reveal a gated route. So every gated route
  gets a schema-hidden `<path>/` twin (`add_slash_twins`,
  `app/presentation/gated_slash.py`, called at the end of `api/jobs.py`,
  `api/job_searches.py`, `api/base_cv.py`, `api/tailored_cv.py`,
  `api/application_draft.py` and `api/insights.py`, over every route): same endpoint,
  methods and dependencies; its regex takes one trailing slash or more,
  since Starlette's redirect strips them all. Without the feature `/jobs/`,
  `/jobs//`, `/jobs/{id}/`, `/job-searches/` etc. answer the gate's 404,
  byte-equal to `GET /no-such-route/`; with it the slash path is served
  directly by the same handler; anonymous gets the 401. `GET`/`PUT`/`DELETE
  /applications/drafts/from-job/` reach the `/applications/drafts/{draft_id}/`
  twin, as the slash-less form reaches `/{draft_id}` (422 with `cvs`, the
  404 without). Every other route (`/supports/`, `/applications/`,
  `/applications/{id}/`, `/users/me/`) keeps Starlette's 307 -
  `redirect_slashes` stays on app-wide. A new gated router or route calls
  `add_slash_twins` too.
- **Tests**: `create_all` has no seed rows, so no feature exists in a test
  until a test inserts it. The `jobs_beta` fixture (`tests/conftest.py`)
  inserts `jobs` as revision `641001baff09` seeds it and enrols the
  `async_client` user; `cvs_beta` does the same for `cvs` (revision
  `f28e3d9705dd`'s name and description) and sits on every CV and draft
  test module; `admin_client` has a feature once its row exists. Helpers
  in `tests/features_seed.py` (`seed_jobs_feature`, `seed_cvs_feature`,
  `enrol`, `opt_out`). The gate itself: `tests/integration/
  test_feature_gating.py` (`jobs`) and `test_cvs_gating.py` (`cvs`).

## Admin features (`/admin/features`, ADR-0018)

| Method | Route | Auth | Description |
|--------|-------|------|-------------|
| GET | `/admin/features` | Admin | `[{key, name, description \| null, stage, beta_user_count, released_at \| null, updated_at, me {has, via: 'general' \| 'list' \| 'admin' \| null, opted_out}}]` by key |
| PATCH | `/admin/features/{key}` | Admin | `{stage: 'beta' \| 'general'}` (strict) → 200 row; same stage a no-op 200; 404 `"Feature not found"` |
| GET | `/admin/features/{key}/users` | Admin | `?search (≤100, username ILIKE, wildcards escaped)&page&per_page=1..100 (25)` → `{items: [{user_id, username, email, added_at, added_by {id, username} \| null}], total, page, per_page, total_pages}` newest first |
| PUT | `/admin/features/{key}/users/{user_id}` | Admin | 204, idempotent (`ON CONFLICT DO NOTHING`); 404 `"Feature not found"` / `"User not found"` |
| DELETE | `/admin/features/{key}/users/{user_id}` | Admin | 204, idempotent; 404 `"Feature not found"` |
| PUT | `/admin/features/{key}/opt-out` | Admin | The caller's own opt-out, no body → 204, idempotent, stored in either stage |
| DELETE | `/admin/features/{key}/opt-out` | Admin | Removes the caller's own opt-out → 204, idempotent |

`beta_user_count` counts beta-list rows only - an admin who has the feature
because they are an admin is never counted. `me` is the calling admin's own
access and why. `updated_at` is `coalesce(updated_at, created_at)`, never
null (the seed row has no `updated_at`). Release (`general`) sets
`released_at = now()`, moving back to `beta` clears it; neither touches the
beta list or the opt-outs, so an opt-out counts again after a move back. An
admin writes only their own opt-out row - there is no route to opt someone
else out. The API never creates, renames or deletes a feature; it joins
through an Alembic seed row. Never gated.
