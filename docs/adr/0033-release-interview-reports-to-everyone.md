# ADR-0033: Interview reports for every user, the beta flag removed

**Status:** Proposed · **Date:** 2026-12-17 · **Amends:** ADR-0029 ("Gating"), ADR-0032 ("The page, the search and the route stay behind `interview_reports`") · **Extends:** ADR-0018

## Context

ADR-0029 put stage reports and the company page behind the `interview_reports` beta feature (ADR-0018), and ADR-0032
kept the company metrics, the top list and the company search behind the same key. The feature is ready for
everyone. ADR-0018 releases a feature by moving it to `general`, which keeps the key, its row and every check in the
code; for a feature nobody will ever turn off again that is dead weight on every request (one query per timeline
write, one per MCP request) and two code paths to keep correct.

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
- **The migration drops the row.** Revision `cfba66148df7` deletes the `interview_reports` row of `features` and its
  `feature_beta_users` and `feature_admin_opt_outs` rows. Its downgrade puts the row back as `8064c71d218a` seeded it
  (`beta`, no beta list), so the previous image still finds it.
- `platform_insights` stays a beta feature (ADR-0029).

## Consequences

- `/admin/features` and `/users/me/features` no longer list `interview_reports`.
- A user who never had the feature has old interviews with `occurred` NULL: they read "never asked"
  (`report_status` null) and are not asked for a report; their next new stage is.
- A rollback to an image that still gates the feature finds the row in `beta` with an empty list: only admins have
  it until someone is enrolled again.
- The e2e seed no longer resets the key.
- On acceptance, the ADR-0029 and ADR-0032 headers gain "Amended by ADR-0033".
