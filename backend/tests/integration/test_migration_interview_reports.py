"""Round-trip test for revision ``8064c71d218a`` (release A of plan 0024,
ADR-0029): ``interview_types``, ``report_stage_types`` and their topics,
``stage_reports``, ``stage_report_topics``, ``stage_report_flags``,
``timeline_events.interview_type_key`` with its transitional sync trigger,
``timeline_events.occurred``, two ``applications`` indexes and the
``interview_reports`` / ``platform_insights`` feature rows.

``.claude/rules/migration-tests.md`` 2: this drives the **real Alembic
chain** against a dedicated testcontainers Postgres - upgrade to the
revision, downgrade to its parent ``11a92f3a9dc1``, upgrade again - seeding
an event of every legacy type at the parent and asserting the data after
each step.

What is asserted here:

* the upgrade backfills ``interview_type_key`` from every legacy interview
  type, leaves offers and denials without one, and seeds the seven
  interview types and the seven report stage types with today's names;
* the image in production keeps writing: an insert or an update that sets
  only the legacy column fills the key (raw SQL and the running ORM model);
  a key-only write, as release B will make, fills the legacy column, with
  ``unknown`` for a key outside the seven;
* a second ``initial_screening`` on one application is refused through
  either column, and each unique index refuses it on its own;
* the CHECKs of the new tables hold their rules;
* the downgrade leaves every new table and column as ``_old`` with its rows,
  the legacy column intact, the feature rows kept; the previous image writes
  again;
* the re-upgrade equals the first upgrade, and refills the key of the rows
  the previous image wrote or edited in between;
* the re-upgrade seeds nothing into a re-adopted table: a seed row an admin
  deleted stays deleted, an edited one stays edited; only a deleted
  interview type the previous image wrote again comes back, archived;
* nothing is missing after the upgrade, only renamed ``_old``;
* release B maps the managed lists, ``stage_reports`` and the key by the
  revision's names and definitions (``create_all`` builds them
  identically), and nothing in ``app/`` maps or names an ``_old`` object,
  the legacy column or the trigger.

Plumbing is copied from ``tests/integration/test_migration_mcp_sessions.py``
and ``tests/integration/test_migration_cvs_feature_event_types.py``.

Every user, application and report here is invented.
"""

import asyncio
import importlib.util
import inspect
import re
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
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from testcontainers.postgres import PostgresContainer

from app.config.settings import envs
from app.core.enums import EventType, InterviewType
from app.domain.models import TimelineEventModel

REVISION = '8064c71d218a'
PARENT_REVISION = '11a92f3a9dc1'

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_ALEMBIC_INI = _BACKEND_ROOT / 'alembic.ini'
_APP_ROOT = _BACKEND_ROOT / 'app'
_MIGRATION_PATH = (
    _BACKEND_ROOT
    / 'migrations'
    / 'versions'
    / f'{REVISION}_interview_reports_expand.py'
)

NEW_TABLES = (
    'report_stage_types',
    'report_stage_topics',
    'interview_types',
    'stage_reports',
    'stage_report_topics',
    'stage_report_flags',
)
EVENTS = 'timeline_events'
KEY = 'interview_type_key'
OCCURRED = 'occurred'
NEW_EVENT_COLUMNS = (KEY, OCCURRED)

KEY_FK = 'fk_timeline_events_interview_type_key'
KEY_CHECK = 'ck_timeline_events_interview_type_key'
LEGACY_CHECK = 'ck_timeline_events_interview_type'
KEY_UNIQUE = 'uq_timeline_events_one_initial_screening_key'
LEGACY_UNIQUE = 'uq_timeline_events_one_initial_screening'
SYNC_FUNCTION = 'timeline_events_interview_type_sync'
SYNC_TRIGGER = 'trg_timeline_events_interview_type_sync'
APPLICATION_INDEXES = {
    'ix_applications_company_id': (
        'CREATE INDEX ix_applications_company_id ON public.applications '
        'USING btree (company_id)'
    ),
    'ix_applications_platform_id': (
        'CREATE INDEX ix_applications_platform_id ON public.applications '
        'USING btree (platform_id)'
    ),
}
KEY_CHECK_DEF = (
    "CHECK ((((event_type = 'interview'::event_type) "
    'AND (interview_type_key IS NOT NULL)) '
    "OR ((event_type <> 'interview'::event_type) "
    'AND (interview_type_key IS NULL))))'
)
KEY_FK_DEF = (
    'FOREIGN KEY (interview_type_key) REFERENCES interview_types(key) '
    'ON DELETE RESTRICT'
)

# R-025: today's seven interview types, in ``InterviewType`` order, with the
# names of ``timeline.interviewType.*`` in ``frontend/src/i18n/messages``
# (``en.json`` / ``pt-BR.json``) and the stage type each pre-fills.
INTERVIEW_TYPE_SEEDS = [
    ('unknown', 'Unknown', 'Desconhecida', True, 'other'),
    (
        'initial_screening',
        'Initial screening',
        'Triagem inicial',
        False,
        'screening',
    ),
    ('technical', 'Technical', 'Técnica', False, 'technical'),
    ('cultural', 'Cultural', 'Cultural', False, 'cultural'),
    ('hiring_manager', 'Hiring manager', 'Gestor da vaga', False, 'manager'),
    ('take_home', 'Take-home', 'Desafio para casa', False, 'take_home'),
    ('final', 'Final', 'Final', False, 'final'),
]
# R-025: the six stage types plus Other (system, last), named and topped as
# on the approved board ``AdminStages`` (English topics), with the
# Portuguese topics this revision writes for the owner to review.
STAGE_TYPE_SEEDS = [
    (
        'screening',
        'Screening',
        'Triagem',
        False,
        [
            ('Background', 'Experiência'),
            ('Salary', 'Salário'),
            ('Notice period', 'Aviso prévio'),
            ('English', 'Inglês'),
            ('Remote work', 'Trabalho remoto'),
            ('Why us', 'Por que a empresa'),
        ],
    ),
    (
        'technical',
        'Technical',
        'Técnica',
        False,
        [
            ('System design', 'Design de sistemas'),
            ('Algorithms', 'Algoritmos'),
            ('Live coding', 'Código ao vivo'),
            ('SQL', 'SQL'),
            ('APIs', 'APIs'),
            ('Testing', 'Testes'),
        ],
    ),
    (
        'cultural',
        'Cultural',
        'Cultural',
        False,
        [
            ('Values', 'Valores'),
            ('Conflict', 'Conflitos'),
            ('Teamwork', 'Trabalho em equipe'),
            ('Feedback', 'Feedback'),
            ('Failure story', 'História de fracasso'),
            ('Ownership', 'Senso de dono'),
        ],
    ),
    (
        'manager',
        'Manager',
        'Gestor',
        False,
        [
            ('Past projects', 'Projetos anteriores'),
            ('Team fit', 'Encaixe no time'),
            ('Leadership', 'Liderança'),
            ('Career goals', 'Objetivos de carreira'),
            ('Salary', 'Salário'),
            ('Remote work', 'Trabalho remoto'),
        ],
    ),
    (
        'take_home',
        'Take-home',
        'Desafio para casa',
        False,
        [
            ('Build an API', 'Construir uma API'),
            ('Frontend task', 'Tarefa de frontend'),
            ('Data task', 'Tarefa de dados'),
            ('Code review', 'Revisão de código'),
            ('Time limit', 'Prazo'),
            ('Docs', 'Documentação'),
        ],
    ),
    (
        'final',
        'Final',
        'Final',
        False,
        [
            ('Founders', 'Fundadores'),
            ('Vision', 'Visão'),
            ('Salary', 'Salário'),
            ('References', 'Referências'),
            ('Start date', 'Data de início'),
            ('Q&A', 'Perguntas e respostas'),
        ],
    ),
    (
        'other',
        'Other',
        'Outro',
        True,
        [
            ('Background', 'Experiência'),
            ('Salary', 'Salário'),
            ('Q&A', 'Perguntas e respostas'),
        ],
    ),
]
FEATURE_SEEDS = {
    'interview_reports': 'Interview reports',
    'platform_insights': 'Job platform insights',
}

