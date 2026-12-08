"""The managed lists as revision ``8064c71d218a`` seeds them (ADR-0029).

``create_all`` builds ``interview_types`` and ``report_stage_types`` empty,
and ``timeline_events.interview_type_key`` is a FK to
``interview_types.key``: without these rows no interview event can be
written. :func:`seed_interview_types` inserts the revision's own seeds (read
from the revision file, so the two never drift): the seven report stage
types with their topics, ``other`` system and last, then the seven
interview types in ``InterviewType`` order, ``unknown`` system.
``tests/conftest.py``'s ``async_engine`` runs it for every test.
"""

import importlib.util
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection

from app.domain.models import (
    Base,
    InterviewTypeModel,
    ReportStageTopicModel,
    ReportStageTypeModel,
)

_REVISION = (
    Path(__file__).resolve().parents[1]
    / 'migrations'
    / 'versions'
    / '8064c71d218a_interview_reports_expand.py'
)

# Fixed ids: stage types 9100..., their topics 9200..., interview types
# 9300... (far from every other seed).
STAGE_TYPE_ID_BASE = 9_100_000_000_000_000
TOPIC_ID_BASE = 9_200_000_000_000_000
INTERVIEW_TYPE_ID_BASE = 9_300_000_000_000_000


def _revision() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        'interview_types_seed_revision', _REVISION
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_SEEDS = _revision()
SEED_STAGE_TYPES = _SEEDS.SEED_STAGE_TYPES
SEED_INTERVIEW_TYPES = _SEEDS.SEED_INTERVIEW_TYPES
SEED_INTERVIEW_TYPE_KEYS = tuple(row[0] for row in SEED_INTERVIEW_TYPES)
SEED_STAGE_TYPE_KEYS = tuple(row[0] for row in SEED_STAGE_TYPES)
# The transitional sync trigger, as the revision installs it.
SYNC_FUNCTION = _SEEDS.SYNC_FUNCTION
SYNC_TRIGGER = _SEEDS.SYNC_TRIGGER
SYNC_FUNCTION_SQL = _SEEDS.SYNC_FUNCTION_SQL
SYNC_TRIGGER_SQL = _SEEDS.SYNC_TRIGGER_SQL


async def seed_interview_types(conn: AsyncConnection) -> None:
    now = datetime.now(UTC)
    stage_ids: dict[str, int] = {}
    topic_id = TOPIC_ID_BASE
    for order, (key, name_en, name_pt_br, is_system, topics) in enumerate(
        SEED_STAGE_TYPES, start=1
    ):
        stage_id = STAGE_TYPE_ID_BASE + order
        stage_ids[key] = stage_id
        await conn.execute(
            sa.insert(ReportStageTypeModel).values(
                id=stage_id,
                created_at=now,
                key=key,
                name_en=name_en,
                name_pt_br=name_pt_br,
                sort_order=order,
                is_system=is_system,
            )
        )
        for position, (label_en, label_pt_br) in enumerate(topics, start=1):
            topic_id += 1
            await conn.execute(
                sa.insert(ReportStageTopicModel).values(
                    id=topic_id,
                    created_at=now,
                    report_stage_type_id=stage_id,
                    label_en=label_en,
                    label_pt_br=label_pt_br,
                    sort_order=position,
                )
            )
    for order, (key, name_en, name_pt_br, is_system, stage) in enumerate(
        SEED_INTERVIEW_TYPES, start=1
    ):
        await conn.execute(
            sa.insert(InterviewTypeModel).values(
                id=INTERVIEW_TYPE_ID_BASE + order,
                created_at=now,
                key=key,
                name_en=name_en,
                name_pt_br=name_pt_br,
                sort_order=order,
                is_system=is_system,
                report_stage_type_id=stage_ids[stage],
            )
        )


async def add_release_a_interview_types(conn: AsyncConnection) -> None:
    """For a migration test that runs today's code on a schema older than
    revision ``8064c71d218a``: what the code needs of that revision, as it
    builds it. The three managed tables with their seeds;
    ``timeline_events.interview_type_key`` backfilled from the legacy
    column, with the revision's own FK (``ON DELETE RESTRICT``), CHECK and
    one-initial-screening unique index; and the sync trigger that keeps the
    legacy column filled from the key. Undo the trigger with
    :data:`DROP_SYNC` before an older revision's ``downgrade()``, as the
    revision's own downgrade does."""
    await conn.run_sync(
        Base.metadata.create_all,
        tables=[
            ReportStageTypeModel.__table__,
            ReportStageTopicModel.__table__,
            InterviewTypeModel.__table__,
        ],
    )
    await seed_interview_types(conn)
    events, key = _SEEDS.EVENTS, _SEEDS.KEY
    for statement in (
        f'ALTER TABLE {events} ADD COLUMN {key} VARCHAR(40)',
        f'UPDATE {events} SET {key} = interview_type::text '
        'WHERE interview_type IS NOT NULL',
        f'ALTER TABLE {events} ADD CONSTRAINT {_SEEDS.KEY_FK} '
        f'FOREIGN KEY ({key}) REFERENCES interview_types (key) '
        'ON DELETE RESTRICT',
        f'ALTER TABLE {events} ADD CONSTRAINT {_SEEDS.KEY_CHECK} '
        f'CHECK ({_SEEDS.KEY_CHECK_SQL})',
        f'CREATE UNIQUE INDEX {_SEEDS.KEY_UNIQUE} ON {events} '
        f"(application_id) WHERE {key} = 'initial_screening'",
        SYNC_FUNCTION_SQL,
        SYNC_TRIGGER_SQL,
    ):
        await conn.execute(sa.text(statement))


DROP_SYNC = (
    f'DROP TRIGGER IF EXISTS {SYNC_TRIGGER} ON timeline_events',
    f'DROP FUNCTION IF EXISTS {SYNC_FUNCTION}()',
)
