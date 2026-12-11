# Applika.dev

A job application tracker for active job seekers. Log every application,
follow its timeline (interviews, offers, denials), see your statistics and
agenda, and file biweekly reports — from the web or from your AI assistant.

**Use it:** <https://applika.dev> · **AI assistants:** the Applika MCP server, <https://applika.dev/mcp>

## What's in this repository

| Folder | What it is | Stack |
|---|---|---|
| [`backend/`](backend/README.md) | The API and its background worker | Python 3.14, FastAPI, PostgreSQL, Redis, taskiq |
| [`frontend/`](frontend/README.md) | The web app | Next.js 16 (static export), React 19, Tailwind 4 |
| [`docs/`](docs/) | Product requirements, architecture decisions, plans, infrastructure | |

## Run it locally

You need Docker. Everything else runs in containers.

```bash
cp .env.example .env
make up-build           # api, web, worker, scheduler, Postgres, Redis and a fake Borderless
```

- Web app: <http://127.0.0.1:8080>
- API docs: <http://127.0.0.1:8000/api/docs>

Sign-in goes through [Borderless](https://borderlesscoding.com). Locally, the
stack's fake Borderless (`borderless-fake`, on <http://127.0.0.1:8081>) stands
in for it: the API points at it by default, so "Sign in with Borderless"
opens the fake's dev page, one card per made-up person of the dev roster in
`fake-auth/data/dev-accounts.json`. One click signs that person in; the page
asks every time, so switching person is one click too, and each card's menu
changes the person's membership, email check or refusal for the run (the fake
is its own project, `fake-auth/`). To use a real OAuth server instead, set the
`BORDERLESS_*` values in `.env` (see `.env.example`); they override the fake.

```bash
make stop               # stop the stack, keep the data
docker compose down -v  # remove everything, database included
make help               # every target
```

### Working on the web app

The web app is a static export, so the stack only shows a frontend change
after a rebuild. For a fast loop, run the frontend on your machine instead:

```bash
docker compose up -d --wait api worker scheduler borderless-fake
cd frontend && pnpm install && pnpm dev     # http://127.0.0.1:8080
```

"Sign in with Borderless" still opens the fake's dev page with the cards of
`fake-auth/data/dev-accounts.json`.

Set `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000/api` in `frontend/.env.local`.

### Behind a tunnel or a custom domain

Set the public URLs in `.env` together — `API_BASE_URL`, `CORS_ORIGINS`,
`WEB_SIGNIN_URI`, `BORDERLESS_REDIRECT_URI` and the others listed in
`.env.example` — then rebuild with `make up-build`.

## Beta features

New features start in beta and are visible only to the users on their beta
list (admins see them too). Today: the CV builder (`cvs`) and the job board
(`jobs`). Manage them in the web app at **Admin → Features**. Releasing one to
everyone is a click there, not a deploy.

## Checks before a pull request

```bash
make full-gate      # secrets scan, then backend, frontend and end-to-end tests
```

Or one part at a time: `make api-gate`, `make front-gate`, `make e2e-gate`,
`make leaks`.

Work goes to `develop`; merging `develop` into `main` is a release.
Database migrations never drop a column or table
([ADR-0005](docs/adr/0005-non-destructive-migrations.md)).

## Documentation

- [docs/infrastructure.md](docs/infrastructure.md) — how production fits together
- [docs/prd/](docs/prd/) — product requirements ([0000](docs/prd/0000-product-vision.md) is the vision)
- [docs/adr/](docs/adr/) — architecture decisions
- [docs/plan/](docs/plan/) — technical plans per feature
- [docs/error-codes.md](docs/error-codes.md) — every API error code
- Changelog: [backend](backend/CHANGELOG.md). The command-line client
  `applika-cli` was retired for the MCP server
  ([ADR-0028](docs/adr/0028-retire-cli-for-hosted-mcp.md)); its source and
  changelog stay in git history.

See also [CONTRIBUTORS.md](CONTRIBUTORS.md) and [SECURITY.md](SECURITY.md).
