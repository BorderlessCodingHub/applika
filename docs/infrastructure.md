# Applika.dev infrastructure

How the parts of Applika connect: where each part runs, who owns each account, and which parts exist
only on `develop` so far. It also lists the accounts that must move to the BorderlessCodingHub.

> **This document holds no password, token or key.** It only says where each secret is stored and
> who can reach it.

Legend:

- **to transfer**: an account in Brunno's or Luis's personal name that must move to Borderless.
- **to confirm**: not known from the repository; the owner confirms it.

Gathered on 2026-10-19 from the repository (`.github/workflows/`, `backend/app/config/settings.py`,
`backend/app/worker/`, `docker-compose.yml`, `cli/pyproject.toml`, `docs/adr/`) and the owner's answers.
Updated on 2026-12-18 with the owner's answers: production runs in Coolify on a Borderless server,
Postgres included, and the repository is on BorderlessCodingHub ([ADR-0034](adr/0034-deploy-through-coolify.md)).

---

## 1. The big picture

Production runs in Coolify (`https://coolify.applika.dev`) on a Borderless server, one Coolify
project with the API, the web, Postgres and Redis (section 5.1). Coolify's proxy (Traefik) receives
every request for `applika.dev` and routes it by path: `/api` goes to the API, everything else goes
to the frontend.

```mermaid
flowchart LR
    browser["Browser"]
    mcp["AI app<br/>(MCP client)"]

    subgraph coolify["Coolify · Borderless server"]
        traefik["Coolify proxy (Traefik)<br/>TLS: Let's Encrypt"]
        web["applika-app<br/>nginx + Next.js static export"]
        api["applika-api<br/>FastAPI + uvicorn"]
        redis[("applika-redis")]
        pg[("applika-pg<br/>PostgreSQL")]
        secrets[["Coolify environment"]]
    end

    github["GitHub OAuth App<br/>(Luis)"]
    discord["Discord feedback webhook<br/>(Brunno)"]

    browser -- "https://applika.dev/*" --> traefik
    mcp -- "https://applika.dev/api/mcp" --> traefik
    traefik -- "/api" --> api
    traefik -- "everything else" --> web
    browser -. "loads JS, then calls /api" .-> traefik
    api --> pg
    api --> redis
    api -- "login" --> github
    api -- "feedback" --> discord
    secrets -. "env vars" .-> api
```

| Part | Runs where | What it does |
|---|---|---|
| Traefik | Coolify's proxy | TLS termination (Let's Encrypt) and path routing for `applika.dev` |
| `web` | Coolify application `applika-app`, image `ghcr.io/borderlesscodinghub/applika:latest` | nginx serving the Next.js **static export**. No server-side rendering: the browser downloads the app and calls the API itself |
| `api` | Coolify application `applika-api`, image `ghcr.io/borderlesscodinghub/applika-api:latest` | FastAPI under the `/api` prefix. All business logic, auth, CV PDF rendering (RenderCV + Typst inside the container) |
| Redis | `applika-redis` in Coolify (`redis:7.2`), not public | Refresh-token / login state and the GitHub data cache |
| PostgreSQL | `applika-pg` in Coolify (`postgres:18-alpine`), not public | All persistent data |
| AI apps (MCP clients) | the user's machine or the app's own cloud | Call the hosted MCP server, `https://applika.dev/api/mcp`, with a token the user creates in Profile › MCP ([ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md)). They replace `applika-cli`, retired (section 9) |

## 2. How a request flows

The browser and the AI apps never talk to the database or Redis. Everything goes through the API.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant T as Traefik
    participant W as web (nginx)
    participant A as api (FastAPI)
    participant R as Redis
    participant P as PostgreSQL

    B->>T: GET https://applika.dev/dashboard
    T->>W: route (not /api)
    W-->>B: static HTML + JS
    B->>T: GET /api/applications (session cookies)
    T->>A: route /api
    A->>A: verify JWT access cookie (JWT_SECRET)
    A->>P: query the user's rows
    P-->>A: rows
    A-->>B: JSON
