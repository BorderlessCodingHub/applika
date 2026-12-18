# AGENTS.md

The FastAPI backend of Applika.dev (job application tracker): Python 3.14, Clean Architecture (domain / application / presentation / lib, ADR-0001), async SQLAlchemy 2 + asyncpg + Postgres 16, Redis and a taskiq worker; uv + taskipy. Entity ids are Snowflake BigIntegers.

The workspace rules (`.claude/rules/`, outside this repo) win over this file: non-destructive migrations (`_old`, never drop in `upgrade()`), a round-trip test per migration, expand first / code second, beta features, `CHANGELOG.md` for every backend change (Keep a Changelog, no ticket keys), no secrets (`make leaks`), no agent memory in the repo, branches and commits.

## Commands

```bash
uv sync                                # install
uv run task run                        # the API on :8000, with reload
make leaks && make api-gate            # from applika/: the gate (ruff format --check, ruff check, ty, pytest --cov-fail-under=90)
make format && make lint && make test  # quick fixes in backend/: format and lint rewrite files; not the gate
uv run task autorevision               # a new migration from the models
uv run task auhead                     # alembic upgrade head
uv run task seed                       # the seed script, against a running API
```

Finish every backend change with the gate: `ty` adds no new diagnostics and the files you change are clean; coverage stays at 90% or more.

## Rules for every change

- Every error is an `ErrorCode` member, a row in [`docs/error-codes.md`](../docs/error-codes.md) and its `en` and `pt-BR` web messages; never raise `HTTPException` ([exception handling](docs/agents/architecture.md#exception-handling)).
- A new user-facing feature adds a `FeatureKey` member, its seed row, `require_feature` and `add_slash_twins` ([beta features](docs/agents/beta-features.md)).
- Code never maps, reads or writes an `_old` column or table.
- Tests build the schema with `create_all`, which writes no seed rows, and never reach the real Borderless.
- Never log a token, a secret or an authorization code.
- Keep `scripts/seed_mock_data.py` working ([seed rule](docs/agents/testing-and-seed.md#seed-script-rule)).
- Ruff: single quotes, line length 80.
- Plain `git` in the shell; conventional commits with no ticket key.
- Context7 for library docs when it is available.

## Keeping these docs current

A change updates the topic file that owns its subject in the same commit; a new subject gets a new file and an index line here.
Do not add history, ephemeral notes or what the code already says.

## Topics

- [Architecture](docs/agents/architecture.md): read before adding a layer, a repository, a use case or an error, or before touching request ids or rate limiting.
- [Data model](docs/agents/data-model.md): read before changing a model, a relationship, an enum or a migration.
- [Authentication, sessions and MCP](docs/agents/auth-sessions-and-mcp.md): read before touching sign-in, sessions, cookies, Borderless, badges, the GitHub restore, `/users/me*`, MCP tokens or `/mcp`.
- [Applications and timeline](docs/agents/applications-and-timeline.md): read before touching applications, closing, drafts, cycles, the timeline, interview and report stage types, statistics, biweekly reports, feedback or the agenda.
- [Companies and platforms](docs/agents/companies-and-platforms.md): read before touching companies, platforms, publishing, company metrics and pages, flagged reports, platform insights or `/supports`.
- [CVs](docs/agents/cvs.md): read before touching master CVs, CV copies, tailoring, the keyword fit or the PDF and Markdown exports.
- [Jobs and the worker](docs/agents/jobs-and-worker.md): read before touching the job board, saved searches, drafts from a job, job sources, the scrapers or the taskiq worker.
- [Beta features](docs/agents/beta-features.md): read before adding a user-facing feature, gating a route or touching `/admin/features`.
- [Testing and the seed script](docs/agents/testing-and-seed.md): read before writing tests or fixtures, or changing what the seed script sends.
- [Operations](docs/agents/operations.md): read before touching the Dockerfile, a compose file, the deploy or an environment variable.
