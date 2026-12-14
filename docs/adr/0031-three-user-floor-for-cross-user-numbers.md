# ADR-0031: One floor for cross-user data, three different users

**Status:** Accepted by LuisMSoares on 2026-12-14 · **Date:** 2026-12-14 · **Deciders:** LuisMSoares · **Amends:** ADR-0029 ("Cross-user numbers have a floor")

## Context

ADR-0029 set two floors for data that comes from several users:

- A company's stage reports show once they come from at least 3 different users (`REPORT_MIN_AUTHORS`).
- A number drawn from several users' applications, today each job platform's reply rate, shows once it rests on at
  least 20 applications from at least 5 different users (`INSIGHTS_MIN_APPLICATIONS`, `INSIGHTS_MIN_USERS`).

The owner, 2026-12-14: "i want to change one rule in the ADR-0029, in this document we fixed 20 applications with 5
distinct users, i want to lower this rule to only 3 distinct users with no 20 applications rule, if 3 distinct users
made the review, we can already list the company in the platform (and just to make sure, do not expose the user names,
only the review)".

Neither feature has reached production, so no released client reads the fields this changes.

## Decision

- **Cross-user numbers need 3 different users and no number of applications.** `INSIGHTS_MIN_USERS` is 3.
  `INSIGHTS_MIN_APPLICATIONS` is removed. Below the floor the API still sends no number.
- **`GET /insights/platforms` loses `min_applications`.** It keeps `min_users`, so the page states the rule.
- **The company report floor does not change.** It was already 3 different users, with no number of reports or
  applications.
- **Names stay out.** The rest of ADR-0029 holds: a report never carries its author, application, role, exact date or
  a snowflake id, and a cross-user number never says who is behind it.
- The company metrics feature and any later cross-user screen bind to this floor.

## Consequences

- Platform rates appear much sooner, and some rest on very few applications: three people with one application each
  can show 33%. The page shows the sample (applications and people) beside the rate.
- With exactly three people, one of them can subtract their own applications and learn the other two's combined
  count. They learn no name and no single person's result, unless the other two had the same one (both replied or
  neither did).
- Both floors are now 3, but they stay separate settings, so either can change alone.

## Non-goals

- A minimum number of reports per company.
- The three flags that hide a report (`REPORT_HIDE_FLAGS`).

## Open questions

- None.