```

- The frontend's API address (`API_BASE_URL`) is **baked in at build time** by
  `frontend-cd.yaml`, so changing it means rebuilding the `web` image.
- The web and the API share the host `applika.dev`, so the session cookies (`__access`,
  `__refresh`) are sent to the API on every call.
- `ENVIRONMENT=PROD` hides `/api/openapi.json` and `/api/docs`.

## 3. Authentication

**In production today** GitHub OAuth is the only login ([ADR-0002](adr/0002-github-oauth-sole-login.md)), for both the web
and the CLI, as below. **Not in production yet**: Sign in with Borderless through OpenID Connect
replaces it ([ADR-0026](adr/0026-borderless-openid-connect-sign-in.md), amending ADR-0024 and ADR-0019): applika is a
confidential client of Borderless, the GitHub login goes, and GitHub only restores a pre-Borderless
account's data once. The flow, the token storage and the release are in section 10.5. The CLI and
every sign-in flow of its own are retired ([ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md)): the web is the only place to sign in, and AI apps
use an MCP token instead.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as api
    participant G as GitHub OAuth App
    participant R as Redis
    participant P as PostgreSQL

    B->>A: GET /api/auth/github/login
    A-->>B: redirect to GitHub
    B->>G: user authorises Applika
    G-->>B: redirect to GITHUB_REDIRECT_URI with a code
    B->>A: GET /api/auth/github/callback?code=...
    A->>G: exchange code (GITHUB_CLIENT_ID / SECRET)
    G-->>A: GitHub token + profile
    A->>P: create or update the user
    A->>R: store refresh state
    A-->>B: set __access / __refresh cookies, redirect to LOGIN_REDIRECT_URI
```

Until its retirement ([ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md)), the CLI (`applika login`) used the same GitHub OAuth App through a
hand-off: the API opened the login in the browser and the CLI received its tokens at the end. On
`develop` the hand-off is gone. The GitHub token the API keeps is encrypted with
`GITHUB_TOKEN_ENCRYPTION_KEY` (Fernet).

## 4. Database

