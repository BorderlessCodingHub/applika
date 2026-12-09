"""Round-trip test for revision ``c66a31bd38bf`` (release C of plan 0024,
ADR-0029): the legacy ``timeline_events.interview_type`` retired to
``interview_type_old``, with the transitional sync trigger, the legacy CHECK
and the legacy one-initial-screening index dropped.

``.claude/rules/migration-tests.md`` 2: this drives the **real Alembic
chain** against a dedicated testcontainers Postgres - upgrade to the
revision, downgrade to its parent ``8064c71d218a`` (release A), upgrade
again - seeding at the parent an interview of every seeded type (written by
the image before ADR-0029, through the legacy column), interviews release B
wrote through the key alone (one of an interview type an admin created), an
offer and a denial, and asserting the data after each step.

What is asserted here:

* the upgrade keeps every value: the legacy one in ``interview_type_old``,
  the key unchanged, and every key stands for its legacy value;
* the upgrade takes every row release A's trigger writes, by either image,
  and refuses, changing nothing, a row whose legacy value its key does not
  stand for (one written with the trigger off);
* after it, release B writes the key alone (raw SQL and the running ORM
  model); the key's CHECK and the one-initial-screening index on the key
  still hold; the image before ADR-0029 can no longer write;
* the downgrade renames the column back, refills it from the key (one of
  the seven labels, else ``unknown``) and brings back the parent's schema
  object for object, trigger included; the image before ADR-0029 writes
  again;
* the re-upgrade equals the first upgrade;
* nothing is missing after the upgrade, only renamed ``_old``, and the
  migrated table is what the ORM maps plus ``interview_type_old``;
* the downgrade's copies of release A's trigger and of the legacy CHECK and
  index match the revisions that first created them;
* nothing in ``app/`` maps or names ``interview_type_old``.

Plumbing is copied from ``tests/integration/test_migration_interview_reports.py``
and ``tests/integration/test_migration_cvs_topup_and_drop_legacy_trigger.py``.

Every user, application and event here is invented.
"""

import asyncio
import importlib.util
import inspect
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.postgres import PostgresContainer

from app.config.settings import envs
from app.core.enums import EventType, InterviewType
from app.domain.models import TimelineEventModel

REVISION = 'c66a31bd38bf'
PARENT_REVISION = '8064c71d218a'
RELEASE_A_PARENT = '11a92f3a9dc1'

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_ALEMBIC_INI = _BACKEND_ROOT / 'alembic.ini'
_APP_ROOT = _BACKEND_ROOT / 'app'
_VERSIONS = _BACKEND_ROOT / 'migrations' / 'versions'
_MIGRATION_PATH = _VERSIONS / f'{REVISION}_interview_type_contract.py'
_PARENT_PATH = _VERSIONS / f'{PARENT_REVISION}_interview_reports_expand.py'
_LEGACY_ORIGIN_PATH = _VERSIONS / 'afd4074c70c2_timeline_events_expand.py'

EVENTS = 'timeline_events'
LEGACY = 'interview_type'
LEGACY_OLD = 'interview_type_old'
KEY = 'interview_type_key'

LEGACY_CHECK = 'ck_timeline_events_interview_type'
LEGACY_UNIQUE = 'uq_timeline_events_one_initial_screening'
KEY_CHECK = 'ck_timeline_events_interview_type_key'
KEY_FK = 'fk_timeline_events_interview_type_key'
KEY_UNIQUE = 'uq_timeline_events_one_initial_screening_key'
SYNC_FUNCTION = 'timeline_events_interview_type_sync'
SYNC_TRIGGER = 'trg_timeline_events_interview_type_sync'
# Retired by an earlier revision (``f28e3d9705dd``), never mapped either.
EARLIER_RETIRED_EVENT_COLUMNS = {(EVENTS, 'event_type_old')}

# The labels of the PG type ``interview_type``: the seven seeded keys.
SEEDED_TYPES: tuple[str, ...] = tuple(member.value for member in InterviewType)
ADMIN_KEY = 'case_study'

USER_A = 9066000000000000001
PLATFORM_ID = 9066000000000000101
COMPANY_ID = 9066000000000000151
APP_A = 9066000000000000201
APP_B = 9066000000000000202
CASE_STUDY_TYPE_ID = 9066000000000000251

# One interview of every seeded type on APP_A, written by the image before
# ADR-0029 (the legacy column), then an offer and a denial.
INTERVIEW_IDS: dict[str, int] = {
    kind: 9066000000000000300 + n
    for n, kind in enumerate(SEEDED_TYPES, start=1)
}
OFFER_ID = 9066000000000000311
DENIED_ID = 9066000000000000312
# Release B's writes at the parent, on APP_B: the key alone.
B_ADMIN_KEY_ID = 9066000000000000321
B_FINAL_ID = 9066000000000000322
# Writes after the upgrade.
NEW_ADMIN_KEY_ID = 9066000000000000331
NEW_TECHNICAL_ID = 9066000000000000332
ORM_EVENT_ID = 9066000000000000333
NEW_SCREENING_ID = 9066000000000000334
OLD_IMAGE_ID = 9066000000000000341