USER_A = 8064000000000000001
USER_B = 8064000000000000002
PLATFORM_ID = 8064000000000000101
COMPANY_ID = 8064000000000000151
APP_A = 8064000000000000201
APP_B = 8064000000000000202

# One interview of every legacy type on APP_A, then an offer and a denial.
INTERVIEW_IDS: dict[str, int] = {
    kind: 8064000000000000300 + n
    for n, kind in enumerate(
        (
            'unknown',
            'initial_screening',
            'technical',
            'cultural',
            'hiring_manager',
            'take_home',
            'final',
        ),
        start=1,
    )
}
OFFER_ID = 8064000000000000311
DENIED_ID = 8064000000000000312
NEW_EVENT_ID = 8064000000000000321
REPORT_ID = 8064000000000000401
REPORT_TOPIC_ID = 8064000000000000411
FLAG_ID = 8064000000000000421
CASE_STUDY_ID = 8064000000000000501

CREATED = datetime(2026, 11, 2, 9, 30, tzinfo=timezone.utc)
UPDATED = datetime(2026, 11, 3, 18, 45, tzinfo=timezone.utc)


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


def _refused(
    url: str,
    statement: str,
    params: dict[str, Any],
    before: tuple[str, ...] = (),
) -> str:
    """Run ``before`` then ``statement`` in one transaction, expecting an
    IntegrityError; return its text so a caller can check *which*
    constraint refused it. The transaction rolls back, ``before``
    included."""
    statements = [(sql, {}) for sql in before] + [(statement, params)]
    with pytest.raises(IntegrityError) as caught:
        _apply(url, statements)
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


def _load_migration_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        'interview_reports_migration_under_test', _MIGRATION_PATH
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


def _column_types(url: str) -> dict[tuple[str, str], dict[str, Any]]:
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
    }


def _nullable(
    data_type: str, udt_name: str, length: int | None = None
) -> dict[str, Any]:
    """A nullable column without a default, as ``_column_types`` reads it."""
    return {
        'data_type': data_type,
        'udt_name': udt_name,
        'character_maximum_length': length,
        'numeric_precision': None,
        'numeric_scale': None,
        'is_nullable': 'YES',
        'column_default': None,
    }


KEY_COLUMN_TYPE = _nullable('character varying', 'varchar', 40)
OCCURRED_COLUMN_TYPE = _nullable('boolean', 'bool')


def _tables(url: str) -> set[str]:
    return {
        row['table_name']
        for row in _query(
            url,
            'SELECT table_name FROM information_schema.tables '
            "WHERE table_schema = 'public'",
        )
    }


def _constraints(url: str) -> dict[tuple[str, str], str]:
    """(table, constraint) -> definition, for every table."""
    return {
        (row['tbl'], row['conname']): row['def']
        for row in _query(
            url,
            'SELECT c.conrelid::regclass::text AS tbl, c.conname, '
            'pg_get_constraintdef(c.oid) AS def FROM pg_constraint c '
            'JOIN pg_namespace n ON n.oid = c.connamespace '
            "WHERE n.nspname = 'public' AND c.conrelid <> 0",
        )
    }


def _index_defs(url: str) -> dict[str, str]:
    return {
        row['indexname']: row['indexdef']
        for row in _query(
            url,
            'SELECT indexname, indexdef FROM pg_indexes '
            "WHERE schemaname = 'public'",
        )
    }


def _index_tables(url: str) -> dict[str, str]:
    return {
        row['indexname']: row['tablename']
        for row in _query(
            url,
            'SELECT indexname, tablename FROM pg_indexes '
            "WHERE schemaname = 'public'",
        )
    }


def _triggers(url: str) -> set[tuple[str, str]]:
    return {
        (row['tbl'], row['tgname'])
        for row in _query(
            url,
            'SELECT tgrelid::regclass::text AS tbl, tgname FROM pg_trigger '
            'WHERE NOT tgisinternal',
        )
    }


def _functions(url: str) -> set[str]:
    return {
        row['proname']
        for row in _query(
            url,
            'SELECT p.proname FROM pg_proc p '
            'JOIN pg_namespace n ON n.oid = p.pronamespace '
            "WHERE n.nspname = 'public'",
        )
    }


def _version(url: str) -> str:
    rows = _query(url, 'SELECT version_num FROM alembic_version')
    assert len(rows) == 1
    return rows[0]['version_num']


def _rows(url: str, table: str) -> list[dict[str, Any]]:
    return _query(url, f'SELECT * FROM {table} ORDER BY id')


def _events(url: str) -> dict[int, dict[str, Any]]:
    return {row['id']: row for row in _rows(url, EVENTS)}


def _event(url: str, event_id: int) -> dict[str, Any]:
    return _events(url)[event_id]


def _without(
    rows: dict[int, dict[str, Any]], columns: tuple[str, ...]
) -> dict[int, dict[str, Any]]:
    return {
        row_id: {k: v for k, v in row.items() if k not in columns}
        for row_id, row in rows.items()
    }


def _features(url: str) -> list[dict[str, Any]]:
    return _query(
        url,
        'SELECT id, key, name, description, stage, released_at '
        'FROM features WHERE key = ANY(:keys) ORDER BY key',
        {'keys': list(FEATURE_SEEDS)},
    )


def _feature_list_rows(url: str) -> int:
    return _query(
        url,
        'SELECT (SELECT count(*) FROM feature_beta_users b '
        'JOIN features f ON f.id = b.feature_id WHERE f.key = ANY(:keys)) '
        '+ (SELECT count(*) FROM feature_admin_opt_outs o '
        'JOIN features f ON f.id = o.feature_id WHERE f.key = ANY(:keys)) '
        'AS n',
        {'keys': list(FEATURE_SEEDS)},
    )[0]['n']


def _new_table_rows(url: str, suffix: str = '') -> dict[str, Any]:
    return {table: _rows(url, f'{table}{suffix}') for table in NEW_TABLES}


def _schema(url: str) -> tuple[Any, ...]:
    return (
        _tables(url),
        _column_types(url),
        _constraints(url),
        _index_defs(url),
        _triggers(url),
        _functions(url),
    )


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

