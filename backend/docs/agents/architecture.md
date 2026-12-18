# Architecture

Read this before adding a layer, a repository, a use case or an error, or before changing the request middleware (request id, rate limiting).

## Layers

The codebase uses Clean Architecture with four main layers:

### Domain Layer (`app/domain/`)
- **models.py**: SQLAlchemy ORM models with `BaseMixin` providing Snowflake IDs + timestamps
- **repositories/**: Repository classes handling data access
  - Handle transactions with explicit commit/rollback in try/except blocks

### Application Layer (`app/application/`)
- **use_cases/**: Business logic encapsulated in single-purpose classes
  - Each use case has one `execute()` method
  - Use cases are injected with repository dependencies
  - Keep transport-agnostic (no HTTP concerns)
- **dto/**: Data Transfer Objects using Pydantic for validation
  - Separate DTOs for creation, updates, and responses
- **services/**: External integrations (e.g., Discord webhook service)

### Presentation Layer (`app/presentation/`)
- **api/**: FastAPI route handlers organized by resource
- **schemas/**: API request/response schemas (Pydantic)
- **dependencies.py**: FastAPI dependency injection factories
  - Repository factories like `get_user_repository()`
  - Service factories like `get_discord_service()`
  - Authentication via `get_current_user()`
- **handlers.py**: Global exception handlers mapping domain exceptions to HTTP responses

### Library Layer (`app/lib/`)
- Shared helpers (the Snowflake ID type, URL and name helpers); the folder's tree lists them

## Repository Pattern
All repositories follow this structure:
- Constructor accepts `AsyncSession`

See `app/domain/repositories/application_repository.py` for reference implementation.

## Use Case Pattern
Use cases encapsulate business operations:
- Class-based with constructor dependency injection
- Single `async def execute()` method
- Raise domain exceptions (ResourceNotFound, ResourceConflict, etc.)
- Return DTOs, not ORM models

See `app/application/use_cases/applications/create_application.py` for reference.

## Dependency Injection
Use FastAPI `Depends()` with type aliases:
```python
UserRepositoryDp = Annotated[UserRepository, Depends(get_user_repository)]
CurrentUserDp = Annotated[UserDTO, Depends(get_current_user)]
DiscordServiceDp = Annotated[DiscordService, Depends(get_discord_service)]
```

## File Organization
- Use cases grouped in subdirectories by feature (applications/, application_drafts/, catalog/, companies/, platforms/, cycles/, timeline_events/, interview_types/, stage_reports/, user_stats/, insights/, quinzenal_reports/, user_feedbacks/, base_cvs/, tailored_cvs/, jobs/ - the worker's ingest and fit recompute plus the user's list/detail/dismiss/restore, job_searches/, features/ - the caller's own beta features, borderless/, github_restore/, sessions/, mcp_tokens/, and admin/ with companies/, platforms/, features/, flagged_reports/, interview_types/, report_stage_types/, report_webhooks/, jobs/, stats/, users/)
- `app/worker/` is the background worker's delivery layer (ADR-0016): `broker.py`, `tasks.py`, `queue.py`; scrapers live in `app/application/services/job_ingestion/scrapers/`

## Exception Handling
**Every error answer carries a numbered code (ADR-0025).** The body is
`{"detail": <unchanged English message>, "code": "<AREA>-<NNNN>"}`, plus
`"params"` only when the message names a value; the status and headers are
the API's own. `ErrorCode` (`app/core/error_codes.py`, a `StrEnum`) is the
registry and `docs/error-codes.md` the catalog (one row per member, in enum
order: code, status, detail, params, description, raised by). The web
translates the code; `detail` stays for old web bundles and MCP tool errors.
- Every domain exception takes its code: `UnicornException(message, code,
  params=None)`; `exc.body()` builds the JSON. One member is one error; the
  same error raised at two sites shares one member. A shipped code is never
  reused, renumbered or redefined.
- **A new error adds, in the same change**: the `ErrorCode` member (next free
  number in its area), its `docs/error-codes.md` row, and its `en` and
  `pt-BR` web messages. `tests/unit/test_error_codes.py` checks enum ==
  catalog and that every params code sends exactly its catalog params.
- `params` only when `detail` names a value (a wait, a count, a limit, a date,
  a name): `params={'seconds': n}` etc., ints or strings (Snowflake ids as
  strings). Data text (adjustments, device labels, `last_run_error`, CV
  exports) is never an error and carries no code.
- Never raise FastAPI's `HTTPException`: raise a domain exception with its
  code. Inline error bodies (`/auth/refresh`'s refused refresh, the sign-in's
  the rate limiter, `NoInputEchoRoute`) build the same
  shape by hand.

Domain exceptions in `app/core/exceptions.py`:
- `ResourceNotFound` → 404
- `ResourceConflict` → 409
- `ApplicationFinalized` → 409 (a closed application: "Reopen the application to edit it")
- `BusinessRuleViolation` → 422 (among others: an application archived in a cycle)
- `InvalidDate` → 422
- `ForbiddenAccess` → 403
- `PdfRenderFailed`, `CVExportFailed` → 500
- `ServiceUnavailable` → 503 (the background worker's queue, GitHub restore not configured; the Borderless sign-in routes turn theirs, AUTH-1017 and AUTH-1018, into `?error=<code>` redirects)
- `SessionServiceUnavailable(ServiceUnavailable)` → 503 `{"detail": "Session service unavailable", "code": "AUTH-1003"}` + `Retry-After: 5` (the session store cannot be reached, on every signed-in route, the GitHub callback, `/auth/refresh`, `/auth/logout` with a `__refresh` cookie; a sign-in that fails here leaves no `user_sessions` row)
- `InvalidSession` → 401 (every refusal of the signed-in check - `Not authenticated` AUTH-1001, `Session expired` AUTH-1002, a bad or expired token - and a refresh value that resolves to no live session)
- `InvalidRequest` → 400 (a report start date)
- `CodedRefusal` → its own status and headers: `EmailUnverified` 403 AUTH-1005, `BindingConflict` 409 AUTH-1006, `EmailAmbiguous` 409 AUTH-1007, `EmailUnusable` 422 AUTH-1008 (since ADR-0026 the Borderless callback sends these four as `?error=<code>`), `BadgeRequired` 403 RPT-1001, `MembershipLocked` 403 AUTH-1050. AUTH-1004, AUTH-1009, AUTH-1010 and RPT-1002 are not raised since ADR-0026 and never reused; the callback-only codes AUTH-1046..1048 travel as `?error=` only (`BorderlessLoginFailed`, `use_cases/borderless/complete_login.py`)
- Framework errors (`handlers.py`): Starlette's 404 GEN-1001, 405 GEN-1002, body parse 400 GEN-1007 (headers kept); every `RequestValidationError` 422 GEN-1003 with FastAPI's list unchanged; `NotImplementedError` 501 GEN-1006; any unhandled exception 500 `{"detail": "Internal Server Error", "code": "GEN-1005"}` (JSON, was plain text)

Handlers registered in `app/presentation/handlers.py` via `register_handlers(app)`.

## Snowflake IDs
All entity primary keys use Snowflake-generated `BigInteger` IDs instead of UUIDs or auto-increment. Defined in `app/lib/types.py` with Pydantic serialization to string for JSON/OpenAPI.

## Request ID Logging
- Every request gets a UUID via `HTTPLifecycleMiddleware`
- Request ID propagated via context variable (`request_id_ctx`)
- Added to logs via `RequestIdFilter`
- Returned in response header `X-Request-ID`
- `client_ip` is the address **uvicorn resolved** (ADR-0015):
  uvicorn's `proxy_headers` (on by default) rewrites `request.client.host`
  from `X-Forwarded-For` only when the connecting peer is in
  `FORWARDED_ALLOW_IPS`. The middleware reads `request.client.host` only —
  it never reads the raw header itself, since anyone can forge it

## Rate limiting (ADR-0015)

`RateLimitMiddleware` (`app/config/rate_limit.py`, pure ASGI,
`MutableHeaders` on `http.response.start`) wraps every HTTP route in a fixed-window
limiter backed by Redis (`app/core/rate_limit.py`). Installed in
`app/main.py` **inside** (added before) the CORS middleware, so CORS wraps
it: a 429 still carries `Access-Control-Allow-Origin`, and a browser
preflight (`OPTIONS`) is answered by `CORSMiddleware` before this
middleware ever counts it.

- **Subject**: on `/mcp` (bucket `mcp`) only, a Bearer that starts
  `applika_mcp_` (an MCP token, ADR-0028) counts against `mcp:<first 32 hex
  of its sha256>`, with no lookup, so the token never appears in a key
  (`subject_for(..., bucket)`). On every other bucket a Bearer, whatever it
  holds, names no subject and falls through to the cookie, then the IP:
  anyone can send a fresh `applika_mcp_…` string per request, so it must
  never pick its own counter on `/auth/*` or REST, and a Bearer JWT is no
  REST credential since ADR-0028. Otherwise a request whose `__access`
  cookie holds a valid,
  unexpired access token is counted against that token's subject
  (`user:<sub>`); any other request is counted against the client IP
  (`ip:<addr>`) — the same `client.host` uvicorn resolved (see
  [Request ID Logging](#request-id-logging)). The
  limiter reads the JWT only: the session check is `get_current_user`'s,
  and the limiter stays fail open.
- **Buckets**: `/auth/*` counts against `RATE_LIMIT_AUTH` (default 10);
  `/mcp` against `RATE_LIMIT_MCP` (default 120, bucket `mcp`, ADR-0028);
  every other route against `RATE_LIMIT_DEFAULT` (default 120). Each is
  counted separately, `RATE_LIMIT_WINDOW_SECONDS` (default 60) wide. The
  bucket is read on the path minus `root_path`, so `/api/mcp` and a
  proxy-stripped `/mcp` both count as `mcp`.
- **Fixed window + `EXPIREAT`**: the key is
  `applika:ratelimit:{bucket}:{subject}:{window_index}`
  (`window_index = floor(now / window)`); one Redis pipeline runs `INCR`
  then `EXPIREAT (window_index + 1) * window + 1` — the key always expires
  one second after its window ends, and a refused request never pushes
  that end out (the value only depends on `window_index`, not the count).
- **Fail open, bounded**: the pipeline runs under `asyncio.timeout(0.5)`; a
  `RedisError`, `OSError` or a timeout returns `None` and logs a WARNING
  (`rate_limit_unavailable`, naming the bucket only, never the subject) —
  the request goes through with no `X-RateLimit-*` headers.
  `RATE_LIMIT_ENABLED` (default `True`) is read on every request, so it
  switches with a restart, no release.
- **Over the limit**: `429`
  `{"detail": "Too many requests. Try again in <n> seconds.", "code": "GEN-1004", "params": {"seconds": <n>}}` +
  `Retry-After: <n>` + `X-RateLimit-Limit`/`X-RateLimit-Remaining: 0`/
  `X-RateLimit-Reset: <n>`. The route handler never runs. Under the limit,
  the same three `X-RateLimit-*` headers ride the real answer.
  `CORSMiddleware.expose_headers` includes `Retry-After` and the three
  `X-RateLimit-*` headers, so the web app can read them across origins.
- **Tests off by default**: `tests/conftest.py` sets
  `envs.RATE_LIMIT_ENABLED = False` for the whole session; a test that
  exercises the limiter turns it back on with `monkeypatch`.
- **Proxy and compose stacks**: `FORWARDED_ALLOW_IPS` and the compose
  stacks' raised limits are in
  [operations.md](operations.md#proxy-and-rate-limits).
