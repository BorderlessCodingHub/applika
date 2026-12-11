# The fake Borderless OpenID Connect provider, for tests and local runs only
# (ADR-0026 §12, ADR-0030).
#
# Its own image, never the API's: the end-to-end compose builds it from this
# folder as `applika-e2e-borderless-fake`, the local stack (the root
# docker-compose.yml) as `applika-borderless-fake`. backend/Dockerfile copies
# only app/, migrations/ and alembic.ini, so the API image holds no fake code.
# Never published, never deployed.
#
#   docker build -t applika-fake-auth fake-auth
#   docker run --rm -p 127.0.0.1:8181:8081 applika-fake-auth \
#     --issuer http://127.0.0.1:8181/api/auth
#
# Arguments after the image name go to `python -m fake_auth`: --issuer
# (required), --page (e2e, the default: today's sign-in page; dev: the dev
# roster's cards, the local stack only), --public-url, --access-ttl, --config
# (default: the baked data/accounts.json, or data/dev-accounts.json with
# --page dev), --host, --port (default 8081). Synthetic accounts and client
# only. static/ holds the dev page's vendored daisyUI 5.6.14, its CSS and JS.

# ---- Build stage ----
FROM ghcr.io/astral-sh/uv:python3.14-trixie-slim AS builder

# Copy (not hardlink) out of the uv cache so the venv is self-contained, and
# never download a Python: the venv must link against the runtime image's one.
ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-dev --no-install-project

# ---- Runtime stage ----
FROM python:3.14-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN useradd --no-create-home --uid 1001 fake

# Owned by root and read-only for `fake`: the fake writes no file.
COPY --from=builder /app/.venv /app/.venv
COPY fake_auth ./fake_auth
COPY templates ./templates
COPY static ./static
COPY data ./data

USER fake

# Use the venv Python directly: no uv needed at runtime.
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8081

# The image has no curl or wget: the healthcheck uses its python.
HEALTHCHECK --interval=2s --timeout=2s --retries=30 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8081/health', timeout=2)"]

ENTRYPOINT ["python", "-m", "fake_auth"]
CMD ["--issuer", "http://127.0.0.1:8081/api/auth"]