CREATED = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)
UPDATED = datetime(2026, 12, 3, 18, 45, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def reset_pk_sequences() -> None:
    """Neutralise the directory-wide autouse fixture (see the sibling
    migration tests)."""
    return None


# --------------------------------------------------------------------------
# Container / connection plumbing
# --------------------------------------------------------------------------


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


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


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


def _query(
    url: str, statement: str, params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    return _run(_fetch(url, statement, params))


def _apply(url: str, statements: list[tuple[str, dict[str, Any]]]) -> None:
    _run(_execute(url, statements))


def _refused(url: str, statement: str, params: dict[str, Any]) -> str:
    """Run ``statement`` expecting an IntegrityError; return its text so a
    caller can check *which* constraint refused it."""
    with pytest.raises(IntegrityError) as caught:
        _apply(url, [(statement, params)])
    return str(caught.value)


# --------------------------------------------------------------------------
# Alembic plumbing
# --------------------------------------------------------------------------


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


def _upgrade(url: str, target: str) -> None:
    _alembic(url, command.upgrade, target)


def _downgrade(url: str, target: str) -> None:
    _alembic(url, command.downgrade, target)


def _load_module(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _migration() -> ModuleType:
    return _load_module(_MIGRATION_PATH, 'interview_type_contract_under_test')


def _parent() -> ModuleType:
    return _load_module(_PARENT_PATH, 'interview_reports_expand_parent')


# --------------------------------------------------------------------------
# Schema inventory
# --------------------------------------------------------------------------

_COLUMN_TYPE_FIELDS = (
    'data_type',
    'udt_name',
    'character_maximum_length',
    'numeric_precision',
    'numeric_scale',
    'is_nullable',
    'column_default',
)


def _column_types(
    url: str, table: str | None = None
) -> dict[tuple[str, str], dict[str, Any]]:
    """(table, column) -> type, length, precision, nullability, default."""
    return {
        (row['table_name'], row['column_name']): {
            field: row[field] for field in _COLUMN_TYPE_FIELDS
        }
        for row in _query(
            url,
            'SELECT table_name, column_name, '
            f'{", ".join(_COLUMN_TYPE_FIELDS)} '
            "FROM information_schema.columns WHERE table_schema = 'public'",
        )
        if table is None or row['table_name'] == table
    }


def _tables(url: str) -> set[str]:
    return {
        row['table_name']
        for row in _query(
            url,
            'SELECT table_name FROM information_schema.tables '
            "WHERE table_schema = 'public'",
        )
    }


def _constraints(
    url: str, table: str | None = None
) -> dict[tuple[str, str], str]:
    """(table, constraint) -> definition."""
    return {
        (row['tbl'], row['conname']): row['def']
        for row in _query(
            url,
            'SELECT c.conrelid::regclass::text AS tbl, c.conname, '
            'pg_get_constraintdef(c.oid) AS def FROM pg_constraint c '
            'JOIN pg_namespace n ON n.oid = c.connamespace '
            "WHERE n.nspname = 'public' AND c.conrelid <> 0",
        )
        if table is None or row['tbl'] == table
    }


def _index_defs(url: str, table: str | None = None) -> dict[str, str]:
    return {
        row['indexname']: row['indexdef']
        for row in _query(
            url,
            'SELECT indexname, tablename, indexdef FROM pg_indexes '
            "WHERE schemaname = 'public'",
        )
        if table is None or row['tablename'] == table
    }


def _triggers(url: str) -> dict[tuple[str, str], str]:
    """(table, trigger) -> definition."""
    return {
        (row['tbl'], row['tgname']): row['def']
        for row in _query(
            url,
            'SELECT tgrelid::regclass::text AS tbl, tgname, '
            'pg_get_triggerdef(oid) AS def FROM pg_trigger '
            'WHERE NOT tgisinternal',
        )
    }


def _functions(url: str) -> dict[str, str]:
    """name -> full definition, for the functions of the public schema."""
    return {
        row['proname']: row['def']
        for row in _query(
            url,
            'SELECT p.proname, pg_get_functiondef(p.oid) AS def '
            'FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace '
            "WHERE n.nspname = 'public'",
        )
    }


def _schema(url: str) -> tuple[Any, ...]:
    return (
        _tables(url),
        _column_types(url),
        _constraints(url),
        _index_defs(url),
        _triggers(url),
        _functions(url),
    )


def _version(url: str) -> str:
    rows = _query(url, 'SELECT version_num FROM alembic_version')
    assert len(rows) == 1
    return rows[0]['version_num']


def _events(url: str) -> dict[int, dict[str, Any]]:
    return {
        row['id']: row
        for row in _query(url, f'SELECT * FROM {EVENTS} ORDER BY id')
    }


def _renamed(
    rows: dict[int, dict[str, Any]], old: str, new: str
) -> dict[int, dict[str, Any]]:
    """``rows`` with the column ``old`` named ``new``, values unchanged."""
    return {
        row_id: {(new if k == old else k): v for k, v in row.items()}
        for row_id, row in rows.items()
    }


def _legacy_of(key: str | None) -> str | None:
    """The legacy value a key stands for: one of the seven, else unknown."""
    if key is None:
        return None
    return key if key in SEEDED_TYPES else InterviewType.UNKNOWN.value


# --------------------------------------------------------------------------
# Seeding
# --------------------------------------------------------------------------

_INSERT_USER = (
    'INSERT INTO users '
    '(id, username, email, experience_years, is_admin, created_at) '
    'VALUES (:id, :username, :email, 2, false, :created_at)'
)

_INSERT_APPLICATION = (
    'INSERT INTO applications '
    '(id, user_id, platform_id, company_id, application_date, role, mode, '
    'company_name, is_draft, created_at) '
    'VALUES (:id, :user_id, :platform_id, :company_id, :day, '
    "'Backend Engineer', 'active', 'Invented Co', false, :created_at)"
)

# The statement the image before ADR-0029 runs: the legacy column only.
_OLD_IMAGE_INSERT_EVENT = (
    'INSERT INTO timeline_events '
    '(id, application_id, user_id, event_type, interview_type, event_date, '
    'salary_amount, salary_currency, salary_period, denied_reason, '
    'created_at, updated_at) '
    'VALUES (:id, :application_id, :user_id, '
    'CAST(:event_type AS event_type), '
    'CAST(:interview_type AS interview_type), :event_date, :salary_amount, '
    'CAST(:salary_currency AS currency), '
    'CAST(:salary_period AS salaryperiod), '
    'CAST(:denied_reason AS denied_reason), :created_at, :updated_at)'
)

# The statement release B runs: the key, never the legacy column.
_KEY_INSERT_EVENT = (
    'INSERT INTO timeline_events '
    '(id, application_id, user_id, event_type, interview_type_key, '
    'event_date, occurred, created_at) '
    "VALUES (:id, :application_id, :user_id, 'interview', :key, "
    ':event_date, :occurred, :created_at)'
)


def _old_image_event(event_id: int, event_type: str, **over: Any) -> dict:
    params: dict[str, Any] = {
        'id': event_id,
        'application_id': APP_A,
        'user_id': USER_A,
        'event_type': event_type,
        'interview_type': None,
        'event_date': date(2026, 12, 1),
        'salary_amount': None,
        'salary_currency': None,
        'salary_period': None,
        'denied_reason': None,
        'created_at': CREATED,
        'updated_at': UPDATED,
    }
    params.update(over)
    return params


def _key_event(event_id: int, key: str | None, **over: Any) -> dict:
    params: dict[str, Any] = {
        'id': event_id,
        'application_id': APP_B,
        'user_id': USER_A,
        'key': key,
        'event_date': date(2026, 12, 4),
        'occurred': None,
        'created_at': CREATED,
    }
    params.update(over)
    return params


def _seed_at_parent(url: str) -> None:
    statements: list[tuple[str, dict[str, Any]]] = [
        (
            _INSERT_USER,
            {
                'id': USER_A,
                'username': 'contract_user_a',
                'email': 'contract_user_a@example.com',
                'created_at': CREATED,
            },
        ),
        (
            'INSERT INTO platforms (id, name, created_at) '
            'VALUES (:id, :name, :now)',
            {'id': PLATFORM_ID, 'name': 'Invented Board', 'now': CREATED},
        ),
        (
            'INSERT INTO companies (id, name, url, created_at) '
            'VALUES (:id, :name, :url, :now)',
            {
                'id': COMPANY_ID,
                'name': 'Invented Co',
                'url': 'https://invented.example.com',
                'now': CREATED,
            },
        ),
        # An interview type an admin created in release B.
        (
            'INSERT INTO interview_types '
            '(id, created_at, key, name_en, name_pt_br, sort_order, '
            'report_stage_type_id) '
            "SELECT :id, :now, :key, 'Case study', 'Estudo de caso', 8, s.id "
            "FROM report_stage_types s WHERE s.key = 'technical'",
            {'id': CASE_STUDY_TYPE_ID, 'now': CREATED, 'key': ADMIN_KEY},
        ),
    ]
    statements += [
        (
            _INSERT_APPLICATION,
            {
                'id': app_id,
                'user_id': USER_A,
                'platform_id': PLATFORM_ID,
                'company_id': COMPANY_ID,
                'day': date(2026, 11, 30),
                'created_at': CREATED,
            },
        )
        for app_id in (APP_A, APP_B)
    ]
    statements += [
        (
            _OLD_IMAGE_INSERT_EVENT,
            _old_image_event(event_id, 'interview', interview_type=kind),
        )
        for kind, event_id in INTERVIEW_IDS.items()
    ]
    statements += [
        (
            _OLD_IMAGE_INSERT_EVENT,
            _old_image_event(
                OFFER_ID,
                'offer',
                salary_amount=Decimal('5000.00'),
                salary_currency='USD',
                salary_period='MONTHLY',
            ),
        ),
        (
            _OLD_IMAGE_INSERT_EVENT,
            _old_image_event(DENIED_ID, 'denied', denied_reason='ghosted'),
        ),
        (_KEY_INSERT_EVENT, _key_event(B_ADMIN_KEY_ID, ADMIN_KEY)),
        (
            _KEY_INSERT_EVENT,
            _key_event(B_FINAL_ID, InterviewType.FINAL.value, occurred=True),
        ),
    ]
    _apply(url, statements)


def _at_parent(url: str) -> None:
    _upgrade(url, PARENT_REVISION)
    _seed_at_parent(url)


def _upgraded(url: str) -> None:
    _at_parent(url)
    _upgrade(url, REVISION)


def _release_b_writes(url: str) -> None:
    """What the release B image writes after the upgrade: two new
    interviews by key alone, a retyped interview, and an interview turned
    into a denial."""
    _apply(
        url,
        [
            (_KEY_INSERT_EVENT, _key_event(NEW_ADMIN_KEY_ID, ADMIN_KEY)),
            (
                _KEY_INSERT_EVENT,
                _key_event(
                    NEW_TECHNICAL_ID,
                    InterviewType.TECHNICAL.value,
                    occurred=False,
                ),
            ),
            (
                f'UPDATE {EVENTS} SET {KEY} = :key WHERE id = :id',
                {
                    'key': InterviewType.CULTURAL.value,
                    'id': INTERVIEW_IDS['technical'],
                },
            ),
            (
                f'UPDATE {EVENTS} SET {KEY} = :key WHERE id = :id',
                {'key': ADMIN_KEY, 'id': INTERVIEW_IDS['hiring_manager']},
            ),
            (
                f'UPDATE {EVENTS} SET event_type = :type, {KEY} = NULL, '
                "denied_reason = 'unknown'::denied_reason WHERE id = :id",
                {'type': 'denied', 'id': INTERVIEW_IDS['take_home']},
            ),
        ],
    )


# --------------------------------------------------------------------------
# Source: non-destructive-migrations.md 1, 2, 7; the copies
# --------------------------------------------------------------------------


def test_the_revision_is_a_child_of_release_a() -> None:
    module = _migration()
    script = ScriptDirectory.from_config(Config(str(_ALEMBIC_INI)))

    assert module.revision == REVISION
    assert module.down_revision == PARENT_REVISION
    assert script.get_revision(REVISION).down_revision == PARENT_REVISION


def test_upgrade_drops_no_column_or_table_and_downgrade_is_real() -> None:
    module = _migration()
    upgrade_source = inspect.getsource(module.upgrade) + ''.join((
        module.DROP_SYNC_TRIGGER_SQL,
        module.DROP_SYNC_FUNCTION_SQL,
        module.DROP_LEGACY_CHECK_SQL,
        module.DROP_LEGACY_UNIQUE_SQL,
    ))
    downgrade_source = inspect.getsource(module.downgrade)
    whole_source = _MIGRATION_PATH.read_text()

    assert 'op.drop_' not in whole_source
    assert 'DROP TABLE' not in upgrade_source.upper()
    assert 'DROP COLUMN' not in upgrade_source.upper()
    assert 'new_column_name=LEGACY_OLD' in upgrade_source
    assert module.LEGACY_OLD == f'{module.LEGACY}_old'
    # The downgrade renames back, refills and recreates; it drops nothing.
    assert 'pass' not in downgrade_source
    assert 'DROP' not in downgrade_source.upper()
    assert 'new_column_name=LEGACY' in downgrade_source
    for step in (
        'REFILL_LEGACY_SQL',
        'create_check_constraint(LEGACY_CHECK',
        'create_index',
        'SYNC_FUNCTION_SQL',
        'SYNC_TRIGGER_SQL',
    ):
        assert step in downgrade_source, step
    # The trigger comes back after the refill, or the refill would fire it.
    assert downgrade_source.index('REFILL_LEGACY_SQL') < (
        downgrade_source.index('SYNC_TRIGGER_SQL')
    )


def test_the_copies_match_the_revisions_that_created_them() -> None:
    """A revision never imports another: the downgrade recreates release
    A's function and trigger from a byte-for-byte copy, and the legacy CHECK
    and index from ``afd4074c70c2``'s definitions, pinned here."""
    contract = _migration()
    release_a = _parent()

    for name in (
        'EVENTS',
        'KEY',
        'SYNC_FUNCTION',
        'SYNC_TRIGGER',
        'LEGACY_INTERVIEW_TYPES',
        'FALLBACK_INTERVIEW_TYPE',
        'SYNC_FUNCTION_SQL',
        'SYNC_TRIGGER_SQL',
    ):
        assert getattr(contract, name) == getattr(release_a, name), name
    for helper in ('_in_list', '_legacy_of'):
        assert inspect.getsource(getattr(contract, helper)) == (
            inspect.getsource(getattr(release_a, helper))
        ), helper
    assert contract.LEGACY_INTERVIEW_TYPES == SEEDED_TYPES

    origin = _LEGACY_ORIGIN_PATH.read_text()
    check_lines = (
        '"(event_type = \'interview\' AND interview_type IS NOT NULL) "',
        '"OR (event_type <> \'interview\' AND interview_type IS NULL)",',
        f"name='{LEGACY_CHECK}',",
        f"'{LEGACY_UNIQUE}',",
        f'postgresql_where=sa.text("{contract.LEGACY_UNIQUE_WHERE}"),',
    )
    for line in check_lines:
        assert line in origin, line
    assert contract.LEGACY_CHECK_SQL == (
        "(event_type = 'interview' AND interview_type IS NOT NULL) "
        "OR (event_type <> 'interview' AND interview_type IS NULL)"
    )


def test_no_app_code_maps_or_names_the_old_column() -> None:
    """non-destructive-migrations.md 7: the ORM maps the key, neither the
    legacy column nor its ``_old`` name, and no code names it."""
    from app.domain.models import Base

    event_columns = {c.name for c in TimelineEventModel.__table__.columns}
    assert KEY in event_columns
    assert LEGACY not in event_columns
    assert LEGACY_OLD not in event_columns
    for table in Base.metadata.tables.values():
        for column in table.columns:
            assert not column.name.endswith('_old'), (table.name, column.name)
    hits = [
        str(path)
        for path in _APP_ROOT.rglob('*.py')
        if LEGACY_OLD in path.read_text(encoding='utf-8')
    ]
    assert hits == []


# --------------------------------------------------------------------------
# Round trip - migration-tests.md 2, 3, 4
# --------------------------------------------------------------------------


def test_round_trip_upgrade_downgrade_upgrade(migration_db: str) -> None:
    _at_parent(migration_db)
    parent_schema = _schema(migration_db)
    (
        parent_tables,
        parent_types,
        parent_constraints,
        parent_indexes,
        parent_triggers,
        parent_functions,
    ) = parent_schema
    parent_events = _events(migration_db)
    assert len(parent_events) == len(INTERVIEW_IDS) + 4
    # At the parent the trigger filled each column from the other.
    for kind, event_id in INTERVIEW_IDS.items():
        assert parent_events[event_id][LEGACY] == kind
        assert parent_events[event_id][KEY] == kind
    assert parent_events[B_ADMIN_KEY_ID][LEGACY] == 'unknown'
    assert parent_events[B_ADMIN_KEY_ID][KEY] == ADMIN_KEY
    assert parent_events[B_FINAL_ID][LEGACY] == 'final'
    assert (EVENTS, SYNC_TRIGGER) in parent_triggers
    assert SYNC_FUNCTION in parent_functions
    assert (EVENTS, LEGACY_CHECK) in parent_constraints
    assert LEGACY_UNIQUE in parent_indexes

    # -- 1. Upgrade.
    _upgrade(migration_db, REVISION)

    assert _version(migration_db) == REVISION
    # No table is missing or added.
    assert _tables(migration_db) == parent_tables
    # No column is missing: the legacy one is renamed _old, its type,
    # nullability and default unchanged; every other column as it was.
    first_types = _column_types(migration_db)
    expected_types = dict(parent_types)
    expected_types[EVENTS, LEGACY_OLD] = expected_types.pop((EVENTS, LEGACY))
    assert first_types == expected_types
    assert first_types[EVENTS, LEGACY_OLD]['udt_name'] == 'interview_type'
    # Every value kept: the legacy one under its _old name, the key as it
    # was, and every key stands for its legacy value.
    first_events = _events(migration_db)
    assert first_events == _renamed(parent_events, LEGACY, LEGACY_OLD)
    for row in first_events.values():
        assert _legacy_of(row[KEY]) == row[LEGACY_OLD]
    # The trigger, its function, the legacy CHECK and the legacy index are
    # gone; every other object is as it was, the key's three included.
    first_constraints = _constraints(migration_db)
    assert first_constraints == {
        name: definition
        for name, definition in parent_constraints.items()
        if name != (EVENTS, LEGACY_CHECK)
    }
    for name in (KEY_CHECK, KEY_FK):
        assert (
            first_constraints[EVENTS, name]
            == (parent_constraints[EVENTS, name])
        )
    first_indexes = _index_defs(migration_db)
    assert first_indexes == {
        name: definition
        for name, definition in parent_indexes.items()
        if name != LEGACY_UNIQUE
    }
    assert first_indexes[KEY_UNIQUE] == parent_indexes[KEY_UNIQUE]
    assert _triggers(migration_db) == {
        name: definition
        for name, definition in parent_triggers.items()
        if name != (EVENTS, SYNC_TRIGGER)
    }
    assert _functions(migration_db) == {
        name: definition
        for name, definition in parent_functions.items()
        if name != SYNC_FUNCTION
    }
    # The PG type stays: the _old column and steps_definition use it.
    assert _query(
        migration_db, "SELECT 1 FROM pg_type WHERE typname = 'interview_type'"
    )
    first_schema = _schema(migration_db)

    # -- 2. Downgrade: the parent's schema, object for object.
    _downgrade(migration_db, PARENT_REVISION)

    assert _version(migration_db) == PARENT_REVISION
    assert _schema(migration_db) == parent_schema
    assert _events(migration_db) == parent_events

    # -- 3. Upgrade again: equal to step 1.
    _upgrade(migration_db, REVISION)

    assert _version(migration_db) == REVISION
    assert _schema(migration_db) == first_schema
    assert _events(migration_db) == first_events


def test_a_second_round_trip_keeps_every_row(migration_db: str) -> None:
    """Rollback and roll-forward twice, with release B writing in between:
    no value is lost, reset or duplicated."""
    _upgraded(migration_db)
    _release_b_writes(migration_db)
    _downgrade(migration_db, PARENT_REVISION)
    _upgrade(migration_db, REVISION)
    first_schema = _schema(migration_db)
    first_events = _events(migration_db)

    for _ in range(2):
        _downgrade(migration_db, PARENT_REVISION)
        _upgrade(migration_db, REVISION)

    assert _schema(migration_db) == first_schema
    assert _events(migration_db) == first_events


# --------------------------------------------------------------------------
# Guard: a legacy value its key does not stand for refuses the upgrade
# --------------------------------------------------------------------------


def _trigger_enabled(url: str) -> bool:
    rows = _query(
        url,
        'SELECT tgenabled::text AS tgenabled FROM pg_trigger '
        'WHERE tgname = :name',
        {'name': SYNC_TRIGGER},
    )
    assert len(rows) == 1
    return rows[0]['tgenabled'] == 'O'


def test_the_upgrade_takes_every_row_release_a_trigger_writes(
    migration_db: str,
) -> None:
    """At the parent both images write through the trigger: release B by
    key (an admin's key, a retype, an interview turned into a denial), the
    image before ADR-0029 by the legacy column (a retype, an interview
    turned into a denial and back), and one statement that writes both
    (the key wins). None of it is refused."""
    _at_parent(migration_db)
    _release_b_writes(migration_db)
    _apply(
        migration_db,
        [
            (
                _OLD_IMAGE_INSERT_EVENT,
                _old_image_event(
                    OLD_IMAGE_ID,
                    'interview',
                    application_id=APP_B,
                    interview_type='hiring_manager',
                ),
            ),
            (
                f'UPDATE {EVENTS} SET {LEGACY} = '
                "'take_home'::interview_type WHERE id = :id",
                {'id': INTERVIEW_IDS['final']},
            ),
            (
                f"UPDATE {EVENTS} SET event_type = 'denied', {LEGACY} = NULL, "
                "denied_reason = 'ghosted'::denied_reason WHERE id = :id",
                {'id': INTERVIEW_IDS['cultural']},
            ),
            (
                f"UPDATE {EVENTS} SET event_type = 'interview', "
                f"{LEGACY} = 'technical'::interview_type, "
                'denied_reason = NULL WHERE id = :id',
                {'id': DENIED_ID},
            ),
            (
                f"UPDATE {EVENTS} SET {LEGACY} = 'final'::interview_type, "
                f'{KEY} = :key WHERE id = :id',
                {'key': ADMIN_KEY, 'id': INTERVIEW_IDS['unknown']},
            ),
        ],
    )
    written = _events(migration_db)
    assert written[INTERVIEW_IDS['final']][KEY] == 'take_home'
    assert written[INTERVIEW_IDS['cultural']][KEY] is None
    assert written[DENIED_ID][KEY] == 'technical'
    assert written[INTERVIEW_IDS['unknown']][LEGACY] == 'unknown'

    _upgrade(migration_db, REVISION)

    assert _version(migration_db) == REVISION
    events = _events(migration_db)
    assert events == _renamed(written, LEGACY, LEGACY_OLD)
    for row in events.values():
        assert row[LEGACY_OLD] == _legacy_of(row[KEY])


def test_the_upgrade_refuses_a_legacy_value_its_key_does_not_stand_for(
    migration_db: str,
) -> None:
    """Two rows written with the trigger off: a ``technical`` key whose
    legacy column reads ``final``, an admin's key whose legacy column reads
    ``technical`` (the trigger writes ``unknown``). A rollback's refill
    would overwrite the legacy value kept in ``interview_type_old``: the
    upgrade refuses before it changes anything, names the count and the
    query that lists them, and runs once the rows agree."""
    _at_parent(migration_db)
    _apply(
        migration_db,
        [
            (f'ALTER TABLE {EVENTS} DISABLE TRIGGER {SYNC_TRIGGER}', {}),
            (
                f"UPDATE {EVENTS} SET {LEGACY} = 'final'::interview_type "
                'WHERE id = :id',
                {'id': INTERVIEW_IDS['technical']},
            ),
            (
                f"UPDATE {EVENTS} SET {LEGACY} = 'technical'::interview_type "
                'WHERE id = :id',
                {'id': B_ADMIN_KEY_ID},
            ),
            (f'ALTER TABLE {EVENTS} ENABLE TRIGGER {SYNC_TRIGGER}', {}),
        ],
    )
    parent_schema = _schema(migration_db)
    seeded = _events(migration_db)
    assert seeded[INTERVIEW_IDS['technical']][KEY] == 'technical'
    assert seeded[B_ADMIN_KEY_ID][KEY] == ADMIN_KEY

    with pytest.raises(RuntimeError) as caught:
        _upgrade(migration_db, REVISION)

    message = str(caught.value)
    assert message.startswith(
        f'2 {EVENTS} row(s) hold an {LEGACY} that is not the one their '
        f'{KEY} stands for'
    )
    listing = message.split('List them with: ', 1)[1].split('; ', 1)[0]
    assert {row['id'] for row in _query(migration_db, listing)} == {
        INTERVIEW_IDS['technical'],
        B_ADMIN_KEY_ID,
    }
    # Nothing changed: the parent's schema, the legacy column, the trigger
    # (still on), the legacy CHECK and index, and every row.
    assert _version(migration_db) == PARENT_REVISION
    assert _schema(migration_db) == parent_schema
    assert (EVENTS, LEGACY) in _column_types(migration_db)
    assert (EVENTS, LEGACY_OLD) not in _column_types(migration_db)
    assert (EVENTS, SYNC_TRIGGER) in _triggers(migration_db)
    assert _trigger_enabled(migration_db)
    assert _events(migration_db) == seeded

    # Once each row's two columns agree, the upgrade runs.
    _apply(
        migration_db,
        [
            (
                f'UPDATE {EVENTS} SET {KEY} = :key WHERE id = :id',
                {'key': 'final', 'id': INTERVIEW_IDS['technical']},
            ),
            (
                f'UPDATE {EVENTS} SET {KEY} = :key WHERE id = :id',
                {'key': 'technical', 'id': B_ADMIN_KEY_ID},
            ),
        ],
    )
    _upgrade(migration_db, REVISION)

    assert _version(migration_db) == REVISION
    events = _events(migration_db)
    assert events[INTERVIEW_IDS['technical']][LEGACY_OLD] == 'final'
    assert events[B_ADMIN_KEY_ID][LEGACY_OLD] == 'technical'


# --------------------------------------------------------------------------
# After the upgrade: release B writes the key alone
# --------------------------------------------------------------------------


async def _orm_write(url: str) -> None:
    """Release B writes through ``TimelineEventModel``, which maps the key
    and knows nothing of the legacy column."""
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        maker = async_sessionmaker(bind=engine, expire_on_commit=False)
        async with maker() as session:
            event = TimelineEventModel(
                id=ORM_EVENT_ID,
                application_id=APP_B,
                user_id=USER_A,
                event_type=EventType.INTERVIEW,
                interview_type=ADMIN_KEY,
                event_date=date(2026, 12, 8),
                occurred=False,
            )
            session.add(event)
            await session.commit()
            event.interview_type = InterviewType.INITIAL_SCREENING.value
            event.occurred = True
            await session.commit()
    finally:
        await engine.dispose()


def test_after_the_upgrade_release_b_writes_the_key_alone(
    migration_db: str,
) -> None:
    _upgraded(migration_db)
    before = _events(migration_db)

    _release_b_writes(migration_db)
    _run(_orm_write(migration_db))

    events = _events(migration_db)
    # A key-only insert works; nothing fills the retired column any more.
    assert events[NEW_ADMIN_KEY_ID][KEY] == ADMIN_KEY
    assert events[NEW_TECHNICAL_ID][KEY] == 'technical'
    assert events[NEW_TECHNICAL_ID]['occurred'] is False
    assert events[ORM_EVENT_ID][KEY] == 'initial_screening'
    assert events[ORM_EVENT_ID]['occurred'] is True
    for event_id in (NEW_ADMIN_KEY_ID, NEW_TECHNICAL_ID, ORM_EVENT_ID):
        assert events[event_id][LEGACY_OLD] is None
    # An edit changes the key and leaves the retired value alone.
    assert events[INTERVIEW_IDS['technical']][KEY] == 'cultural'
    assert events[INTERVIEW_IDS['technical']][LEGACY_OLD] == 'technical'
    assert events[INTERVIEW_IDS['hiring_manager']][KEY] == ADMIN_KEY
    take_home = events[INTERVIEW_IDS['take_home']]
    assert (take_home['event_type'], take_home[KEY]) == ('denied', None)
    assert take_home[LEGACY_OLD] == 'take_home'
    # The rows nobody touched are as they were.
    untouched = set(before) - {
        INTERVIEW_IDS['technical'],
        INTERVIEW_IDS['hiring_manager'],
        INTERVIEW_IDS['take_home'],
    }
    assert {i: events[i] for i in untouched} == {
        i: before[i] for i in untouched
    }


def test_after_the_upgrade_the_key_rules_still_hold(migration_db: str) -> None:
    _upgraded(migration_db)

    # One initial screening per application, by key: APP_A has one.
    error = _refused(
        migration_db,
        _KEY_INSERT_EVENT,
        _key_event(
            NEW_SCREENING_ID,
            InterviewType.INITIAL_SCREENING.value,
            application_id=APP_A,
        ),
    )
    assert KEY_UNIQUE in error
    # APP_B has none yet: its first one is written.
    _apply(
        migration_db,
        [
            (
                _KEY_INSERT_EVENT,
                _key_event(
                    NEW_SCREENING_ID, InterviewType.INITIAL_SCREENING.value
                ),
            )
        ],
    )
    assert _events(migration_db)[NEW_SCREENING_ID][KEY] == 'initial_screening'
    # An interview needs a key; another event carries none.
    error = _refused(
        migration_db, _KEY_INSERT_EVENT, _key_event(NEW_TECHNICAL_ID, None)
    )
    assert KEY_CHECK in error
    error = _refused(
        migration_db,
        f'UPDATE {EVENTS} SET {KEY} = :key WHERE id = :id',
        {'key': 'final', 'id': OFFER_ID},
    )
    assert KEY_CHECK in error
    # A key with no interview type row is refused by the key's FK.
    error = _refused(
        migration_db,
        _KEY_INSERT_EVENT,
        _key_event(NEW_TECHNICAL_ID, 'no_such_type'),
    )
    assert KEY_FK in error


def test_after_the_upgrade_the_image_before_adr_0029_cannot_write(
    migration_db: str,
) -> None:
    """Why release C waits for release B in production: the previous image
    names the legacy column, which is gone."""
    _upgraded(migration_db)

    with pytest.raises(DBAPIError, match=LEGACY):
        _apply(
            migration_db,
            [
                (
                    _OLD_IMAGE_INSERT_EVENT,
                    _old_image_event(
                        OLD_IMAGE_ID, 'interview', interview_type='final'
                    ),
                )
            ],
        )
    assert OLD_IMAGE_ID not in _events(migration_db)


# --------------------------------------------------------------------------
# Downgrade: the legacy column refilled from the key
# --------------------------------------------------------------------------


def test_the_downgrade_refills_the_legacy_column_from_the_key(
    migration_db: str,
) -> None:
    _at_parent(migration_db)
    parent_schema = _schema(migration_db)
    _upgrade(migration_db, REVISION)
    _release_b_writes(migration_db)
    _run(_orm_write(migration_db))
    written = _events(migration_db)

    _downgrade(migration_db, PARENT_REVISION)

    assert _version(migration_db) == PARENT_REVISION
    assert _schema(migration_db) == parent_schema
    events = _events(migration_db)
    # Every key and every other value as release B left them; the legacy
    # column stands for the key again on every row.
    assert {
        event_id: {k: v for k, v in row.items() if k != LEGACY}
        for event_id, row in events.items()
    } == {
        event_id: {k: v for k, v in row.items() if k != LEGACY_OLD}
        for event_id, row in written.items()
    }
    for row in events.values():
        assert row[LEGACY] == _legacy_of(row[KEY])
    # The admin key reads unknown, a seeded key itself, a denial nothing.
    assert events[NEW_ADMIN_KEY_ID][LEGACY] == 'unknown'
    assert events[B_ADMIN_KEY_ID][LEGACY] == 'unknown'
    assert events[INTERVIEW_IDS['hiring_manager']][LEGACY] == 'unknown'
    assert events[NEW_TECHNICAL_ID][LEGACY] == 'technical'
    assert events[INTERVIEW_IDS['technical']][LEGACY] == 'cultural'
    assert events[ORM_EVENT_ID][LEGACY] == 'initial_screening'
    assert events[INTERVIEW_IDS['take_home']][LEGACY] is None
    assert events[OFFER_ID][LEGACY] is None
    assert events[DENIED_ID][LEGACY] is None
    # The rows release B did not touch keep their legacy value.
    for kind in ('unknown', 'initial_screening', 'cultural', 'final'):
        assert events[INTERVIEW_IDS[kind]][LEGACY] == kind


def test_after_the_downgrade_both_images_write_again(
    migration_db: str,
) -> None:
    """The trigger is back: the image before ADR-0029 writes the legacy
    column and the key follows; release B writes the key and the legacy
    column follows. The legacy CHECK and index hold on their own."""
    _upgraded(migration_db)
    _downgrade(migration_db, PARENT_REVISION)

    _apply(
        migration_db,
        [
            (
                _OLD_IMAGE_INSERT_EVENT,
                _old_image_event(
                    OLD_IMAGE_ID,
                    'interview',
                    application_id=APP_B,
                    interview_type='take_home',
                ),
            ),
            (_KEY_INSERT_EVENT, _key_event(NEW_ADMIN_KEY_ID, ADMIN_KEY)),
        ],
    )
    events = _events(migration_db)
    assert (events[OLD_IMAGE_ID][LEGACY], events[OLD_IMAGE_ID][KEY]) == (
        'take_home',
        'take_home',
    )
    assert (
        events[NEW_ADMIN_KEY_ID][LEGACY],
        events[NEW_ADMIN_KEY_ID][KEY],
    ) == ('unknown', ADMIN_KEY)

    # With the trigger off, each legacy object refuses on its own.
    disable = f'ALTER TABLE {EVENTS} DISABLE TRIGGER {SYNC_TRIGGER}'
    with pytest.raises(IntegrityError) as caught:
        _apply(
            migration_db,
            [
                (disable, {}),
                (
                    f'UPDATE {EVENTS} SET {LEGACY} = NULL WHERE id = :id',
                    {'id': INTERVIEW_IDS['final']},
                ),
            ],
        )
    assert LEGACY_CHECK in str(caught.value)
    assert KEY_CHECK not in str(caught.value)
    with pytest.raises(IntegrityError) as caught:
        _apply(
            migration_db,
            [
                (disable, {}),
                (
                    f'UPDATE {EVENTS} SET {LEGACY} = '
                    "'initial_screening'::interview_type WHERE id = :id",
                    {'id': INTERVIEW_IDS['final']},
                ),
            ],
        )
    assert f'"{LEGACY_UNIQUE}"' in str(caught.value)


def test_a_re_upgrade_keeps_what_the_previous_image_wrote(
    migration_db: str,
) -> None:
    _upgraded(migration_db)
    _downgrade(migration_db, PARENT_REVISION)
    _apply(
        migration_db,
        [
            (
                _OLD_IMAGE_INSERT_EVENT,
                _old_image_event(
                    OLD_IMAGE_ID,
                    'interview',
                    application_id=APP_B,
                    interview_type='hiring_manager',
                ),
            ),
        ],
    )
    before = _events(migration_db)

    _upgrade(migration_db, REVISION)

    events = _events(migration_db)
    assert events == _renamed(before, LEGACY, LEGACY_OLD)
    assert events[OLD_IMAGE_ID][KEY] == 'hiring_manager'
    assert events[OLD_IMAGE_ID][LEGACY_OLD] == 'hiring_manager'


def test_rolling_back_through_release_a_keeps_every_interview_type(
    migration_db: str,
) -> None:
    """Release C, then release A rolled back: the image before ADR-0029
    finds every event's interview type in the legacy column, an admin's key
    as unknown, and the key kept as ``interview_type_key_old``."""
    _upgraded(migration_db)
    _release_b_writes(migration_db)
    keys = {
        event_id: row[KEY] for event_id, row in _events(migration_db).items()
    }

    _downgrade(migration_db, PARENT_REVISION)
    _downgrade(migration_db, RELEASE_A_PARENT)

    assert _version(migration_db) == RELEASE_A_PARENT
    events = _events(migration_db)
    assert {
        event_id: row[f'{KEY}_old'] for event_id, row in events.items()
    } == (keys)
    for event_id, row in events.items():
        assert row[LEGACY] == _legacy_of(keys[event_id])
    assert KEY not in events[OFFER_ID]


# --------------------------------------------------------------------------
# Nothing missing: the migrated table is what the ORM maps, plus _old
# --------------------------------------------------------------------------


def test_the_migrated_events_table_is_the_orm_one_plus_the_old_column(
    migration_db: str,
) -> None:
    from app.domain.models import Base

    _upgrade(migration_db, REVISION)
    migrated = (
        _column_types(migration_db, EVENTS),
        _constraints(migration_db, EVENTS),
        _index_defs(migration_db, EVENTS),
        {name for name in _triggers(migration_db) if name[0] == EVENTS},
    )

    _apply(
        migration_db,
        [
            ('DROP SCHEMA public CASCADE', {}),
            ('CREATE SCHEMA public', {}),
        ],
    )

    async def create_all() -> None:
        engine = create_async_engine(migration_db, poolclass=NullPool)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        finally:
            await engine.dispose()

    _run(create_all())
    columns, constraints, indexes, triggers = migrated
    retired = {(EVENTS, LEGACY_OLD), *EARLIER_RETIRED_EVENT_COLUMNS}

    assert set(columns) - set(_column_types(migration_db, EVENTS)) == retired
    assert {
        name: shape for name, shape in columns.items() if name not in retired
    } == _column_types(migration_db, EVENTS)
    assert constraints == _constraints(migration_db, EVENTS)
    assert indexes == _index_defs(migration_db, EVENTS)
    assert triggers == set()