| Item | Status |
|---|---|
| Engine | PostgreSQL 18 (`postgres:18-alpine`) |
| Management | `applika-pg`, a standalone PostgreSQL in the Coolify project (section 5.1), not public. The API connects through `DATABASE_URL`, which references the project shared variable `APPLIKA_ASYNC_PG` (section 5.1) |
| Provider / region / instance name | Coolify on a Borderless server; instance `applika-pg`; region **to confirm** |
| Owning account | **Borderless** |
| Access | Coolify's administrators; the API, through `DATABASE_URL` |
| Migrations | Automatic: Coolify runs `alembic upgrade head` as the API's post-deployment command (section 5) |
| Backup | **to confirm** (Coolify's backups of `applika-pg`: frequency, retention, how to restore). The repository has no backup routine |
| Schema rollback | `alembic downgrade <previous_revision>` inside the running API container, before an older image is deployed (that image does not know the newer revision, so its post-deployment `alembic upgrade head` would fail). GHCR keeps only `latest`: the previous image is built again from the previous code ([ADR-0034](adr/0034-deploy-through-coolify.md)) |

Migrations follow **expand first, code second**: a release ships an additive migration with code
that still works on the old schema; the code that uses the new objects ships in a later release,
after the migration ran. Upgrades never drop a column or table; retired ones are renamed `_old`, so
a downgrade restores the data.

## 5. Build and deploy

```mermaid
flowchart LR
    dev["Developer"] -- "merge develop → main" --> main["main branch<br/>BorderlessCodingHub/applika"]

    subgraph gha["GitHub Actions"]
        bcd["backend-cd.yaml"]
        fcd["frontend-cd.yaml"]
    end

    main --> bcd
    main --> fcd
    bcd -- "GITHUB_TOKEN" --> ghcr[("GHCR<br/>applika-api · applika")]
    fcd -- "GITHUB_TOKEN" --> ghcr

    bcd -- "deploy API<br/>COOLIFY_API_TOKEN" --> coolify["Coolify"]
    fcd -- "deploy API<br/>COOLIFY_API_TOKEN" --> coolify
    coolify -- "pulls latest" --> ghcr
    coolify -- "post-deployment command:<br/>alembic upgrade head" --> api["api container"]
```

1. A merge to `main` makes GitHub Actions build the images and push them to GHCR
   (`ghcr.io/<owner>/applika-api:latest` for the API, `ghcr.io/<owner>/applika:latest` for the
   frontend). Only `latest` is kept: the job deletes untagged versions after each push.
2. A deploy job per resource calls Coolify's deploy API with its UUID; Coolify pulls `latest` and
   restarts it. The backend has three optional jobs (API, worker, scheduler), each skipped when its
   UUID variable is unset; the frontend has one, optional the same way.
3. Coolify runs `alembic upgrade head` in the new API container as its post-deployment command,
   right after the rolling update. Only the API carries it: the worker and scheduler never run
   Alembic. Between steps 2 and 3, the new code already serves against the old schema for a few
   seconds; that is why migrations ship expand first. The command's output is only in the
   deployment's debug log in Coolify: check it after a release that ships a migration.
4. Nothing publishes `applika-cli` since [ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md): `cli-cd.yaml` is removed, and no version is
   published or supported, 0.1.x included.

CI runs on every PR: `backend-ci.yaml` (ruff, pytest) and `frontend-ci.yaml` (lint, unit tests,
build, and Playwright e2e against the real stack from `docker-compose.e2e.yml`). `cli-ci.yaml` left
with the CLI's source ([ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md)).

| Item | Status |
|---|---|
| Hosting | Coolify (section 5.1) on a **Borderless** server |
| Server owner | **Borderless** |
| Access | Coolify's administrators |
| Image registry | GitHub Container Registry, `latest` only |

### 5.1 Coolify

Coolify (`https://coolify.applika.dev`, version 4.7) runs the production stack on a Borderless
server (`localhost` in Coolify). Everything lives in one project, **Applika**, environment `production`.
Coolify's proxy (Traefik) routes the domains and issues the certificates.

```mermaid
flowchart LR
    browser["Browser / AI app (MCP)"] --> proxy["Coolify proxy"]

    subgraph prj["Coolify project Applika · production"]
        app["applika-app<br/>ghcr.io/…/applika:latest"]
        api["applika-api<br/>ghcr.io/…/applika-api:latest"]
        pg[("applika-pg<br/>postgres:18-alpine")]
        redis[("applika-redis<br/>redis:7.2")]
    end

    proxy -- "applika.dev/api" --> api
    proxy -- "applika.dev" --> app
    api -- "APPLIKA_ASYNC_PG" --> pg
    api -- "APPLIKA_REDIS<br/>ACL user applika" --> redis
```

| Resource | Kind | UUID | Configuration |
|---|---|---|---|
| `applika-api` | Application, Docker image `ghcr.io/borderlesscodinghub/applika-api:latest` | `xdqutixwopha4sffdeqp8rpa` | Domains `https://applika.dev/api`, `https://www.applika.dev/api`; redirect to non-www; port 8000; start command from the image (`uvicorn`); post-deployment command `alembic upgrade head`; health check off |
| `applika-app` | Application, Docker image `ghcr.io/borderlesscodinghub/applika:latest` | `oo7rcg6j3gnjisud5it5vpem` | Domains `https://applika.dev`, `https://www.applika.dev`; redirect to non-www; port 80; no environment variables (`API_BASE_URL` is baked in at build time, section 6.1); health check off |
| `applika-pg` | Standalone PostgreSQL, `postgres:18-alpine` | `m3zregpieutzglqxsyb59bra` | Database `applika`, user `postgres`; not public |
| `applika-redis` | Standalone Redis, `redis:7.2` | `dkfscsf1yewx2fwr3c5lsscb` | Not public; ACL user `applika` (below) |

The UUIDs are what the CD workflows deploy (`COOLIFY_API_UUID`, `COOLIFY_FRONTEND_UUID`, section
6.1). A deploy is `POST <COOLIFY_URL>/api/v1/deploy?uuid=<uuid>&force=false` with a Coolify API token
that has the `deploy` permission as a Bearer header.

**API environment.** The API's runtime variables are the ones in section 6.2, set on `applika-api`
in Coolify (normal and preview copies), plus `ACCOUNT_LINK_REDIRECT_URI`. `DEVICE_VERIFICATION_URI`
and `CLI_MANUAL_REDIRECT_URI` are still set there, but no code reads them since [ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md) (the settings
ignore unknown variables): remove them when convenient. The two connection strings are not typed on the API: they reference
**project shared variables**, so the database and Redis credentials live in one place:

| API variable | Value | Shared variable holds |
|---|---|---|
| `DATABASE_URL` | `{{ project.APPLIKA_ASYNC_PG }}` | `postgresql+asyncpg://` URL to `applika-pg` over its internal hostname (the UUID), port 5432 |
| `REDIS_URL` | `{{ project.APPLIKA_REDIS }}` | `redis://applika:…@` URL to `applika-redis` over its internal hostname (the UUID), port 6379, db 0 |

**Redis ACL user.** Coolify's `REDIS_USERNAME` field only shapes the connection URL it shows; it does
not create the user in Redis, which then refuses `applika` with `invalid username-password pair`
(the API logs `rate_limit_unavailable` and `Session store unavailable`). The user is created by the
resource's custom Redis configuration:

```
user applika on #<sha256 of REDIS_PASSWORD> ~* &* +@all
```

Only the SHA-256 hash of the password is stored, never the password. When the password rotates,
update this hash, `APPLIKA_REDIS`, then restart Redis and the API. Through Coolify's API (or MCP),
`redis_conf` must be sent base64-encoded. The `default` user stays enabled with the same password:
Coolify sets it with `--requirepass` and its health check signs in with it. The application only
uses `applika`.

**Migrations.** `applika-api`'s post-deployment command, `alembic upgrade head`, runs inside the new
container after the rolling update (section 5, step 3). It must stay only that command: the image
already starts `uvicorn`, so a second one there fails on port 8000. Its output is only in the
deployment's debug log.

## 6. Secrets and configuration

There is no Vault, Doppler or Vercel. Secrets live in two places.

```mermaid
flowchart LR
    subgraph ghs["GitHub Secrets (main repo)"]
        dh["COOLIFY_API_TOKEN"]
    end
    subgraph ds["Coolify environment (applika-api)"]
        rt["DATABASE_URL · REDIS_URL · JWT_SECRET<br/>GITHUB_* · DISCORD_FEEDBACK_WEBHOOK<br/>public URLs"]
    end
    dh --> cd["deploy (CD)"]
    rt --> api["api service"]
```

### 6.1 GitHub Secrets (Settings → Secrets and variables → Actions, main repository)

One secret and six variables. Images go to GHCR with the workflow's own `GITHUB_TOKEN`
(`packages: write`), so they need no stored credential. Nothing publishes `applika-cli` to PyPI
since [ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md).

| Name | Kind | Purpose | Used in |
|---|---|---|---|
| `COOLIFY_API_TOKEN` | secret | Coolify API token with the `deploy` permission | `backend-cd.yaml`, `frontend-cd.yaml` |
| `COOLIFY_URL` | variable | Coolify base URL, e.g. `https://coolify.example.com` | `backend-cd.yaml`, `frontend-cd.yaml` |
| `COOLIFY_API_UUID` | variable | UUID of the Coolify API resource (`applika-api`); its deploy job is skipped when unset | `backend-cd.yaml` |
| `COOLIFY_WORKER_UUID` | variable | UUID of the Coolify taskiq worker resource (`applika-api`); its deploy job is skipped when unset | `backend-cd.yaml` |
| `COOLIFY_SCHEDULER_UUID` | variable | UUID of the Coolify taskiq scheduler resource (`applika-api`); its deploy job is skipped when unset | `backend-cd.yaml` |
| `COOLIFY_FRONTEND_UUID` | variable | UUID of the Coolify resource running `applika`; its deploy job is skipped when unset | `frontend-cd.yaml` |
| `API_BASE_URL` | variable | Baked into the frontend image at build time | `frontend-cd.yaml` |

### 6.2 Runtime environment (Coolify, `applika-api`)

Set on the `applika-api` resource in Coolify, normal and preview copies (section 5.1); `DATABASE_URL`
and `REDIS_URL` reference the project shared variables. Access: Coolify's administrators.

| Variable | What it is |
|---|---|
| `DATABASE_URL` | Postgres connection |
| `REDIS_URL` | Redis connection |
| `JWT_SECRET` | signs the session JWTs |
| `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_REDIRECT_URI` | GitHub OAuth (one-shot data restore) |
| `DISCORD_FEEDBACK_WEBHOOK` | Discord webhook that receives user feedback (feedback only, not reports) |
| `CORS_ORIGINS`, `WEB_SIGNIN_URI` | public URLs |
| `ENVIRONMENT=PROD` | configuration |

From the Borderless sign-in release (section 10.5), on the API service (the worker and the scheduler
share its environment):

| Variable | What it is |
|---|---|
| `BORDERLESS_ISSUER` | Borderless's OpenID Connect issuer, `https://api.borderlesscoding.com/api/auth` (https in PROD) |
| `BORDERLESS_CLIENT_ID` | applika's client id at Borderless |
| `BORDERLESS_CLIENT_SECRET` | applika's client secret at Borderless (a Coolify environment value only, never git) |
| `BORDERLESS_REDIRECT_URI` | `https://applika.dev/api/auth/borderless/callback`, exactly the address registered at Borderless |
| `BORDERLESS_TOKEN_ENCRYPTION_KEY` | Fernet key for the Borderless refresh token (Postgres) and access token (Redis); back it up with the Coolify environment: losing it ends every web session at its next membership check |
| `WEB_SIGNIN_URI` | the web sign-in page, `https://applika.dev/login`, where every sign-in ends |

Without the issuer, the client id, the secret or the key the API still boots, and the sign-in sends
the browser back with `?error=AUTH-1018`. `BORDERLESS_API_URL` and the per-email sign-in limit of the
password era are gone.

## 7. Domain and TLS

| Item | Status |
|---|---|
| Domain | `applika.dev` (site) and `applika.dev/api` (API; the MCP server at `applika.dev/api/mcp`) |
| Registrar | **Hostinger** |
| Registration owner | **Luis** (personal). **to transfer** |
| DNS | **Hostinger** (same account as the registration) |
| TLS | Let's Encrypt, issued and renewed by Coolify's proxy (Traefik). The e-mail of the certificates' Let's Encrypt account: **to confirm** |

## 8. Third-party services

| Service | Use | Provider | Owning account |
|---|---|---|---|
| Login | Only login for the web and the CLI ([ADR-0002](adr/0002-github-oauth-sole-login.md)) | GitHub OAuth App | **Luis** (personal). **to transfer** to the Borderless org |
| Login (not in production yet) | Sign in with Borderless: applika's OpenID Connect client at Borderless (confidential, PKCE S256, `client_secret_basic`), the membership claim for the BASE and PSP badges (section 10.5) | Borderless (`api.borderlesscoding.com`) | **Borderless** registered the client on the owner's request; its only redirect URI is `https://applika.dev/api/auth/borderless/callback`. The secret lives only in the Coolify environment of `applika-api` |
| Feedback | Users' feedback (`POST /api/feedbacks`) is posted to Discord by the `DISCORD_FEEDBACK_WEBHOOK` webhook (none received so far). Reports do not use this webhook (section 10.4) | Discord | **Brunno** (personal). **to transfer** |
| CV PDF | RenderCV + Typst inside the API container | local | no account |
| E-mail | None: the product sends no e-mail | — | — |
| Analytics | None: the cookie policy states there are no analytics cookies | — | — |
| AI APIs | None: fit score and tailoring are computed in the backend, without an LLM | — | — |

## 9. CLI (retired)

`applika-cli` is retired for the hosted MCP server ([ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md)). AI apps use Applika through
`https://applika.dev/api/mcp` with a token from Profile › MCP.

| Item | Status |
|---|---|
| Package | `applika-cli` on **PyPI** (not npm): `pypi.org/project/applika-cli`. No version is published or supported, 0.1.x included |
| Publishing | None since [ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md): `cli-cd.yaml` is removed |
| Source, tests, CI and gate | Removed from the repository in the sunset release: `cli/`, `cli-ci.yaml` and its `make` gate. Git history keeps them, `cli/CHANGELOG.md` included |
| API | The sunset release deletes every route, field and page only the CLI used. An installed copy gets "not found" when it signs in and fails its next renewal, within 15 minutes, with no message |
| PyPI owner | **Luis** (personal). Nothing is published there any more (section 11) |

## 10. On `develop` only (not in production yet)

These parts exist in the code on the `develop` branch but **do not run in production** today. New
user-facing features start in **beta**: only users on a feature's beta list see it, and an admin
releases it to everyone from `/admin/features` ([ADR-0018](adr/0018-beta-features-registry-and-allowlist.md)). Nothing on this list is deployed yet.

### 10.1 What each piece needs

| Piece | What it is | Depends on | Infrastructure it will need |
|---|---|---|---|
| Beta features registry | `features` table, beta lists, `/admin/features` ([ADR-0018](adr/0018-beta-features-registry-and-allowlist.md)). Gates the two beta features below | Postgres | Release migration only |
| **CVs** (beta, key `cvs`) | CV builder: base CVs, tailored CVs, PDF export ([ADR-0011](adr/0011-server-side-cv-pdf-rendercv.md)) | API, Postgres | Nothing new (RenderCV + Typst ship in the API image) |
| **Jobs** (beta, key `jobs`) | Job board: hourly collection of remote jobs, saved searches, fit score against the user's CV ([ADR-0017](adr/0017-keyword-tailoring-and-fit-score.md)) | the **worker**, the **scheduler**, Redis, Postgres | APIs Himalayas and RemoteOK (public, no account); env `JOBS_*` |
| Worker (taskiq) | Background tasks, same image as the API ([ADR-0016](adr/0016-taskiq-worker-for-background-jobs.md)). Exists **for the Jobs feature** | Redis (queue `applika:tasks`), Postgres | A Coolify resource running the API image; the CD deploys it when `COOLIFY_WORKER_UUID` is set |
| Scheduler (taskiq) | Enqueues `ingest_jobs` on `JOBS_INGEST_CRON` (hourly). Exactly one runs | Redis | A Coolify resource running the API image; the CD deploys it when `COOLIFY_SCHEDULER_UUID` is set |
| Rate limiter | Per-user limit with IP fallback, fixed window in Redis ([ADR-0015](adr/0015-redis-api-rate-limiter.md)) | Redis | env `RATE_LIMIT_*`, `FORWARDED_ALLOW_IPS` (Traefik as trusted proxy) |
| Device sessions | List and revoke devices in Profile › Devices ([ADR-0019](adr/0019-device-sessions-and-cli-oauth.md)). The CLI sign-in it added (PKCE and device code) is retired with the CLI ([ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md)) | Redis, Postgres | Nothing new |
| Hosted MCP server | `POST /api/mcp`: AI apps use Applika with a token the user creates in Profile › MCP, scoped read, write or delete; not gated; replaces `applika-cli` ([ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md)) | API, Redis, Postgres | Nothing new (the same API service) |
| Discord account link and report routing | User connects Discord on the profile; reports go to the Discord servers configured in the admin panel that the user is a member of ([ADR-0008](adr/0008-discord-linked-account.md), [ADR-0013](adr/0013-discord-connection-and-report-webhook-routing.md)) | Discord Application, the report webhooks configured at `/admin` | env `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, `DISCORD_LINK_REDIRECT_URI`, `DISCORD_TOKEN_ENCRYPTION_KEY`, `ACCOUNT_LINK_REDIRECT_URI`; Discord Application on Luis's personal account (**to transfer**) |

### 10.2 Target topology

What the stack looks like once the `develop` work ships. Dashed parts are the new ones.

```mermaid
flowchart LR
    browser["Browser"] --> traefik["Coolify proxy (Traefik)"]
    mcp["AI app<br/>(MCP client)"]:::new --> traefik

    subgraph coolify["Coolify · Borderless server"]
        traefik -- "/api" --> api["api"]
        traefik --> web["web"]
        api --> redis[("Redis")]
        sched["scheduler<br/>(taskiq)"]:::new
        worker["worker<br/>(taskiq)"]:::new
        sched -- "enqueue ingest_jobs<br/>hourly" --> redis
        api -- "enqueue recompute_fit<br/>on CV save" --> redis
        redis -- "queue applika:tasks" --> worker
        pg[("applika-pg")]
    end

    api --> pg
    worker --> pg
    worker -- "fetch jobs" --> boards["Himalayas · RemoteOK"]:::new
    api -- "account link" --> dapp["Discord Application"]:::new
    api -- "report, only to the configured<br/>servers the user is in" --> dwh["Discord servers<br/>(webhooks set in /admin)"]:::new

    classDef new stroke-dasharray: 5 5
```

### 10.3 The Jobs feature and the worker

The worker exists for the Jobs feature: shipping Jobs means shipping the worker and the scheduler.

```mermaid
sequenceDiagram
    autonumber
    participant S as scheduler
    participant R as Redis
    participant W as worker
    participant J as Himalayas / RemoteOK
    participant P as PostgreSQL
    participant A as api
    participant U as Beta user

    S->>R: enqueue ingest_jobs (JOBS_INGEST_CRON, hourly)
    R->>W: deliver task
    W->>R: take lock applika:jobs:ingest:lock (one run at a time)
    W->>J: fetch recent jobs (JOBS_LOOKBACK_DAYS)
    J-->>W: listings
    W->>P: upsert jobs, record the run on job_sources, drop jobs past JOBS_RETENTION_DAYS
    W->>R: release lock
    U->>A: save base CV
    A->>R: enqueue recompute_fit(base_cv_id)
    R->>W: deliver task
    W->>P: write fit scores
    U->>A: GET /api/jobs (require_feature jobs)
    A->>P: jobs + fit scores
    A-->>U: ranked jobs
```

- An admin can also start a collection by hand (`POST /api/admin/jobs/runs`).
- The worker writes only jobs, sources and fit scores. It never touches applications or CVs.
- The worker never runs Alembic. In the compose stacks it starts after the API, once the migration
  ran; in Coolify its deploy job runs beside the API's, so worker code ships expand first too.

### 10.4 Discord account link and reports

Feedback and reports are two different paths:

- **Feedback** goes to the single `DISCORD_FEEDBACK_WEBHOOK` (Brunno's Discord). It is in production.
- **Reports** never use that webhook. They depend on the Discord App integration (account link) and
  on the report webhooks an admin configures in the admin panel (`/api/admin/discord-webhooks`):
  one webhook per Discord server, optionally limited to some role ids.

When a user submits a report (`POST /api/reports`), the backend:

1. checks whether the user connected their account with Discord; if not, the report is saved and
   posted nowhere;
2. uses the stored (encrypted) refresh token to get a fresh access token from the Discord App, and
   lists the servers (guilds) the user is in;
3. loads the report webhooks configured for those servers;
4. for a webhook limited by roles, keeps it only if the user has one of those roles in that server;
5. posts the report to every webhook left, mentioning the user.

The access token, the server ids and the role ids are read fresh on every report and never stored.

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant A as api
    participant P as PostgreSQL
    participant D as Discord App (OAuth)
    participant H as Report webhooks

    Note over A,H: Admin configured webhooks per server<br/>(optional role ids) in /admin
    U->>A: POST /api/reports
    A->>P: save report, load Discord connection
    alt no Discord connection
        A-->>U: saved, posted nowhere
    else connected
        A->>D: refresh token → access token
        A->>P: store the rotated refresh token (encrypted)
        A->>D: list the user's servers
        A->>P: webhooks configured for those servers
        opt webhook limited by roles
            A->>D: user's roles in that server
        end
        A->>H: post the report (servers the user is in, roles match)
        A-->>U: saved
    end
```

```mermaid
flowchart LR
    fb["Feedback<br/>POST /api/feedbacks"] --> fwh["DISCORD_FEEDBACK_WEBHOOK<br/>(Brunno's Discord)"]
    rp["Report<br/>POST /api/reports"] --> chk{"Discord<br/>connected?"}
    chk -- "no" --> none["saved, not posted"]
    chk -- "yes" --> guilds["user's servers<br/>(Discord App)"]
    guilds --> match{"server configured in /admin?<br/>roles match, if limited?"}
    match -- "yes" --> rwh["post to that server's webhook"]
    match -- "no" --> skip["skip that server"]
```

### 10.5 Sign in with Borderless (OpenID Connect)

[ADR-0026](adr/0026-borderless-openid-connect-sign-in.md), PRD 0020. Applika never sees a Borderless password.

- `GET /api/auth/borderless/login` sends the browser to Borderless's authorize endpoint (from the
  issuer's discovery document) with a fresh `state` (a random UUID), a `nonce` and a PKCE S256
  challenge. The attempt lives ten minutes in Redis (`applika:borderless:login:<state>`), single use,
  with the target to redirect to after sign-in (the web sign-in page), bound to the browser by
  applika's own HttpOnly `__applika_login` cookie. It sends no `prompt` (a Borderless browser
  session makes it one click). The CLI's sign-ins through Borderless are retired ([ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md)).
