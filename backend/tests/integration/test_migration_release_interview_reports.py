"""Round-trip test for revision ``cfba66148df7`` (ADR-0033): the
``interview_reports`` feature row goes, with its beta list and opt-outs.

``.claude/rules/migration-tests.md`` 2: the **real Alembic chain** against a
dedicated testcontainers Postgres: upgrade to the parent ``5b0e2c7a9d41``,
seed, upgrade to the revision, downgrade to the parent, upgrade again.

* after upgrade: no ``interview_reports`` row, no beta-list or opt-out row
  of it; ``platform_insights`` keeps its row, beta list and opt-out;
* after downgrade: the row is back as ``8064c71d218a`` seeded it (name,
  description, ``beta``, ``released_at`` NULL) with no beta list or
  opt-out; the other feature is untouched;
* the second upgrade drops it again.

The plumbing (dedicated container, ``asyncio.run``, ``envs.DATABASE_URL``
patched because ``migrations/env.py`` overwrites ``sqlalchemy.url``) is
copied from ``tests/integration/test_migration_retire_is_org_member.py``.
Every user here is invented.
"""

import asyncio
import importlib.util
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.postgres import PostgresContainer

from app.config.settings import envs

REVISION = 'cfba66148df7'
PARENT_REVISION = '5b0e2c7a9d41'

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_ALEMBIC_INI = _BACKEND_ROOT / 'alembic.ini'
_VERSIONS = _BACKEND_ROOT / 'migrations' / 'versions'
_MIGRATION_PATH = _VERSIONS / f'{REVISION}_release_interview_reports.py'
_SEED_PATH = _VERSIONS / '8064c71d218a_interview_reports_expand.py'

USER_ID = 7700000000000000001
ADMIN_ID = 7700000000000000002
NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def reset_pk_sequences() -> None:
    """Neutralise the directory-wide autouse fixture (see the sibling
    tests)."""
    return None


@pytest.fixture(scope='module')
def migration_container() -> Iterator[PostgresContainer]:
    container = PostgresContainer('postgres:16', driver='asyncpg')
    container.start()
    try:
        yield container
    finally:
        container.stop()


@pytest.fixture
def migration_db(migration_container: PostgresContainer) -> str:
    url = migration_container.get_connection_url()
    _apply(
        url,
        [
            ('DROP SCHEMA IF EXISTS public CASCADE', {}),
            ('CREATE SCHEMA public', {}),
        ],
    )
    return url


async def _execute(
    url: str, statements: list[tuple[str, dict[str, Any]]]
) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            for statement, params in statements:
                await conn.execute(sa.text(statement), params)
    finally:
        await engine.dispose()


