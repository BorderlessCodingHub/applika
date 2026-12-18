"""Round-trip test for revision ``cfba66148df7`` (ADR-0033): the
``interview_reports`` feature row, its beta list and its opt-outs move to
``_old`` tables and leave the registry; the downgrade puts them back.

``.claude/rules/migration-tests.md`` 2: the **real Alembic chain** against a
dedicated testcontainers Postgres: upgrade to the parent ``5b0e2c7a9d41``,
seed, upgrade to the revision, downgrade to the parent, upgrade again.

* after upgrade: no ``interview_reports`` row, beta-list or opt-out row in
  the sources; ``features_old``, ``feature_beta_users_old`` and
  ``feature_admin_opt_outs_old`` hold them with every value;
  ``platform_insights`` keeps its row, beta list and opt-out; every table
  and column of the parent is still there, and each copy has its source's
  columns (rule 4);
* after downgrade: the row, the list and the opt-outs are back exactly as
  seeded (ids, ``general`` stage, ``released_at``, ``added_by``); the
  ``_old`` tables are gone and the schema is the parent's again;
* the second upgrade equals the first;
* a user deleted between the upgrade and the downgrade gets nothing back,
  and an ``added_by`` naming a deleted admin reads NULL, as the cascades
  would have left them.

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

USER_ID = 7700000000000000001
ADMIN_ID = 7700000000000000002
GONE_USER_ID = 7700000000000000003
GONE_ADMIN_ID = 7700000000000000004
RELEASED_AT = datetime(2026, 11, 20, tzinfo=timezone.utc)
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
_OLD_TABLES = {
    'features_old',
    'feature_beta_users_old',
    'feature_admin_opt_outs_old',
}


def _user(user_id: int, username: str, is_admin: bool) -> tuple[str, dict]:
    return (
        _INSERT_USER,
        {
            'id': user_id,
            'username': username,
            'email': f'{username}@example.com',
            'is_admin': is_admin,
            'now': NOW,
        },
    )


def _enrol(
    row_id: int, key: str, user_id: int, added_by: int | None
) -> tuple[str, dict]:
    return (
        'INSERT INTO feature_beta_users '
        '(id, feature_id, user_id, added_by, created_at) '
        f'SELECT :id, ({_FEATURE_ID}), :user_id, :added_by, :now',
        {
            'id': row_id,
            'key': key,
            'user_id': user_id,
            'added_by': added_by,
            'now': NOW,
        },
    )


def _opt_out(row_id: int, key: str, user_id: int) -> tuple[str, dict]:
    return (
        'INSERT INTO feature_admin_opt_outs '
        '(id, feature_id, user_id, created_at) '
        f'SELECT :id, ({_FEATURE_ID}), :user_id, :now',
        {'id': row_id, 'key': key, 'user_id': user_id, 'now': NOW},
    )


def _seed(url: str) -> None:
    """``interview_reports`` released to ``general``; on both features'
    beta lists ``USER_ID`` (added by ``ADMIN_ID``) and ``GONE_USER_ID``
    (added by ``GONE_ADMIN_ID``); ``ADMIN_ID`` opted out of both,
    ``GONE_ADMIN_ID`` of ``interview_reports``."""
    statements: list[tuple[str, dict[str, Any]]] = [
        _user(USER_ID, 'mig-user', False),
        _user(ADMIN_ID, 'mig-admin', True),
        _user(GONE_USER_ID, 'mig-gone-user', False),
        _user(GONE_ADMIN_ID, 'mig-gone-admin', True),
        (
            "UPDATE features SET stage = 'general', "
            'released_at = :released_at, updated_at = :released_at '
            'WHERE key = :key',
            {'key': 'interview_reports', 'released_at': RELEASED_AT},
        ),
    ]
    for offset, key in enumerate(('interview_reports', 'platform_insights')):
        base = 7700000000000000100 + 10 * offset
        statements += [
            _enrol(base, key, USER_ID, ADMIN_ID),
            _enrol(base + 1, key, GONE_USER_ID, GONE_ADMIN_ID),
            _opt_out(base + 2, key, ADMIN_ID),
        ]
    statements.append(
        _opt_out(7700000000000000103, 'interview_reports', GONE_ADMIN_ID)
    )
    _apply(url, statements)


_FEATURE = (
    'SELECT id, created_at, updated_at, key, name, description, stage, '
    'released_at FROM {table} WHERE key = :key'
)
_BETA = (
    'SELECT id, created_at, updated_at, feature_id, user_id, added_by '
    'FROM {table} WHERE feature_id = :feature_id ORDER BY id'
)
_OPT_OUT = (
    'SELECT id, created_at, updated_at, feature_id, user_id '
    'FROM {table} WHERE feature_id = :feature_id ORDER BY id'
)


def _snapshot(url: str, key: str, suffix: str = '') -> dict[str, Any]:
    """The key's row with its beta list and opt-outs, from the source
    tables (``suffix=''``) or from their ``_old`` copies."""
    rows = _query(url, _FEATURE.format(table=f'features{suffix}'), {'key': key})
    if not rows:
        return {'feature': None, 'beta': [], 'opt_outs': []}
    feature_id = {'feature_id': rows[0]['id']}
    return {
        'feature': rows[0],
        'beta': _query(
            url, _BETA.format(table=f'feature_beta_users{suffix}'), feature_id
        ),
        'opt_outs': _query(
            url,
            _OPT_OUT.format(table=f'feature_admin_opt_outs{suffix}'),
            feature_id,
        ),
    }


def _tables(url: str) -> set[str]:
    rows = _query(
        url,
        'SELECT table_name FROM information_schema.tables '
        "WHERE table_schema = 'public'",
    )
    return {row['table_name'] for row in rows}


def _columns(url: str) -> dict[str, list[str]]:
    """Every table's columns, in order."""
    rows = _query(
        url,
        'SELECT table_name, column_name FROM information_schema.columns '
        "WHERE table_schema = 'public' "
        'ORDER BY table_name, ordinal_position',
    )
    columns: dict[str, list[str]] = {}
    for row in rows:
        columns.setdefault(row['table_name'], []).append(row['column_name'])
    return columns