- `GET /api/auth/borderless/callback` checks the cookie, the `state`, the stored target (checked again
  against the allowed targets; any other is refused, never followed, and no query value decides it)
  and `iss`, exchanges the code with HTTP Basic, the verifier and the redirect URI, and verifies the
  id_token (EdDSA, issuer, audience, expiry, nonce). It redirects to the stored target with a
  `borderless` session and its cookies. A refusal lands on `/login?error=<code>`. The request log
  writes the callback's query as `?[redacted]`.
- One Borderless grant per user. The **refresh token** lives only in Postgres
  (`borderless_accounts.encrypted_refresh_token`), Fernet-encrypted, rotated on every use. The
  **access token** never enters Postgres: it lives Fernet-encrypted in Redis
  (`applika:borderless:access:<user_id>`), expiring with the token (about an hour). Its presence means
  the membership read is current.
- The membership (`borderless_membership` in the id_token: BASE, PSP) is re-read when the Redis key is
  gone, at a session refresh or a member-gated request (the reports): about one Borderless call per
  hour per active user. No scheduled job. Borderless slow or down never ends a session.
- `invalid_grant` (30 days after the sign-in, or access revoked): every web session of the user ends
  `borderless_revoked` and the web asks for a new sign-in (AUTH-1049).
- The user's last session ending (logout, device revocation, account deletion) revokes the refresh
  token at Borderless, best effort, after answering. The Borderless browser session is never touched.