# The statement the image in production runs: no key, no ``occurred``.
_PARENT_INSERT_EVENT = (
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

# The statement release B will run: the key, never the legacy column.
_KEY_INSERT_EVENT = (
    'INSERT INTO timeline_events '
    '(id, application_id, user_id, event_type, interview_type_key, '
    'event_date, occurred, created_at) '
    "VALUES (:id, :application_id, :user_id, 'interview', :key, "
    ':event_date, :occurred, :created_at)'
)

# Both columns in one statement, as neither image writes them; with the
# trigger off they can disagree, so each constraint is seen on its own.
_BOTH_INSERT_EVENT = (
    'INSERT INTO timeline_events '
    '(id, application_id, user_id, event_type, interview_type, '
    'interview_type_key, event_date, salary_amount, salary_currency, '
    'salary_period, denied_reason, created_at, updated_at) '
    'VALUES (:id, :application_id, :user_id, '
    'CAST(:event_type AS event_type), '
    'CAST(:interview_type AS interview_type), :key, :event_date, '
    ':salary_amount, CAST(:salary_currency AS currency), '
    'CAST(:salary_period AS salaryperiod), '
    'CAST(:denied_reason AS denied_reason), :created_at, :updated_at)'
)
DISABLE_SYNC = (f'ALTER TABLE {EVENTS} DISABLE TRIGGER {SYNC_TRIGGER}',)

_INSERT_INTERVIEW_TYPE = (
    'INSERT INTO interview_types '
    '(id, created_at, key, name_en, name_pt_br, sort_order, '
    'report_stage_type_id) '
    'SELECT :id, :created_at, :key, :name_en, :name_pt_br, 8, s.id '
    'FROM report_stage_types s WHERE s.key = :stage'
)

_INSERT_REPORT = (
    'INSERT INTO stage_reports '
    '(id, created_at, timeline_event_id, user_id, public_id, kind, skipped, '
    'report_stage_type_id, stage_name, difficulty, notes, how, feedback, '
    'negotiation) '
    'VALUES (:id, :created_at, :event_id, :user_id, :public_id, :kind, '
    ':skipped, (SELECT id FROM report_stage_types WHERE key = :stage), '
    ':stage_name, :difficulty, :notes, :how, :feedback, :negotiation)'
)


def _event_params(event_id: int, event_type: str, **over: Any) -> dict:
    params: dict[str, Any] = {
        'id': event_id,
        'application_id': APP_A,
        'user_id': USER_A,
        'event_type': event_type,
        'interview_type': None,
        'event_date': date(2026, 11, 1),
        'salary_amount': None,
        'salary_currency': None,
        'salary_period': None,
        'denied_reason': None,
        'created_at': CREATED,
        'updated_at': UPDATED,
    }
    params.update(over)
    return params


def _interview(event_id: int, kind: str, **over: Any) -> dict:
    return _event_params(event_id, 'interview', interview_type=kind, **over)


def _key_event(event_id: int, key: str | None, **over: Any) -> dict:
    params: dict[str, Any] = {
        'id': event_id,
        'application_id': APP_B,
        'user_id': USER_A,
        'key': key,
        'event_date': date(2026, 11, 20),
        'occurred': None,
        'created_at': CREATED,
    }
    params.update(over)
    return params


def _both_event(
    event_id: int,
    legacy: str | None,
    key: str | None,
    event_type: str = 'interview',
    **over: Any,
) -> dict:
    """Parameters of ``_BOTH_INSERT_EVENT``, on APP_B unless told."""
    return _event_params(
        event_id,
        event_type,
        **{
            'application_id': APP_B,
            'interview_type': legacy,
            'key': key,
            **over,
        },
    )


def _report(**over: Any) -> dict[str, Any]:
    params: dict[str, Any] = {
        'id': REPORT_ID,
        'created_at': CREATED,
        'event_id': INTERVIEW_IDS['technical'],
        'user_id': USER_A,
        'public_id': 'invented-public-id-001',
        'kind': 'interview',
        'skipped': False,
        'stage': 'technical',
        'stage_name': None,
        'difficulty': 4,
        'notes': 'Invented notes: a payments ledger, then a slow query.',
        'how': None,
        'feedback': None,
        'negotiation': None,
    }
    params.update(over)
    return params


def _seed_at_parent(url: str) -> None:
    statements: list[tuple[str, dict[str, Any]]] = [
        (
            _INSERT_USER,
            {
                'id': user_id,
                'username': name,
                'email': f'{name}@example.com',
                'created_at': CREATED,
            },
        )
        for user_id, name in (
            (USER_A, 'reports_user_a'),
            (USER_B, 'reports_user_b'),
        )
    ]
    statements += [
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
    ]
    statements += [
        (
            _INSERT_APPLICATION,
            {
                'id': app_id,
                'user_id': USER_A,
                'platform_id': PLATFORM_ID,
                'company_id': COMPANY_ID,
                'day': date(2026, 10, 30),
                'created_at': CREATED,
            },
        )
        for app_id in (APP_A, APP_B)
    ]
    statements += [
        (_PARENT_INSERT_EVENT, _interview(event_id, kind))
        for kind, event_id in INTERVIEW_IDS.items()
    ]
    statements += [
        (
            _PARENT_INSERT_EVENT,
            _event_params(
                OFFER_ID,
                'offer',
                salary_amount=Decimal('5000.00'),
                salary_currency='USD',
                salary_period='MONTHLY',
            ),
        ),
        (
            _PARENT_INSERT_EVENT,
            _event_params(DENIED_ID, 'denied', denied_reason='ghosted'),
        ),
    ]
    _apply(url, statements)


def _at_parent(url: str) -> None:
    _upgrade(url, PARENT_REVISION)
    _seed_at_parent(url)


def _upgraded(url: str) -> None:
    _at_parent(url)
    _upgrade(url, REVISION)


def _add_case_study(url: str) -> None:
    """An interview type an admin will create in release B."""
    _apply(
        url,
        [
            (
                _INSERT_INTERVIEW_TYPE,
                {
                    'id': CASE_STUDY_ID,
                    'created_at': CREATED,
                    'key': 'case_study',
                    'name_en': 'Case study',
                    'name_pt_br': 'Estudo de caso',
                    'stage': 'technical',
                },
            )
        ],
    )


def _fill_new_tables(url: str) -> None:
    """A report with a topic and a flag, so the round trip carries rows in
    every new table (the seeds fill the other three)."""
    _apply(
        url,
        [
            (_INSERT_REPORT, _report()),
            (
                'INSERT INTO stage_report_topics '
                '(id, created_at, stage_report_id, report_stage_topic_id, '
                'label, position) '
                'SELECT :id, :now, :report_id, t.id, t.label_en, 1 '
                'FROM report_stage_topics t '
                "WHERE t.label_en = 'System design'",
                {
                    'id': REPORT_TOPIC_ID,
                    'now': CREATED,
                    'report_id': REPORT_ID,
                },
            ),
            (
                'INSERT INTO stage_report_flags '
                '(id, created_at, stage_report_id, user_id, reason, '
                'details) '
                "VALUES (:id, :now, :report_id, :user_id, 'other_company', "
                "'Invented: this was another company')",
                {
                    'id': FLAG_ID,
                    'now': CREATED,
                    'report_id': REPORT_ID,
                    'user_id': USER_B,
                },
            ),
        ],
    )


# --------------------------------------------------------------------------
# non-destructive-migrations.md 1, 2 - source inspection
# --------------------------------------------------------------------------


def test_upgrade_drops_nothing_and_downgrade_is_real() -> None:
    module = _load_migration_module()
    whole_source = _MIGRATION_PATH.read_text()
    downgrade_source = inspect.getsource(module.downgrade)
    upgrade_side = [
        inspect.getsource(member)
        for name, member in inspect.getmembers(module, inspect.isfunction)
        if member.__module__ == module.__name__ and name != 'downgrade'
    ]
    upgrade_side += [
        module.SYNC_FUNCTION_SQL,
        module.SYNC_TRIGGER_SQL,
        module.BACKFILL_SQL,
        module.KEY_CHECK_SQL,
    ]

    assert 'op.drop_column' not in whole_source
    assert 'op.drop_table' not in whole_source
    for source in upgrade_side:
        assert 'DROP ' not in source
        assert 'drop_' not in source
    assert 'pass' not in downgrade_source
    assert 'rename_table' in downgrade_source
    assert '_retire_column(bind, KEY' in downgrade_source
    assert '_retire_column(bind, OCCURRED' in downgrade_source


def test_the_revision_is_a_new_child_of_the_feedback_catalog_contract() -> None:
    module = _load_migration_module()

    assert module.revision == REVISION
    assert module.down_revision == PARENT_REVISION


# --------------------------------------------------------------------------
# Release B maps the new objects by the revision's names, never an ``_old``
# one, and ``create_all`` (the test schema) builds them identically
# --------------------------------------------------------------------------

# Release B (plan 0024 ``## Data`` B) maps these; the rest come later.
MAPPED_TABLES = (
    'report_stage_types',
    'report_stage_topics',
    'interview_types',
    'stage_reports',
    'stage_report_topics',
    'stage_report_flags',
)


def test_app_maps_the_key_and_never_an_old_object_or_the_trigger() -> None:
    """Release B reads and writes the key, never the legacy column; no
    ``_old`` table or column is mapped or named in ``app/``, and the
    transitional trigger is the database's business only
    (non-destructive-migrations.md 7)."""
    from app.domain.models import Base

    mapped_tables = set(Base.metadata.tables)
    for table in MAPPED_TABLES:
        assert table in mapped_tables, table
    for table in NEW_TABLES:
        assert f'{table}_old' not in mapped_tables
    event_columns = {c.name for c in TimelineEventModel.__table__.columns}
    assert KEY in event_columns
    assert 'interview_type' not in event_columns
    assert event_columns.isdisjoint({f'{KEY}_old', f'{OCCURRED}_old'})

    old_names = [f'{name}_old' for name in (*NEW_TABLES, KEY, OCCURRED)]
    # The legacy CHECK's name is a prefix of the key's: matched whole.
    legacy_check = re.compile(rf'\b{LEGACY_CHECK}\b')
    for path in _APP_ROOT.rglob('*.py'):
        source = path.read_text()
        for name in (*old_names, SYNC_FUNCTION, SYNC_TRIGGER):
            assert name not in source, (str(path), name)
        assert legacy_check.search(source) is None, (str(path), LEGACY_CHECK)


def _mapped_catalog(url: str) -> dict[str, Any]:
    """The columns (type, length, nullability, default), constraints and
    indexes of the mapped tables, and ``timeline_events.interview_type_key``
    with its own three, by name and definition."""
    keyed = {KEY_CHECK, KEY_FK, KEY_UNIQUE, *APPLICATION_INDEXES}
    columns = {
        (table, column): definition
        for (table, column), definition in _column_types(url).items()
        if table in MAPPED_TABLES or (table, column) == (EVENTS, KEY)
    }
    constraints = {
        (f'{table}.{name}', definition)
        for (table, name), definition in _constraints(url).items()
        if table in MAPPED_TABLES or name in keyed
    }
    tables = _index_tables(url)
    indexes = {
        (name, definition)
        for name, definition in _index_defs(url).items()
        if tables[name] in MAPPED_TABLES or name in keyed
    }
    return {'columns': columns, 'constraints': constraints, 'indexes': indexes}


def test_create_all_builds_the_mapped_objects_as_the_revision_does(
    migration_db: str,
) -> None:
    """Column types, lengths, nullability and defaults, names, FK targets
    and ``ON DELETE``, UNIQUE, CHECK, PKs and indexes of what release B
    maps: the ORM's ``create_all`` (the test schema) and this revision build
    them identically."""
    from app.domain.models import Base

    _upgraded(migration_db)
    migrated = _mapped_catalog(migration_db)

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
    created = _mapped_catalog(migration_db)

    assert created == migrated
    assert migrated['columns'][(EVENTS, KEY)] == KEY_COLUMN_TYPE
    assert {table for table, _ in migrated['columns']} == {
        *MAPPED_TABLES,
        EVENTS,
    }
    names = {name for name, _ in migrated['constraints']}
    assert f'{EVENTS}.{KEY_CHECK}' in names
    assert f'{EVENTS}.{KEY_FK}' in names
    assert KEY_UNIQUE in {name for name, _ in migrated['indexes']}
    assert 'stage_reports.ck_stage_reports_offer' in names
    assert 'stage_report_flags.ck_stage_report_flags_resolution' in names
    assert {
        (name, definition)
        for name, definition in migrated['indexes']
        if name in APPLICATION_INDEXES
    } == set(APPLICATION_INDEXES.items())


# --------------------------------------------------------------------------
# Round trip - migration-tests.md 2, 3, 4
# --------------------------------------------------------------------------


def test_round_trip_upgrade_downgrade_upgrade(migration_db: str) -> None:
    _at_parent(migration_db)
    parent_tables = _tables(migration_db)
    parent_types = _column_types(migration_db)
    parent_columns = set(parent_types)
    parent_constraints = _constraints(migration_db)
    parent_indexes = _index_defs(migration_db)
    parent_triggers = _triggers(migration_db)
    parent_functions = _functions(migration_db)
    parent_events = _events(migration_db)
    assert len(parent_events) == len(INTERVIEW_IDS) + 2
    assert not parent_tables & set(NEW_TABLES)
    assert not set(APPLICATION_INDEXES) & set(parent_indexes)

    # -- 1. Upgrade.
    _upgrade(migration_db, REVISION)

    assert _version(migration_db) == REVISION
    assert _tables(migration_db) == parent_tables | set(NEW_TABLES)
    first_types = _column_types(migration_db)
    first_columns = set(first_types)
    # Nothing that existed is missing or changed; the events gain two
    # nullable columns without a default.
    assert {
        column: column_type
        for column, column_type in first_types.items()
        if column in parent_columns
    } == parent_types
    assert {
        (table, column)
        for table, column in first_columns - parent_columns
        if table not in NEW_TABLES
    } == {(EVENTS, KEY), (EVENTS, OCCURRED)}
    assert first_types[EVENTS, KEY] == KEY_COLUMN_TYPE
    assert first_types[EVENTS, OCCURRED] == OCCURRED_COLUMN_TYPE
    # Every event keeps every value it had; an interview's key is its
    # legacy type, an offer and a denial carry none; nobody was asked yet.
    events = _events(migration_db)
    assert _without(events, NEW_EVENT_COLUMNS) == parent_events
    for kind, event_id in INTERVIEW_IDS.items():
        assert events[event_id][KEY] == kind
        assert events[event_id]['interview_type'] == kind
    assert events[OFFER_ID][KEY] is None
    assert events[DENIED_ID][KEY] is None
    assert {row[OCCURRED] for row in events.values()} == {None}

    first_constraints = _constraints(migration_db)
    assert first_constraints[EVENTS, KEY_CHECK] == KEY_CHECK_DEF
    assert first_constraints[EVENTS, KEY_FK] == KEY_FK_DEF
    # The parent's constraints are all still there, unchanged.
    assert {
        name: definition
        for name, definition in first_constraints.items()
        if name in parent_constraints
    } == parent_constraints
    first_indexes = _index_defs(migration_db)
    assert {
        name: definition
        for name, definition in first_indexes.items()
        if name in parent_indexes
    } == parent_indexes
    assert first_indexes[KEY_UNIQUE] == (
        f'CREATE UNIQUE INDEX {KEY_UNIQUE} ON public.timeline_events '
        'USING btree (application_id) WHERE ((interview_type_key)::text = '
        "'initial_screening'::text)"
    )
    for name, definition in APPLICATION_INDEXES.items():
        assert first_indexes[name] == definition
    assert _triggers(migration_db) == parent_triggers | {(EVENTS, SYNC_TRIGGER)}
    assert _functions(migration_db) == parent_functions | {SYNC_FUNCTION}

    first_features = _features(migration_db)
    assert {row['key']: row['name'] for row in first_features} == (
        FEATURE_SEEDS
    )
    assert {row['stage'] for row in first_features} == {'beta'}
    assert {row['released_at'] for row in first_features} == {None}
    assert all(row['description'] for row in first_features)
    assert _feature_list_rows(migration_db) == 0

    _fill_new_tables(migration_db)
    first_schema = _schema(migration_db)
    first_rows = _new_table_rows(migration_db)
    first_events = _events(migration_db)
    for table in NEW_TABLES:
        assert first_rows[table], table

    # -- 2. Downgrade: every new object becomes _old with its rows.
    _downgrade(migration_db, PARENT_REVISION)

    assert _version(migration_db) == PARENT_REVISION
    old_tables = {f'{table}_old' for table in NEW_TABLES}
    assert _tables(migration_db) == parent_tables | old_tables
    # The parent's columns as they were; every new column, as _old, as it
    # was after the upgrade.
    assert _column_types(migration_db) == {
        **parent_types,
        **{
            (f'{table}_old', column): column_type
            for (table, column), column_type in first_types.items()
            if table in NEW_TABLES
        },
        (EVENTS, f'{KEY}_old'): KEY_COLUMN_TYPE,
        (EVENTS, f'{OCCURRED}_old'): OCCURRED_COLUMN_TYPE,
    }
    assert _new_table_rows(migration_db, '_old') == first_rows
    # The legacy column is intact; the key stays beside it as _old.
    down_events = _events(migration_db)
    assert (
        _without(down_events, (f'{KEY}_old', f'{OCCURRED}_old'))
        == parent_events
    )
    assert {
        event_id: row[f'{KEY}_old'] for event_id, row in down_events.items()
    } == {event_id: row[KEY] for event_id, row in first_events.items()}
    # The parent's constraints and indexes, plus what travelled with the
    # renamed objects: the key's FK and the _old tables' own.
    down_constraints = _constraints(migration_db)
    assert {
        name: definition
        for name, definition in down_constraints.items()
        if name[0] not in old_tables
    } == {
        **parent_constraints,
        (EVENTS, KEY_FK): (
            'FOREIGN KEY (interview_type_key_old) REFERENCES '
            'interview_types_old(key) ON DELETE RESTRICT'
        ),
    }
    assert {
        (f'{table}_old', name)
        for table, name in first_constraints
        if table in NEW_TABLES
    } == {name for name in down_constraints if name[0] in old_tables}
    down_indexes = _index_defs(migration_db)
    index_tables = _index_tables(migration_db)
    assert {
        name: definition
        for name, definition in down_indexes.items()
        if index_tables[name] not in old_tables
    } == parent_indexes
    assert {
        name
        for name, table in _index_tables(migration_db).items()
        if table in old_tables
    } == {
        name
        for name in first_indexes
        if name not in parent_indexes
        and name not in APPLICATION_INDEXES
        and name != KEY_UNIQUE
    }
    assert _triggers(migration_db) == parent_triggers
    assert _functions(migration_db) == parent_functions
    # The feature rows stay, still without a list row.
    assert _features(migration_db) == first_features
    assert _feature_list_rows(migration_db) == 0

    # -- 3. Upgrade again: the _old objects are re-adopted, equal to step 1.
    _upgrade(migration_db, REVISION)

    assert _version(migration_db) == REVISION
    assert _schema(migration_db) == first_schema
    assert _new_table_rows(migration_db) == first_rows
    assert _events(migration_db) == first_events
    assert _features(migration_db) == first_features
    assert not any(
        table.endswith('_old') and table.removesuffix('_old') in NEW_TABLES
        for table in _tables(migration_db)
    )


def test_a_second_round_trip_keeps_the_rows(migration_db: str) -> None:
    """Rollback and roll-forward twice: no row is reset or duplicated."""
    _upgraded(migration_db)
    _fill_new_tables(migration_db)
    first_schema = _schema(migration_db)
    first_rows = _new_table_rows(migration_db)
    first_events = _events(migration_db)

    for _ in range(2):
        _downgrade(migration_db, PARENT_REVISION)
        _upgrade(migration_db, REVISION)

    assert _schema(migration_db) == first_schema
    assert _new_table_rows(migration_db) == first_rows
    assert _events(migration_db) == first_events


# --------------------------------------------------------------------------
# R-025: the seeds
# --------------------------------------------------------------------------


def test_the_seeds_hold_todays_types_names_and_stages(
    migration_db: str,
) -> None:
    _upgraded(migration_db)

    stage_types = _query(
        migration_db,
        'SELECT id, key, name_en, name_pt_br, is_system, sort_order, '
        'archived_at FROM report_stage_types ORDER BY sort_order',
    )
    assert [
        (r['key'], r['name_en'], r['name_pt_br'], r['is_system'])
        for r in stage_types
    ] == [seed[:4] for seed in STAGE_TYPE_SEEDS]
    # Other is the system row and the last one.
    assert stage_types[-1]['key'] == 'other'
    assert [r['key'] for r in stage_types if r['is_system']] == ['other']
    assert {r['archived_at'] for r in stage_types} == {None}
    assert len({r['sort_order'] for r in stage_types}) == len(stage_types)

    topics = _query(
        migration_db,
        'SELECT s.key, t.label_en, t.label_pt_br FROM report_stage_topics t '
        'JOIN report_stage_types s ON s.id = t.report_stage_type_id '
        'ORDER BY s.sort_order, t.sort_order',
    )
    by_stage: dict[str, list[tuple[str, str]]] = {}
    for row in topics:
        by_stage.setdefault(row['key'], []).append((
            row['label_en'],
            row['label_pt_br'],
        ))
    assert by_stage == {seed[0]: seed[4] for seed in STAGE_TYPE_SEEDS}

    interview_types = _query(
        migration_db,
        'SELECT i.key, i.name_en, i.name_pt_br, i.is_system, '
        'i.archived_at, s.key AS stage FROM interview_types i '
        'JOIN report_stage_types s ON s.id = i.report_stage_type_id '
        'ORDER BY i.sort_order',
    )
    assert [
        (
            r['key'],
            r['name_en'],
            r['name_pt_br'],
            r['is_system'],
            r['stage'],
        )
        for r in interview_types
    ] == INTERVIEW_TYPE_SEEDS
    # The declaration order of the enum the image in production uses.
    assert [r['key'] for r in interview_types] == [
        t.value for t in InterviewType
    ]
    assert {r['archived_at'] for r in interview_types} == {None}


# --------------------------------------------------------------------------
# The transitional sync trigger: both images write
# --------------------------------------------------------------------------


def test_an_old_shape_insert_and_update_fill_the_key(migration_db: str) -> None:
    _upgraded(migration_db)

    _apply(
        migration_db,
        [
            (
                _PARENT_INSERT_EVENT,
                _interview(NEW_EVENT_ID, 'cultural', application_id=APP_B),
            )
        ],
    )
    assert _event(migration_db, NEW_EVENT_ID)[KEY] == 'cultural'

    # The legacy type changes: the key follows.
    _apply(
        migration_db,
        [
            (
                'UPDATE timeline_events SET interview_type = '
                "'take_home'::interview_type WHERE id = :id",
                {'id': NEW_EVENT_ID},
            )
        ],
    )
    row = _event(migration_db, NEW_EVENT_ID)
    assert (row['interview_type'], row[KEY]) == ('take_home', 'take_home')

    # The interview becomes a denial: no legacy type, no key.
    _apply(
        migration_db,
        [
            (
                'UPDATE timeline_events SET '
                "event_type = 'denied'::event_type, interview_type = NULL, "
                "denied_reason = 'unknown'::denied_reason WHERE id = :id",
                {'id': NEW_EVENT_ID},
            )
        ],
    )
    row = _event(migration_db, NEW_EVENT_ID)
    assert (row['interview_type'], row[KEY]) == (None, None)

    # An update that leaves the type alone leaves the key alone.
    before = _event(migration_db, INTERVIEW_IDS['final'])
    _apply(
        migration_db,
        [
            (
                "UPDATE timeline_events SET observation = 'Invented' "
                'WHERE id = :id',
                {'id': INTERVIEW_IDS['final']},
            )
        ],
    )
    after = _event(migration_db, INTERVIEW_IDS['final'])
    assert (after['interview_type'], after[KEY]) == ('final', 'final')
    assert {k: v for k, v in after.items() if k != 'observation'} == {
        k: v for k, v in before.items() if k != 'observation'
    }


async def _orm_write(url: str) -> None:
    """Release B writes through ``TimelineEventModel``, which maps the key
    and knows nothing of the legacy column: the trigger fills it."""
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        maker = async_sessionmaker(bind=engine, expire_on_commit=False)
        async with maker() as session:
            event = TimelineEventModel(
                id=NEW_EVENT_ID,
                application_id=APP_B,
                user_id=USER_A,
                event_type=EventType.INTERVIEW,
                interview_type=InterviewType.HIRING_MANAGER.value,
                event_date=date(2026, 11, 21),
            )
            session.add(event)
            await session.commit()
            event.interview_type = InterviewType.INITIAL_SCREENING.value
            await session.commit()
    finally:
        await engine.dispose()


def test_the_release_b_orm_model_writes_the_key_and_the_legacy_follows(
    migration_db: str,
) -> None:
    _upgraded(migration_db)

    _run(_orm_write(migration_db))

    row = _event(migration_db, NEW_EVENT_ID)
    assert (row['interview_type'], row[KEY]) == (
        'initial_screening',
        'initial_screening',
    )
    assert row[OCCURRED] is None


def test_a_key_only_insert_fills_the_legacy_column(migration_db: str) -> None:
    """Release B writes the key: one of the seven is copied, a key an admin
    created reads ``unknown`` in the legacy column."""
    _upgraded(migration_db)
    _add_case_study(migration_db)

    _apply(
        migration_db,
        [
            (_KEY_INSERT_EVENT, _key_event(NEW_EVENT_ID, 'case_study')),
            (
                _KEY_INSERT_EVENT,
                _key_event(NEW_EVENT_ID + 1, 'technical', occurred=False),
            ),
        ],
    )

    case_study = _event(migration_db, NEW_EVENT_ID)
    assert (case_study[KEY], case_study['interview_type']) == (
        'case_study',
        'unknown',
    )
    technical = _event(migration_db, NEW_EVENT_ID + 1)
    assert (technical[KEY], technical['interview_type']) == (
        'technical',
        'technical',
    )
    assert technical[OCCURRED] is False

    # The key changes: the legacy column follows, unknown outside the seven.
    _apply(
        migration_db,
        [
            (
                "UPDATE timeline_events SET interview_type_key = 'final' "
                'WHERE id = :id',
                {'id': NEW_EVENT_ID},
            ),
            (
                'UPDATE timeline_events SET '
                "interview_type_key = 'case_study' WHERE id = :id",
                {'id': NEW_EVENT_ID + 1},
            ),
        ],
    )
    assert _event(migration_db, NEW_EVENT_ID)['interview_type'] == 'final'
    assert _event(migration_db, NEW_EVENT_ID + 1)['interview_type'] == (
        'unknown'
    )


def _set_types(
    url: str, event_id: int, assignments: str
) -> tuple[str | None, str | None]:
    """Update one event; return its (key, legacy type) afterwards."""
    _apply(
        url,
        [
            (
                f'UPDATE timeline_events SET {assignments} WHERE id = :id',
                {'id': event_id},
            )
        ],
    )
    row = _event(url, event_id)
    return row[KEY], row['interview_type']


def test_both_columns_written_at_once_the_key_wins(migration_db: str) -> None:
    _upgraded(migration_db)

    _apply(
        migration_db,
        [
            (
                _BOTH_INSERT_EVENT,
                _both_event(NEW_EVENT_ID, 'technical', 'cultural'),
            )
        ],
    )
    row = _event(migration_db, NEW_EVENT_ID)
    assert (row[KEY], row['interview_type']) == ('cultural', 'cultural')

    # An update that sets both to different values: the key wins again.
    assert _set_types(
        migration_db,
        NEW_EVENT_ID,
        "interview_type = 'final'::interview_type, "
        "interview_type_key = 'hiring_manager'",
    ) == ('hiring_manager', 'hiring_manager')
    # The legacy column alone: the key follows.
    assert _set_types(
        migration_db,
        NEW_EVENT_ID,
        "interview_type = 'technical'::interview_type",
    ) == ('technical', 'technical')
    # The key alone: the legacy column follows.
    assert _set_types(
        migration_db, NEW_EVENT_ID, "interview_type_key = 'take_home'"
    ) == ('take_home', 'take_home')


def test_an_unknown_key_is_refused(migration_db: str) -> None:
    _upgraded(migration_db)

    error = _refused(
        migration_db, _KEY_INSERT_EVENT, _key_event(NEW_EVENT_ID, 'nope')
    )

    assert KEY_FK in error


def test_the_key_check_refuses_on_its_own(migration_db: str) -> None:
    """An interview needs a key, an offer or a denial takes none."""
    _upgraded(migration_db)
    before = _events(migration_db)

    # The trigger on: a key-only interview without a key is refused;
    # Postgres names whichever of the two CHECKs it tries first.
    error = _refused(
        migration_db, _KEY_INSERT_EVENT, _key_event(NEW_EVENT_ID, None)
    )
    assert f'"{LEGACY_CHECK}"' in error or f'"{KEY_CHECK}"' in error

    # The trigger off and the legacy column right: only the key CHECK is
    # broken, and it refuses.
    interview = _refused(
        migration_db,
        _BOTH_INSERT_EVENT,
        _both_event(NEW_EVENT_ID, 'technical', None),
        DISABLE_SYNC,
    )
    offer = _refused(
        migration_db,
        _BOTH_INSERT_EVENT,
        _both_event(
            NEW_EVENT_ID,
            None,
            'technical',
            'offer',
            salary_amount=Decimal('5000.00'),
            salary_currency='USD',
            salary_period='MONTHLY',
        ),
        DISABLE_SYNC,
    )
    for refused in (interview, offer):
        assert f'"{KEY_CHECK}"' in refused

    assert _events(migration_db) == before


def _sync_trigger_state(url: str) -> str:
    """``O``: fires on origin and local sessions; ``D``: disabled."""
    return _query(
        url,
        'SELECT tgenabled::text AS state FROM pg_trigger '
        f"WHERE tgname = :name AND tgrelid = '{EVENTS}'::regclass",
        {'name': SYNC_TRIGGER},
    )[0]['state']


def test_a_second_initial_screening_is_refused_by_both_indexes(
    migration_db: str,
) -> None:
    """APP_A holds an initial screening since the parent."""
    _upgraded(migration_db)
    before = _events(migration_db)

    # Through either column, with the trigger on.
    old_shape = _refused(
        migration_db,
        _PARENT_INSERT_EVENT,
        _interview(NEW_EVENT_ID, 'initial_screening'),
    )
    key_only = _refused(
        migration_db,
        _KEY_INSERT_EVENT,
        _key_event(NEW_EVENT_ID, 'initial_screening', application_id=APP_A),
    )
    for error in (old_shape, key_only):
        assert f'"{LEGACY_UNIQUE}"' in error or f'"{KEY_UNIQUE}"' in error

    # Each index on its own, the trigger off so the two columns disagree.
    legacy_error = _refused(
        migration_db,
        _BOTH_INSERT_EVENT,
        _both_event(
            NEW_EVENT_ID, 'initial_screening', 'technical', application_id=APP_A
        ),
        DISABLE_SYNC,
    )
    assert f'"{LEGACY_UNIQUE}"' in legacy_error
    key_error = _refused(
        migration_db,
        _BOTH_INSERT_EVENT,
        _both_event(
            NEW_EVENT_ID, 'technical', 'initial_screening', application_id=APP_A
        ),
        DISABLE_SYNC,
    )
    assert f'"{KEY_UNIQUE}"' in key_error

    # The refused transactions took the DISABLE with them.
    assert _events(migration_db) == before
    assert _sync_trigger_state(migration_db) == 'O'
    # Another application takes its own initial screening, synced.
    _apply(
        migration_db,
        [(_KEY_INSERT_EVENT, _key_event(NEW_EVENT_ID, 'initial_screening'))],
    )
    assert _event(migration_db, NEW_EVENT_ID)['interview_type'] == (
        'initial_screening'
    )


# --------------------------------------------------------------------------
# The previous image after a downgrade, and the re-upgrade
# --------------------------------------------------------------------------


def test_the_previous_image_writes_after_the_downgrade_and_the_re_upgrade_refills_the_key(  # noqa: E501
    migration_db: str,
) -> None:
    _upgraded(migration_db)
    _add_case_study(migration_db)
    _apply(
        migration_db,
        [(_KEY_INSERT_EVENT, _key_event(NEW_EVENT_ID, 'case_study'))],
    )
    _downgrade(migration_db, PARENT_REVISION)

    # The parent's image: a new interview, an edited type, an interview
    # turned into an offer. No CHECK or trigger on the key is left.
    _apply(
        migration_db,
        [
            (
                _PARENT_INSERT_EVENT,
                _interview(NEW_EVENT_ID + 1, 'final', application_id=APP_B),
            ),
            (
                'UPDATE timeline_events SET interview_type = '
                "'cultural'::interview_type WHERE id = :id",
                {'id': INTERVIEW_IDS['technical']},
            ),
            (
                'UPDATE timeline_events SET '
                "event_type = 'offer'::event_type, interview_type = NULL, "
                "salary_amount = 1, salary_currency = 'USD'::currency, "
                "salary_period = 'MONTHLY'::salaryperiod WHERE id = :id",
                {'id': INTERVIEW_IDS['take_home']},
            ),
        ],
    )
    down = _events(migration_db)
    assert down[NEW_EVENT_ID + 1][f'{KEY}_old'] is None
    assert down[INTERVIEW_IDS['technical']][f'{KEY}_old'] == 'technical'
    assert down[INTERVIEW_IDS['take_home']][f'{KEY}_old'] == 'take_home'

    _upgrade(migration_db, REVISION)

    events = _events(migration_db)
    assert events[NEW_EVENT_ID + 1][KEY] == 'final'
    assert events[INTERVIEW_IDS['technical']][KEY] == 'cultural'
    assert events[INTERVIEW_IDS['take_home']][KEY] is None
    # A key that still stands for its row's legacy type is kept.
    assert events[NEW_EVENT_ID][KEY] == 'case_study'
    assert events[NEW_EVENT_ID]['interview_type'] == 'unknown'
    for row in events.values():
        if row['interview_type'] is not None and row[KEY] != 'case_study':
            assert row[KEY] == row['interview_type']


def _delete_take_home(url: str, *, stage_type: bool) -> None:
    """What an admin does in release B: the take-home interview type goes
    once its only event is gone and, when asked, the take-home stage type
    with its topics."""
    statements: list[tuple[str, dict[str, Any]]] = [
        (
            'DELETE FROM timeline_events WHERE id = :id',
            {'id': INTERVIEW_IDS['take_home']},
        ),
        ("DELETE FROM interview_types WHERE key = 'take_home'", {}),
    ]
    if stage_type:
        statements += [
            (
                'DELETE FROM report_stage_topics WHERE report_stage_type_id '
                '= (SELECT id FROM report_stage_types '
                "WHERE key = 'take_home')",
                {},
            ),
            ("DELETE FROM report_stage_types WHERE key = 'take_home'", {}),
        ]
    _apply(url, statements)


def _keys(url: str, table: str) -> list[str]:
    return [
        row['key']
        for row in _query(url, f'SELECT key FROM {table} ORDER BY sort_order')
    ]


def test_a_re_upgrade_keeps_the_seed_rows_an_admin_deleted_or_edited(
    migration_db: str,
) -> None:
    """Rollback and roll-forward: no seed row comes back, none is reset."""
    _upgraded(migration_db)
    _delete_take_home(migration_db, stage_type=True)
    _apply(
        migration_db,
        [
            (
                "UPDATE report_stage_types SET name_en = 'Tech round' "
                "WHERE key = 'technical'",
                {},
            ),
            (
                "UPDATE interview_types SET name_en = 'Culture fit' "
                "WHERE key = 'cultural'",
                {},
            ),
        ],
    )
    kept = _new_table_rows(migration_db)
    assert len(kept['report_stage_topics']) == sum(
        len(seed[4]) for seed in STAGE_TYPE_SEEDS if seed[0] != 'take_home'
    )

    _downgrade(migration_db, PARENT_REVISION)
    _upgrade(migration_db, REVISION)

    assert _new_table_rows(migration_db) == kept
    assert 'take_home' not in _keys(migration_db, 'interview_types')
    assert 'take_home' not in _keys(migration_db, 'report_stage_types')


@pytest.mark.parametrize(
    ('stage_type_deleted', 'prefilled'),
    [(False, 'take_home'), (True, 'other')],
    ids=['stage-type-kept', 'stage-type-deleted'],
)
def test_a_deleted_interview_type_the_previous_image_writes_comes_back_archived(  # noqa: E501
    migration_db: str, stage_type_deleted: bool, prefilled: str
) -> None:
    """The previous image offers every legacy type. An event it writes with
    one an admin had deleted needs that key on the re-upgrade, so that type
    alone comes back: archived, last, with its seeded names."""
    _upgraded(migration_db)
    _delete_take_home(migration_db, stage_type=stage_type_deleted)
    interview_types = _rows(migration_db, 'interview_types')
    stage_types = _rows(migration_db, 'report_stage_types')
    _downgrade(migration_db, PARENT_REVISION)
    _apply(
        migration_db,
        [
            (
                _PARENT_INSERT_EVENT,
                _interview(NEW_EVENT_ID, 'take_home', application_id=APP_B),
            )
        ],
    )

    _upgrade(migration_db, REVISION)

    event = _event(migration_db, NEW_EVENT_ID)
    assert (event[KEY], event['interview_type']) == ('take_home', 'take_home')
    restored = _query(
        migration_db,
        'SELECT i.name_en, i.name_pt_br, i.is_system, i.archived_at, '
        'i.sort_order, s.key AS stage FROM interview_types i '
        'JOIN report_stage_types s ON s.id = i.report_stage_type_id '
        "WHERE i.key = 'take_home'",
    )
    assert len(restored) == 1
    row = restored[0]
    assert (
        row['name_en'],
        row['name_pt_br'],
        row['is_system'],
        row['stage'],
    ) == ('Take-home', 'Desafio para casa', False, prefilled)
    assert row['archived_at'] is not None
    assert row['sort_order'] > max(r['sort_order'] for r in interview_types)
    # Nothing else came back or changed.
    assert [
        r
        for r in _rows(migration_db, 'interview_types')
        if r['key'] != 'take_home'
    ] == interview_types
    assert _rows(migration_db, 'report_stage_types') == stage_types


# --------------------------------------------------------------------------
# The CHECKs and keys of the new tables
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    'override',
    [
        {},
        {
            'skipped': True,
            'stage': None,
            'difficulty': None,
            'notes': None,
        },
        {
            'kind': 'interview',
            'stage': 'other',
            'stage_name': 'Invented panel',
        },
        {
            'event_id': OFFER_ID,
            'kind': 'offer',
            'stage': None,
            'how': 'platform_message',
            'negotiation': 'didnt_try',
        },
        {
            'event_id': DENIED_ID,
            'kind': 'denied',
            'stage': None,
            'how': 'no_answer',
            'feedback': 'none',
        },
        {
            'event_id': DENIED_ID,
            'kind': 'denied',
            'skipped': True,
            'stage': None,
            'difficulty': None,
            'notes': None,
        },
    ],
    ids=[
        'interview',
        'interview-skipped',
        'interview-other',
        'offer',
        'denied',
        'denied-skipped',
    ],
)
def test_a_valid_report_is_stored(
    migration_db: str, override: dict[str, Any]
) -> None:
    _upgraded(migration_db)

    _apply(migration_db, [(_INSERT_REPORT, _report(**override))])

    assert [row['id'] for row in _rows(migration_db, 'stage_reports')] == [
        REPORT_ID
    ]


