# ADR-0029: Managed interview types, anonymous stage reports and floored cross-user numbers

**Status:** Accepted by LuisMSoares on 2026-12-08 · **Date:** 2026-12-08 · **Deciders:** LuisMSoares · **Amends:** ADR-0012 Delta 1 (the hard-coded interview type list) · **Extends:** ADR-0004, ADR-0018 · **Amended by:** ADR-0031 on 2026-12-14 (cross-user numbers need 3 different users and no number of applications), ADR-0033 on 2026-12-18 (stage reports and the company page ungated; `platform_insights` stays gated)

## Context

PRD 0024. ADR-0012 Delta 1 made interview types a hard-coded list, from the owner's "i would like to create interviews
types, hard coded ones". For stage reports the owner now orders: "to each interview type in the database, add a new
column called report_stage_type, ... do not make report types hard coded, create a table for it, ... a tab where i can
manage report stage types and manage interview types". Asked at `/kodi-plan` 2026-12-08, the owner chose "Table; ADR
0029 replaces it (Recommended)": admins create, rename, order and archive interview types and set their report stage
type; the switch is expand-first; the values are dynamic in the MCP server and the statistics.

The same PRD shows one user's report to other users on a company page, without its author, and shows each job
platform's reply rate across all users. ADR-0004 reports another user's row as not found, and ADR-0018 keeps that rule.
Both features show other users' data on purpose, which binds every later cross-user screen (the company metrics come
next), so the rule needs a record. At sign-off the owner chose "Floor of 3 authors per company" for reports.

`timeline_events.interview_type` is a Postgres enum, and the running image binds it as that enum. Migrations run by
hand after an automated image deploy (`.claude/rules/prod-release-runbook.md`), and upgrades never drop data (ADR-0005).

## Decision

- **Interview types are an admin table.** `interview_types`: key, English and Portuguese names, order, `is_system`,
  `archived_at`, and a required `report_stage_type`. The key is made from the English name at creation and never
  changes. It is the value the API, the web and the MCP server send. A used type is archived, never deleted. `unknown`
  is a system row (never archived, the default). `initial_screening` keeps its one-per-application rule, by key. The
  rest of ADR-0012 Delta 1 holds: interview events only, default `unknown`, statistics per interview type (now in the
  table's order) plus offer and denied.
- **Report stage types are an admin table.** `report_stage_types`, with up to 12 suggested topics each, in English and
  Portuguese. `other` is a system row, always last, never archived. There is no "none". A report copies its stage
  when it is written, so remapping a type never rewrites a shared report.
- **Switch-over in three releases**, as ADR-0012 did:
  - A (expand) adds the tables, seeds today's seven types with their current names, and adds
    `timeline_events.interview_type_key` (an FK, backfilled). A transitional trigger keeps the legacy enum column and
    the key in step: the old image writes the enum, and the new image writes the key. A key outside the seven maps to
    `unknown` in the enum.
  - B (code) reads and writes only the key.
  - C (contract) renames the enum column `interview_type_old` and drops the trigger.
  - The Postgres type `interview_type` stays, because `steps_definition` uses it.
- **Stage reports are published without their author.**
  - A report belongs to the event's owner (ADR-0004 for every write).
  - Its content is shown to every user who has the feature, on the page of a public company: stage, topics,
    difficulty, notes and month.
  - It never carries the author, the application, the role, the exact date or a snowflake id (ADR-0003 ids encode
    their creation time). It carries an opaque random `public_id` instead.
  - This is the one exception to "a row that belongs to another user is reported as not found", and it covers report
    content only.
- **Per-company report floor.** A company's reports, their summary and their count are sent only once the company's
  visible reports come from at least 3 distinct users (`REPORT_MIN_AUTHORS`). Visible means not skipped, not hidden by
  flags and not removed. Below the floor, the API sends no report content and no count, only that there are not enough
  reports yet.
- **Moderation.** Each user flags a report once, and three open flags from different users hide it. Admins restore a
  report or remove it, and a removed report stays stored. Admin moderation sees content, reasons and details, never the
  author or the flaggers.
- **Cross-user numbers have a floor.** A number drawn from several users' applications is sent only when it rests on
  at least 20 applications from at least 5 distinct users (`INSIGHTS_MIN_APPLICATIONS`, `INSIGHTS_MIN_USERS`). Below
  the floor, the API sends no number. A user's own numbers have no floor.
- **Gating** (ADR-0018). The keys are `interview_reports` and `platform_insights`. Type management is admin-only and
  ungated; its changes reach every user's picker at once.

## Consequences

- Every reader of `InterviewType` reads a string key. Names come from the table, so the web bundles keep only the short
  labels of the seeds.
- OpenAPI loses the `interview_type` enum. An unknown or archived key answers 422 EVT-1014 where it answered GEN-1003.
- MCP tool schemas are built per request from the tables, and the server's instructions list the types.
- The trigger lives only between releases A and C.
- Rolling back from B to the previous image shows admin-created types as `unknown` until B is redeployed. Rows are kept.
- Most companies show "Not enough reports yet" until three different users report there. Hiding or removing a report
  can put a company back below the floor.
- The company metrics feature and any later cross-user screen bind to the same floors and the same anonymity rule.

## Non-goals

- Interview types per user. Names in languages other than English and Portuguese.
- Deleting `_old` objects.

## Open questions

- None.
