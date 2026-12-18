# ADR-0032: Company metrics with a floor of 3 users, and one row per company

**Status:** Proposed · **Date:** 2026-12-13 · **Applies:** ADR-0031 (the floor of three users) · **Extends:** ADR-0014, ADR-0018

## Context

LABS01-150: a page per company with response rate, conversion per stage and time to the first reply, reached by search
and from each application, hiding numbers below a minimum sample. ADR-0031 set one floor for cross-user data, 3 different users with
no number of applications, and binds the company metrics to it. In production about 118 companies have 3 distinct users. The same company is also registered under several spellings,
and most applications carry only a typed name, with no `company_id`.

## Decision

- **Floor: 3 distinct users** (ADR-0031), in `COMPANY_METRICS_MIN_USERS`, its own setting so it can change without
  changing the other two floors.
- Below it, only `enough_data: false` and the floor. The median time needs that many users **with a reply**.
- Sent: rates, a median, the total of applications and the most applied roles with their applications (owner,
  2026-12-13). Users are never counted out.
- Roles have **no floor of their own** (owner, 2026-12-13): once the company has 3 users, its three titles with most
  applications are named, spellings joined (`lib/role_names.py`), even a title only one person applied to.
- `GET /companies/top`: the ten public companies with most applications, only those with 3 users, with the count.
- **Applika score** (owner asked for a score of our own, 2026-12-13; the formula is a first proposal), 0 to 100: the
  share of processes **concluded** (offer, or denial not marked ghosted), with 10 applications at the platform's
  average added so little data stays near the average. An application still waiting and younger than 30 days does not
  count. It measures whether a company gets back to people, not whether it is a good place to work. Computed on read.
- A reply is ADR-0029's: any event except a denial marked ghosted. A stage's rate is the applications with an
  interview of a type that stands for that report stage, over all non-draft applications.
- The page, the search and the routes are open to every signed-in user (ADR-0033; they were behind `interview_reports`
  until 2026-12-18).
- **One row per company.** Spellings share a key (case, accents, punctuation, a trailing parenthetical and legal
  suffix folded; nothing else). `company_aliases` records the others. New free text or a new URL that names exactly
  one public company links to it; the typed `company_name` is never rewritten.
- Existing applications are linked by a script, dry run by default. It never deletes: duplicates go `is_active=false`.
  No admin merge screen for now.

## Consequences

- A role only one person applied to is shown; someone who knows that person's target role could guess it is theirs.
- With 3 users a company's rates are coarse (thirds), and a user who is one of the three can infer something about
  the other two. Nothing identifies who they are. Raise the setting if that is not acceptable.
- A rate compares all cycles; an old process weighs like a new one.
- A wrong link is undone by hand (`applications.company_id`); the typed name is still there.

## Running the normalisation

After the deploy and `alembic upgrade head`, with a database backup taken:

1. `uv run python -m app.scripts.normalize_companies --report unmatched.csv` (writes nothing to the database).
2. Review `unmatched.csv` (names three or more users typed with no company). For each, add a row to a
   `reviewed.csv` with the header `alias,company_id,name,url`.
3. `uv run python -m app.scripts.normalize_companies --mapping reviewed.csv` and check the counts.
4. The same command with `--apply`.