@pytest.mark.parametrize(
    ('override', 'constraint'),
    [
        ({'kind': 'note'}, 'ck_stage_reports_kind'),
        ({'difficulty': None}, 'ck_stage_reports_content'),
        ({'notes': None}, 'ck_stage_reports_content'),
        ({'skipped': True}, 'ck_stage_reports_content'),
        ({'difficulty': 6}, 'ck_stage_reports_difficulty'),
        ({'difficulty': 0}, 'ck_stage_reports_difficulty'),
        ({'stage': None}, 'ck_stage_reports_interview'),
        ({'how': 'email'}, 'ck_stage_reports_interview'),
        (
            {'kind': 'offer', 'stage': None, 'how': 'email'},
            'ck_stage_reports_offer',
        ),
        (
            {
                'kind': 'offer',
                'how': 'email',
                'negotiation': 'yes',
            },
            'ck_stage_reports_offer',
        ),
        (
            {
                'kind': 'offer',
                'stage': None,
                'how': 'no_answer',
                'negotiation': 'yes',
            },
            'ck_stage_reports_offer',
        ),
        (
            {
                'kind': 'denied',
                'stage': None,
                'how': 'meeting',
                'feedback': 'none',
            },
            'ck_stage_reports_denied',
        ),
        (
            {
                'kind': 'denied',
                'stage': None,
                'how': 'email',
                'feedback': 'none',
                'negotiation': 'no',
            },
            'ck_stage_reports_denied',
        ),
        (
            {'kind': 'denied', 'stage': None, 'how': 'email'},
            'ck_stage_reports_denied',
        ),
        ({'public_id': 'x' * 23}, 'value too long'),
    ],
    ids=[
        'unknown-kind',
        'answered-without-difficulty',
        'answered-without-notes',
        'skipped-with-content',
        'difficulty-above-5',
        'difficulty-below-1',
        'interview-without-stage',
        'interview-with-how',
        'offer-without-negotiation',
        'offer-with-stage',
        'offer-with-a-denied-how',
        'denied-with-an-offer-how',
        'denied-with-negotiation',
        'denied-without-feedback',
        'public-id-too-long',
    ],
)
def test_a_bad_report_is_refused(
    migration_db: str, override: dict[str, Any], constraint: str
) -> None:
    _upgraded(migration_db)

    if constraint == 'value too long':
        with pytest.raises(DBAPIError, match=constraint):
            _apply(migration_db, [(_INSERT_REPORT, _report(**override))])
    else:
        error = _refused(migration_db, _INSERT_REPORT, _report(**override))
        assert constraint in error
    assert _rows(migration_db, 'stage_reports') == []


