# Operations

Read this before changing the Docker image, the compose files, the deploy or an environment variable.

## Docker
```bash
# Start the API, the worker, the scheduler, PostgreSQL and Redis
# (backend/docker-compose.yml)
docker compose up --build

# Migrate by hand in the running container (the compose `backend` service
# already runs `alembic upgrade head` before uvicorn on every start)
docker exec applika.dev-api alembic upgrade head
```

The full local stack (web :8080, API :8000, the fake Borderless :8081) is
`make up` from `applika/` (the root `docker-compose.yml`).

The image's `CMD` (`backend/Dockerfile`) runs uvicorn only. Every compose
file (`backend/docker-compose.yml`, the root `docker-compose.yml` and
`docker-compose.e2e.yml`) runs `alembic upgrade head && uvicorn`. Production
migrates through Coolify (ADR-0034, [Deploy](#deploy)).

## Deploy

- **Deploy**: compose runs `worker` and `scheduler` from the backend image,
  the API's environment, after `api` is healthy (the migration ran); they
  never run Alembic. In Coolify, only the API resource runs `alembic upgrade
  head`, as its post-deployment command. CD pushes `ghcr.io/<owner>/applika-api:latest`
  and asks Coolify to redeploy the API, worker and
  scheduler, one job each, skipped when `vars.COOLIFY_API_UUID`,
  `vars.COOLIFY_WORKER_UUID` or `vars.COOLIFY_SCHEDULER_UUID` is unset. `taskiq worker` starts **2 processes** by default
  (`--workers`).

## Proxy and rate limits

- **Traefik + `FORWARDED_ALLOW_IPS`**: production runs behind Coolify's
  proxy, Traefik (`docs/infrastructure.md` at the repo root).
  `FORWARDED_ALLOW_IPS` must hold Traefik's address or subnet or every
  anonymous request looks like it comes from Traefik
  itself, and shares one IP bucket. Deploy order (plan 0011 `## Release`):
  raise `RATE_LIMIT_AUTH`, set `FORWARDED_ALLOW_IPS`, confirm the request
  log's `client_ip` shows real, varying addresses, then drop the raise.
- **Compose stacks raised**: the root `docker-compose.yml` and
  `docker-compose.e2e.yml` set `RATE_LIMIT_DEFAULT`/`RATE_LIMIT_AUTH` far
  above anything a dev session, the seed script or the E2E suite would hit,
  so the limiter stays wired up (still on) without either ever seeing a
  429.

## Environment Variables

Required:
- `DATABASE_URL`: postgresql+asyncpg://user:pass@host:port/db
- `BORDERLESS_ISSUER` (https in PROD), `BORDERLESS_CLIENT_ID`, `BORDERLESS_CLIENT_SECRET` (an environment value only, never git) and `BORDERLESS_TOKEN_ENCRYPTION_KEY` (Fernet): the sign-in answers `?error=AUTH-1018` until all four are set (ADR-0026); the API still boots

Optional (with defaults):
- `ENVIRONMENT`: PROD | DEV | TEST (default: DEV)
- `JWT_SECRET`: JWT signing secret (default: changeme placeholder)
- `JWT_ALGORITHM`: HS256 (default)
- `ACCESS_TOKEN_EXPIRE_MINUTES`: 15 (default)
- `GITHUB_REDIRECT_URI`: OAuth callback URL
- `REFRESH_TOKEN_EXPIRE_DAYS`: a session ends this many days after its last refresh (sliding, default: 7)
- `Settings` has `extra='ignore'`: a leftover environment value is harmless
- `SESSION_HISTORY_DAYS`: ended devices stay listed this long (default 30); older rows are kept, not shown
- `MCP_TOKEN_IDLE_DAYS`: an MCP token ends this long after its last use on `/mcp` (default 90, ADR-0028)
- `REDIS_URL`: Redis connection URL (default: redis://localhost:6379/0)
- `CV_PDF_RENDER_TIMEOUT_SECONDS`: wall-clock ceiling for one CV PDF render (default: 30); past it the request is a 500
- `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET`: the GitHub OAuth app of the restore (default unset → 503)
- `BORDERLESS_REDIRECT_URI` (default `http://127.0.0.1:8000/api/auth/borderless/callback`; https in PROD when the issuer is set; must equal the URI registered at Borderless), `BORDERLESS_TIMEOUT_SECONDS` (5.0), `BORDERLESS_REFRESH_TIMEOUT_SECONDS` (3.0, the membership refresh at a session refresh or a gated request), `BORDERLESS_LOGIN_TTL_SECONDS` (600, one sign-in attempt), `BORDERLESS_DISCOVERY_TTL_SECONDS` (3600)
- `WEB_SIGNIN_URI`: the web sign-in page every sign-in ends on (`?error=<code>` on a refusal; default `http://127.0.0.1:8080/login`)
- `DISCORD_FEEDBACK_WEBHOOK`: Discord webhook for user feedback
- `ACCOUNT_LINK_REDIRECT_URI`: the profile page the GitHub restore callback
  redirects back to (default `http://127.0.0.1:8080/profile`)
- `ACCOUNT_LINK_STATE_TTL_SECONDS`: TTL of the account-link CSRF nonce in
  Redis (default: 600)
- `CORS_ORIGINS`, `CORS_HEADERS`, `CORS_METHODS`: CORS configuration
- `RATE_LIMIT_ENABLED`: on/off switch for the API rate limiter (see
  ADR-0015, default `True`), read on every request
- `RATE_LIMIT_DEFAULT`: requests per window on every route outside
  `/auth/*` (default `120`)
- `RATE_LIMIT_AUTH`: requests per window on `/auth/*` (default `10`)
- `RATE_LIMIT_MCP`: requests per window on `/mcp`, per MCP token (default `120`, ADR-0028)
- `RATE_LIMIT_WINDOW_SECONDS`: the fixed window width, seconds (default `60`)
- `FORWARDED_ALLOW_IPS`: uvicorn's own setting (not a Pydantic `Settings`
  field), default `127.0.0.1`. The trusted proxy hop(s) `X-Forwarded-For`
  is honoured from — in production, Traefik's address or subnet. See
  [Rate limiting](architecture.md#rate-limiting-adr-0015) and
  [Proxy and rate limits](#proxy-and-rate-limits)
- `TASKIQ_BROKER_URL`: the taskiq broker's Redis (ADR-0016,
  default unset → `REDIS_URL`)
- `JOBS_INGEST_ENABLED`: `false` makes every collection run a no-op
  (default `true`)
- `JOBS_INGEST_CRON`: the collection schedule, UTC (default `0 * * * *`)
- `JOBS_LOOKBACK_DAYS`: postings published this many days back are
  collected (default `7`)
- `JOBS_RETENTION_DAYS`: a posting leaves the list this many days after
  publication, else first seen (default `15`)
- `JOBS_SCRAPER_TIMEOUT_SECONDS`: per request to a job board (default `30`)
- `JOBS_INGEST_LOCK_SECONDS`: TTL of the run lock (default `900`)
- `JOBS_SCRAPERS`: comma list of scraper codes (default
  `himalayas,remoteok`); `fixture` serves every source from
  `JOBS_FIXTURE_PATH` and is refused when `ENVIRONMENT=PROD`
- `JOBS_FIXTURE_PATH`: the fixture scraper's JSON file (default unset)
- `LOG_LEVEL`, `LOG_FORMAT`: Logging configuration
- `LOG_FILE`: the rotating JSON log file (default `logs/app.log`; 10 MB, 5 backups)
- `INSTANCE_ID`: the Snowflake generator's instance id, 0..1023 (default `1023`)
- `REPORT_MIN_AUTHORS`: a company's stage reports, their summary and their
  count are sent only once its visible reports come from this many different
  users (default `3`, ADR-0029)
- `REPORT_HIDE_FLAGS`: open flags from this many different users hide a
  report (default `3`)
- `INSIGHTS_MIN_USERS`: a platform's reply rate across users is sent only
  when its applications come from this many different users (default `3`,
  ADR-0031)
- `COMPANY_METRICS_MIN_USERS`: a company's application metrics are sent only
  when they come from this many different users (default `3`, ADR-0032)
- `API_PREFIX`: Route prefix (default: /api)
- `DATABASE_ECHO`: SQLAlchemy echo (default: False)
