# ADR-0033: Interview reports for every user, the beta flag removed

**Status:** Accepted by LuisMSoares on 2026-12-18 · **Date:** 2026-12-17 · **Deciders:** LuisMSoares · **Amends:** ADR-0029 ("Gating"), ADR-0032 ("The page, the search and the route stay behind `interview_reports`") · **Extends:** ADR-0018

## Context

ADR-0029 put stage reports and the company page behind the `interview_reports` beta feature (ADR-0018), and ADR-0032
kept the company metrics, the top list and the company search behind the same key. The feature is ready for
everyone. ADR-0018 releases a feature by moving it to `general`, which keeps the key, its row and every check in the
code; for a feature nobody will ever turn off again that is dead weight on every request (one query per timeline
write, one per MCP request) and two code paths to keep correct.

The feature never reached production: `main` holds none of PRD 0024's migrations, so this decision ships reports and
the company pages to every user on their first deploy, with no beta (`.claude/rules/beta-features.md` points 5 and 6).
Asked on 2026-12-18 whether to accept that, the owner chose "Accept: ship to everyone (Recommended)".

## Decision

- **The flag is removed, not released.** `FeatureKey.INTERVIEW_REPORTS` is gone, and every path it gated behaves as
  it did for a user who had it:
  - `GET /report-stage-types`, `PUT /applications/{id}/timeline/{event_id}/report`,
    `GET /companies/{id}/profile|reports`, `POST /stage-reports/{public_id}/flags`, `GET /companies/top` and
    `GET /companies/{id}/metrics` are open to any signed-in user (no `require_feature`, no slash twins: those exist
    only for gated routes);
  - the timeline routes and the finalize route always read and write `occurred`, `report_status` and `report`, and
    always refuse a new event or a close while the last stage has no answer (409 EVT-1017);
  - the MCP server always lists the report fields in its tool schemas and answers, the reports sentences in the
    descriptions, and section 6 "Interview reports" in the instructions.
- **The response shapes do not change.** Every field was already in the REST answers (null without the feature); it
  now carries its value. Sending `occurred`, `report` or `pending_report` is never a 422 GEN-1003 any more.
- **The migration retires the rows to `_old`.** Revision `cfba66148df7` copies the `interview_reports` row of
  `features`, its `feature_beta_users` and its `feature_admin_opt_outs` rows into `features_old`,
  `feature_beta_users_old` and `feature_admin_opt_outs_old`, ids and values kept, then deletes them from the
  registry (`.claude/rules/non-destructive-migrations.md` rules 3 and 4). Its downgrade restores them from the copies,
  stage, `released_at`, beta list and opt-outs included, so the previous image finds the feature as it left it.
- **One release.** The image no longer reads the row, so it runs before and after the migration; the owner runs
  `alembic upgrade head` once the image is live, and a rollback runs the downgrade before the previous image.
- `platform_insights` stays a beta feature (ADR-0029).

## Consequences

- `/admin/features` and `/users/me/features` no longer list `interview_reports`.
- A user who never had the feature has old interviews with `occurred` NULL: they read "never asked"
  (`report_status` null) and are not asked for a report; their next new stage is.
- A rollback to an image that still gates the feature, after the downgrade, finds the row, its stage, its beta list
  and its opt-outs as they were; an enrolment or opt-out of a user deleted in between is not restored.
- `features_old`, `feature_beta_users_old` and `feature_admin_opt_outs_old` stay until the owner orders them removed
  (non-destructive-migrations.md rule 9). No model maps them.
- The e2e seed no longer resets the key.
- ADR-0029's header names this amendment; ADR-0032 (Proposed) says it in its own Decision. PRD 0024's R-036 and its
  Clarifications record the change.