def test_one_report_per_event_and_unique_public_ids(migration_db: str) -> None:
    _upgraded(migration_db)
    _apply(migration_db, [(_INSERT_REPORT, _report())])

    same_event = _refused(
        migration_db,
        _INSERT_REPORT,
        _report(id=REPORT_ID + 1, public_id='invented-public-id-002'),
    )
    same_public_id = _refused(
        migration_db,
        _INSERT_REPORT,
        _report(id=REPORT_ID + 1, event_id=INTERVIEW_IDS['final']),
    )

    assert 'uq_stage_reports_timeline_event_id' in same_event
    assert 'uq_stage_reports_public_id' in same_public_id


def test_flags_one_per_user_with_a_known_reason_and_a_paired_resolution(
    migration_db: str,
) -> None:
    _upgraded(migration_db)
    _fill_new_tables(migration_db)
    insert = (
        'INSERT INTO stage_report_flags '
        '(id, created_at, stage_report_id, user_id, reason, resolved_at, '
        'resolution) '
        'VALUES (:id, :now, :report_id, :user_id, :reason, :resolved_at, '
        ':resolution)'
    )
    flag = {
        'id': FLAG_ID + 1,
        'now': CREATED,
        'report_id': REPORT_ID,
        'user_id': USER_A,
        'reason': 'abusive',
        'resolved_at': None,
        'resolution': None,
    }

    repeat = _refused(migration_db, insert, {**flag, 'user_id': USER_B})
    reason = _refused(migration_db, insert, {**flag, 'reason': 'spam'})
    unpaired = _refused(migration_db, insert, {**flag, 'resolution': 'remove'})
    unresolved = _refused(
        migration_db,
        insert,
        {**flag, 'resolved_at': UPDATED, 'resolution': None},
    )
    _apply(
        migration_db,
        [(insert, {**flag, 'resolved_at': UPDATED, 'resolution': 'restore'})],
    )

    assert 'uq_stage_report_flags_report_user' in repeat
    assert 'ck_stage_report_flags_reason' in reason
    assert 'ck_stage_report_flags_resolution' in unpaired
    assert 'ck_stage_report_flags_resolution' in unresolved
    assert len(_rows(migration_db, 'stage_report_flags')) == 2
    assert _index_defs(migration_db)['ix_stage_report_flags_open'] == (
        'CREATE INDEX ix_stage_report_flags_open ON public.stage_report_flags '
        'USING btree (stage_report_id) WHERE (resolved_at IS NULL)'
    )