- The E2E stack and local runs use the fake Borderless, its own FastAPI project in `fake-auth/`
  ([ADR-0030](adr/0030-fake-auth-project-tests-over-http.md); `python -m fake_auth`, synthetic accounts
  in `fake-auth/data/accounts.json`): the E2E service `borderless-fake` runs it from its own test-only
  image (`applika-e2e-borderless-fake`, built from `fake-auth/Dockerfile`), never the API image (issuer
  `http://borderless-fake:8081/api/auth`, the browser reaches it at `http://127.0.0.1:8181`, access
  tokens of 2 seconds), locally the service `borderless-fake` of the root `docker-compose.yml`, from the
  same Dockerfile as `applika-borderless-fake` (issuer `http://borderless-fake:8081/api/auth`, the browser
  reaches it at `http://127.0.0.1:8081`; the API's Borderless settings default to it, and `.env` overrides
  them to use a real provider). Locally it runs with `--page dev`: its sign-in page is the dev page, one
  card per made-up person of `fake-auth/data/dev-accounts.json`; the E2E stack and the backend tests keep
  today's page. Both publish its port on `127.0.0.1` only: its `/__fake` controls are
  unauthenticated. The backend integration tests reach the same fake over HTTP, in a test container
  testcontainers builds from `fake-auth/Dockerfile` and starts once per run (`applika-fake-auth:test`,
  issuer `http://borderless.test/api/auth`, reset before each test that uses it); the backend unit tests
  never start or call it, they answer Borderless with canned replies. Backend CI builds that image too.
  The real Borderless lists only the production redirect URI, so nothing but production reaches it.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as api
    participant R as Redis
    participant P as PostgreSQL
    participant BL as Borderless (OpenID Connect)

    B->>A: GET /api/auth/borderless/login
    A->>BL: discovery (cached)
    A->>R: attempt: state (UUID) → verifier, nonce, cookie hash, redirect target (10 min)
    A-->>B: 307 authorize URL + __applika_login cookie
    B->>BL: sign in (no prompt)
    BL-->>B: 307 /api/auth/borderless/callback?code&state&iss
    B->>A: callback (with the cookie)
    A->>R: consume the attempt (single use), check its redirect target
    A->>BL: POST /oauth2/token (Basic, code, verifier, redirect_uri)
    BL-->>A: access token, refresh token, id_token
    A->>A: verify the id_token (EdDSA, iss, aud, exp, nonce)
    A->>P: bind the account, refresh token (encrypted), badge from the claim
    A->>R: access token (encrypted, EX expires_in)
    A-->>B: 307 to the stored target: /login + session cookies

    Note over A,BL: Later, at a session refresh or a member-gated request
    A->>R: access token present?
    alt present
        A-->>B: go on, no Borderless call
    else gone (about once an hour)
        A->>BL: POST /oauth2/token grant_type=refresh_token
        alt ok
            A->>P: rotated refresh token + badge from the claim
            A->>R: new access token
        else invalid_grant
            A->>P: web sessions end borderless_revoked, needs_reconnect
            A-->>B: web: 401 AUTH-1049
        else slow or failing
            A-->>B: go on with the badges as last read
        end
    end
