# ADR-0034: Production deploys through GHCR and Coolify, and Coolify runs the migrations

**Status:** Accepted by LuisMSoares on 2026-12-18 · **Date:** 2026-12-18 · **Deciders:** LuisMSoares · **Amends:** ADR-0010 ("Both run on a Docker Swarm stack", the Docker Hub and `docker service update` deploy, "Migrations are not automated", the manual migration step in Consequences, and the non-goal "Running migrations on container start or in CD now")

## Context

ADR-0010 recorded the owner's routine of 2026-09-15: a Docker Swarm stack on a VPS, images published
to Docker Hub, `docker service update` over SSH, and `alembic upgrade head` run by hand inside the API
container after each deploy.

The CD has moved since. `.github/workflows/backend-cd.yaml` and `frontend-cd.yaml` push the images to
GHCR and ask Coolify to deploy them, and `docs/infrastructure.md` section 5 documents the Coolify
project, with `alembic upgrade head` as the API resource's post-deployment command.

The owner, 2026-12-18, asked whether production deploys through GHCR + Coolify with Coolify running
the migration, or through the swarm with a manual migration: "Coolify, migrates itself". Then:
"prod-release-runbook.md still describes Docker Hub, the swarm and migrating by hand, and ADR-0010
still says swarm."

## Decision

As built:

- A push to `main` builds the images and pushes them to GHCR: `ghcr.io/<owner>/applika-api:latest`
  (changes under `backend/`) and `ghcr.io/<owner>/applika:latest` (changes under `frontend/`). Only
  `latest` is kept: the workflow deletes untagged versions after each push.
- One CD job per Coolify resource (the API, the taskiq worker, the scheduler, the web) calls
  Coolify's deploy API (`COOLIFY_URL`, `COOLIFY_API_UUID`, `COOLIFY_WORKER_UUID`,
  `COOLIFY_SCHEDULER_UUID`, `COOLIFY_FRONTEND_UUID`, the `COOLIFY_API_TOKEN` secret). A job whose
  UUID is unset is skipped. Coolify pulls `latest` and does a rolling update; its proxy (Traefik)
  routes the domains.
- Migrations are automatic. The API resource's post-deployment command, `alembic upgrade head`,
  runs inside the new container right after the rolling update. It stays that one command: the
  image already starts uvicorn. The worker and the scheduler never run Alembic. The output is only
  in the deployment's debug log in Coolify.
- Unchanged from ADR-0010: two images (the API, uvicorn only; the frontend served by nginx),
  separate origins with CORS credentials, and the single-image target.

## Consequences

- The new API serves against the old schema for the seconds between the rolling update and the
  post-deployment command, and stays there if the migration fails. Migrations still ship expand
  first, code second (`.claude/rules/prod-release-runbook.md`): the code that uses a new object
  ships after the owner confirms, in Coolify's deployment log, that the migration ran.
- A rollback runs `alembic downgrade <previous_head_revision>` inside the running API container
  before an older image is deployed: an older image does not know the newer revision, so its
  post-deployment `alembic upgrade head` would fail. GHCR holds no older tag, so the previous image
  is built again from the previous code.
- ADR-0010's non-goal no longer holds for production: migrations run in the deploy, through Coolify.
  They still run neither in the image's start command nor in the GitHub workflows.

## Non-goals

- Running Alembic in the image's start command or in the GitHub workflows.
- Versioned image tags in GHCR.