def test_deleting_an_application_or_a_user_takes_their_reports(
    migration_db: str,
) -> None:
    """Tenancy: reports follow their event and their author; a flagger's
    deletion takes only their flag."""
    _upgraded(migration_db)
    _fill_new_tables(migration_db)

    _apply(
        migration_db,
        [('DELETE FROM users WHERE id = :id', {'id': USER_B})],
    )
    assert _rows(migration_db, 'stage_report_flags') == []
    assert len(_rows(migration_db, 'stage_reports')) == 1

    _apply(
        migration_db,
        [('DELETE FROM applications WHERE id = :id', {'id': APP_A})],
    )
    assert _rows(migration_db, 'stage_reports') == []
    assert _rows(migration_db, 'stage_report_topics') == []
    # The catalog stays.
    assert len(_rows(migration_db, 'report_stage_topics')) == sum(
        len(seed[4]) for seed in STAGE_TYPE_SEEDS
    )


def test_a_used_interview_type_or_stage_type_cannot_be_deleted(
    migration_db: str,
) -> None:
    _upgraded(migration_db)
    _fill_new_tables(migration_db)

    used_type = _refused(
        migration_db,
        "DELETE FROM interview_types WHERE key = 'technical'",
        {},
    )
    prefilled_stage = _refused(
        migration_db,
        "DELETE FROM report_stage_types WHERE key = 'screening'",
        {},
    )

    assert KEY_FK in used_type
    assert 'fk_interview_types_report_stage_type_id' in prefilled_stage