```

**Release** (plan 0020 `## Release`): the revision `f823e8c34e01` ships with its code, together with
the Borderless sign-in of PRD 0018, in one human release from `develop` to `main`. Set the six
variables of section 6.2 on the API service before the push; the deploy then runs `alembic upgrade
head` through the API's post-deployment command, as for every release.

## 11. Accounts to transfer

Every account still in Brunno's or Luis's personal name. Done: the repository and its GitHub
secrets are on BorderlessCodingHub (`BorderlessCodingHub/applika`), and production, Postgres
included, runs in Coolify on a Borderless server.

```mermaid
flowchart LR
    subgraph luis["Luis (personal)"]
        l1["Hostinger: domain, DNS"]
        l3["GitHub OAuth App"]
        l4["PyPI applika-cli<br/>(retired, nothing published)"]
        l5["Discord Application<br/>(develop only, reports)"]
    end
    subgraph bl["Borderless"]
        o1["OpenID Connect client of applika<br/>(not in production yet)"]
    end
    subgraph brunno["Brunno (personal)"]
        b2["Discord feedback webhook"]
    end
    luis --> bch["BorderlessCodingHub"]
    brunno --> bch
```

| Account | Owner today | Destination | Status |
|---|---|---|---|
| GitHub OAuth App (login) | Luis (personal) | BorderlessCodingHub org | to transfer |
| Discord Application (account link, develop only) | Luis (personal) | Borderless | to transfer |
| Discord of the feedback webhook | Brunno (personal) | Borderless Discord | to transfer |
| Domain registration `applika.dev` (Hostinger) | Luis (personal) | Borderless | to transfer |
| DNS (Hostinger) | Luis (personal) | Borderless | to transfer |
| PyPI `applika-cli` (retired: nothing published since [ADR-0028](adr/0028-retire-cli-for-hosted-mcp.md)) | Luis (personal) | Borderless PyPI organisation | to transfer |
| Borderless OpenID Connect client of applika (client id, secret, redirect URI) | Borderless, registered on the owner's request | stays with Borderless; the owner asks Borderless for any change (a new redirect URI, a new secret) | nothing to transfer |

Repository notes:

- `github.com/luis0ares/applika` is Luis's personal fork, used for development. It is not the
  production repository.
- `ProgramadoresSemPatria/applika` is the old repository: archive it, or leave a notice in its
  README pointing to `BorderlessCodingHub/applika`.