async def _fetch(
    url: str, statement: str, params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            result = await conn.execute(sa.text(statement), params or {})
            return [dict(row) for row in result.mappings().all()]
    finally:
        await engine.dispose()


def _apply(url: str, statements: list[tuple[str, dict[str, Any]]]) -> None:
    asyncio.run(_execute(url, statements))


def _query(
    url: str, statement: str, params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    return asyncio.run(_fetch(url, statement, params))


@contextmanager
def _database_url(url: str) -> Iterator[None]:
    original = envs.DATABASE_URL
    envs.DATABASE_URL = url
    try:
        yield
    finally:
        envs.DATABASE_URL = original


def _alembic(url: str, action: Callable[..., None], target: str) -> None:
    config = Config(str(_ALEMBIC_INI))
    with _database_url(url):
        action(config, target)


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_INSERT_USER = (
    'INSERT INTO users '
    '(id, username, email, experience_years, is_admin, created_at) '
    'VALUES (:id, :username, :email, 2, :is_admin, :now)'
)
_FEATURE_ID = 'SELECT id FROM features WHERE key = :key'


def _seed(url: str) -> None:
    """``USER_ID`` on both features' beta lists, ``ADMIN_ID`` opted out of
    both."""
    statements: list[tuple[str, dict[str, Any]]] = [
        (
            _INSERT_USER,
            {
                'id': USER_ID,
                'username': 'mig-user',
                'email': 'mig-user@example.com',
                'is_admin': False,
                'now': NOW,
            },
        ),
        (
            _INSERT_USER,
            {
                'id': ADMIN_ID,
                'username': 'mig-admin',
                'email': 'mig-admin@example.com',
                'is_admin': True,
                'now': NOW,
            },
        ),
    ]
    for offset, key in enumerate(('interview_reports', 'platform_insights')):
        statements += [
            (
                'INSERT INTO feature_beta_users '
                '(id, feature_id, user_id, added_by, created_at) '
                f'SELECT :id, ({_FEATURE_ID}), :user_id, :added_by, :now',
                {
                    'id': 7700000000000000100 + offset,
                    'key': key,
                    'user_id': USER_ID,
                    'added_by': ADMIN_ID,
                    'now': NOW,
                },
            ),
            (
                'INSERT INTO feature_admin_opt_outs '
                '(id, feature_id, user_id, created_at) '
                f'SELECT :id, ({_FEATURE_ID}), :user_id, :now',
                {
                    'id': 7700000000000000200 + offset,
                    'key': key,
                    'user_id': ADMIN_ID,
                    'now': NOW,
                },
            ),
        ]
    _apply(url, statements)


def _feature(url: str, key: str) -> dict[str, Any] | None:
    rows = _query(
        url,
        'SELECT key, name, description, stage, released_at '
        'FROM features WHERE key = :key',
        {'key': key},
    )
    return rows[0] if rows else None


def _listed(url: str, table: str, key: str) -> int:
    rows = _query(
        url,
        f'SELECT count(*) AS n FROM {table} t '
        'JOIN features f ON f.id = t.feature_id WHERE f.key = :key',
        {'key': key},
    )
    return rows[0]['n']


def _orphans(url: str) -> int:
    rows = _query(
        url,
        'SELECT (SELECT count(*) FROM feature_beta_users) '
        '+ (SELECT count(*) FROM feature_admin_opt_outs) AS n',
    )
    return rows[0]['n']


def _assert_dropped(url: str) -> None:
    assert _feature(url, 'interview_reports') is None
    assert _feature(url, 'platform_insights') is not None
    assert _listed(url, 'feature_beta_users', 'platform_insights') == 1
    assert _listed(url, 'feature_admin_opt_outs', 'platform_insights') == 1
    # Only platform_insights' two rows are left.
    assert _orphans(url) == 2


def test_the_revision_follows_the_company_aliases_revision() -> None:
    module = _load(_MIGRATION_PATH, 'release_interview_reports_under_test')

    assert module.revision == REVISION
    assert module.down_revision == PARENT_REVISION


def test_the_downgrade_seeds_the_row_as_8064c71d218a_did() -> None:
    module = _load(_MIGRATION_PATH, 'release_interview_reports_seed_check')
    seed = _load(_SEED_PATH, 'interview_reports_expand_seed_check')

    assert (
        module.FEATURE_KEY,
        module.FEATURE_NAME,
        module.FEATURE_DESCRIPTION,
    ) in seed.SEED_FEATURES


def test_round_trip_drops_and_restores_the_feature_row(
    migration_db: str,
) -> None:
    url = migration_db
    _alembic(url, command.upgrade, PARENT_REVISION)
    _seed(url)
    assert _listed(url, 'feature_beta_users', 'interview_reports') == 1
    assert _listed(url, 'feature_admin_opt_outs', 'interview_reports') == 1

    _alembic(url, command.upgrade, REVISION)
    _assert_dropped(url)

    _alembic(url, command.downgrade, PARENT_REVISION)
    assert _feature(url, 'interview_reports') == {
        'key': 'interview_reports',
        'name': 'Interview reports',
        'description': (
            'A short report on each interview stage, offer and denial, '
            'asked when an application moves on, and shown without its '
            'author on the company page.'
        ),
        'stage': 'beta',
        'released_at': None,
    }
    assert _listed(url, 'feature_beta_users', 'interview_reports') == 0
    assert _listed(url, 'feature_admin_opt_outs', 'interview_reports') == 0
    assert _orphans(url) == 2

    _alembic(url, command.upgrade, REVISION)
    _assert_dropped(url)