def _after_upgrade(url: str) -> dict[str, Any]:
    return {
        'sources': _snapshot(url, 'interview_reports'),
        'copies': _snapshot(url, 'interview_reports', '_old'),
        'other': _snapshot(url, 'platform_insights'),
        'tables': _tables(url),
    }


def test_the_revision_follows_the_company_aliases_revision() -> None:
    module = _load(_MIGRATION_PATH, 'release_interview_reports_under_test')

    assert module.revision == REVISION
    assert module.down_revision == PARENT_REVISION


def test_round_trip_moves_the_rows_to_old_and_back(migration_db: str) -> None:
    url = migration_db
    _alembic(url, command.upgrade, PARENT_REVISION)
    _seed(url)
    seeded = _snapshot(url, 'interview_reports')
    other = _snapshot(url, 'platform_insights')
    tables = _tables(url)
    columns = _columns(url)
    assert seeded['feature']['stage'] == 'general'
    assert seeded['feature']['released_at'] == RELEASED_AT
    assert len(seeded['beta']) == 2
    assert len(seeded['opt_outs']) == 2

    _alembic(url, command.upgrade, REVISION)
    first = _after_upgrade(url)
    assert first['sources'] == {'feature': None, 'beta': [], 'opt_outs': []}
    assert first['copies'] == seeded
    assert first['other'] == other
    # Nothing of the parent is missing; only the three copies are new,
    # each with its source's columns.
    assert first['tables'] == tables | _OLD_TABLES
    upgraded = _columns(url)
    assert {name: upgraded[name] for name in columns} == columns
    for old in _OLD_TABLES:
        assert upgraded[old] == columns[old.removesuffix('_old')]

    _alembic(url, command.downgrade, PARENT_REVISION)
    assert _snapshot(url, 'interview_reports') == seeded
    assert _snapshot(url, 'platform_insights') == other
    assert _tables(url) == tables
    assert _columns(url) == columns

    _alembic(url, command.upgrade, REVISION)
    assert _after_upgrade(url) == first


def test_downgrade_skips_deleted_users_and_nulls_deleted_admins(
    migration_db: str,
) -> None:
    url = migration_db
    _alembic(url, command.upgrade, PARENT_REVISION)
    _seed(url)
    seeded = _snapshot(url, 'interview_reports')

    _alembic(url, command.upgrade, REVISION)
    _apply(
        url,
        [
            (
                'DELETE FROM users WHERE id IN (:user_id, :admin_id)',
                {'user_id': GONE_USER_ID, 'admin_id': GONE_ADMIN_ID},
            )
        ],
    )
    _alembic(url, command.downgrade, PARENT_REVISION)

    restored = _snapshot(url, 'interview_reports')
    assert restored['feature'] == seeded['feature']
    # The gone user's enrolment and the gone admin's opt-out stay out.
    assert restored['beta'] == [
        row for row in seeded['beta'] if row['user_id'] == USER_ID
    ]
    assert restored['opt_outs'] == [
        row for row in seeded['opt_outs'] if row['user_id'] == ADMIN_ID
    ]


def test_round_trip_without_the_row_restores_nothing(
    migration_db: str,
) -> None:
    url = migration_db
    _alembic(url, command.upgrade, PARENT_REVISION)
    _apply(
        url,
        [
            (
                'DELETE FROM features WHERE key = :key',
                {'key': 'interview_reports'},
            )
        ],
    )
    tables = _tables(url)

    _alembic(url, command.upgrade, REVISION)
    assert _snapshot(url, 'interview_reports', '_old')['feature'] is None
    assert _tables(url) == tables | _OLD_TABLES

    _alembic(url, command.downgrade, PARENT_REVISION)
    assert _snapshot(url, 'interview_reports')['feature'] is None
    assert _tables(url) == tables
