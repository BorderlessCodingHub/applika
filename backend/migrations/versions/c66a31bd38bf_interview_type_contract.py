"""the legacy timeline_events.interview_type retired to _old, its sync trigger, CHECK and index dropped (Release C)

Revision ID: c66a31bd38bf
Revises: 8064c71d218a
Create Date: 2026-12-09 10:00:00.000000

Plan ``docs/plan/0024-interview-reports-platform-insights.md`` ``## Data``
(release C), ADR-0029 (managed interview types; switch-over A/B/C), ADR-0012
Delta 1 as ADR-0029 amends it, ADR-0005 (non-destructive migrations).

Since release B no code reads or writes the legacy enum column
``timeline_events.interview_type``: ``TimelineEventModel.interview_type``
maps ``interview_type_key``. Release A's transitional trigger kept the
legacy column in step with every write; this revision retires it.

## What upgrade() does

In this order, in one transaction:

1. Refuses, before it changes anything, when a row's legacy value is not
   the one its key stands for (the expression the downgrade's refill
   uses). Release A's trigger never writes such a row, with either image;
   one written while the trigger was off (``session_replication_role =
   replica`` during a restore, ``ALTER TABLE ... DISABLE TRIGGER``) would
   lose its legacy value to a later rollback's refill. The error names the
   count and the query that lists them; once each row's two columns agree,
   the upgrade runs again.
2. Drops the trigger ``trg_timeline_events_interview_type_sync`` and its
   function ``timeline_events_interview_type_sync()`` (``IF EXISTS``).
   Until this statement every write kept the legacy column and the key in
   step, so every row's key stands for its legacy value when the column
   retires: the key holds the data (release A copied it).
3. Drops ``ck_timeline_events_interview_type`` (it would refuse every
   interview the release B image writes from here, the legacy column left
   empty) and the partial unique index
   ``uq_timeline_events_one_initial_screening``. Their twins on the key,
   ``ck_timeline_events_interview_type_key`` and
   ``uq_timeline_events_one_initial_screening_key``, hold the same rules.
4. Renames ``interview_type`` -> ``interview_type_old``, every value kept.

``upgrade()`` drops no column and no table: a trigger, a function, a CHECK
and an index only. The PG type ``interview_type`` stays: the renamed column
and ``steps_definition.interview_type`` use it.

## What downgrade() does

1. Renames ``interview_type_old`` back to ``interview_type``.
2. Refills it from the key on every row where it does not stand for the
   key: the events the release B image wrote or edited after the upgrade.
   One of the seven labels is copied; any other key (an interview type an
   admin created) reads ``unknown``; no key, no value.
3. Recreates ``ck_timeline_events_interview_type`` and
   ``uq_timeline_events_one_initial_screening`` as revision ``afd4074c70c2``
   created them.
4. Recreates the function and the trigger last, so the refill does not fire
   them, from a byte-for-byte copy of release A's ``SYNC_FUNCTION_SQL`` and
   ``SYNC_TRIGGER_SQL`` (a revision never imports another; a test pins the
   copy against ``8064c71d218a``).

The parent's schema comes back object for object, and the legacy column
holds every event's interview type again.

## Release and rollback

Release C, migration only (``prod-release-runbook.md`` rule 4): it ships
after the owner confirms release B runs in production, and the release B
image works before and after it. Rollback: ``alembic downgrade
8064c71d218a`` inside the API container; the release B image keeps
running.

## non-destructive-migrations.md

Rule 1: ``downgrade()`` is real. Rule 2: ``upgrade()`` drops no column and
no table. Rule 3: the retired column keeps its data as
``interview_type_old``. Rule 5: ``downgrade()`` renames it back and refills
it from the key. Rule 7: no ORM model maps ``interview_type_old``, and no
code names it. Rule 8: the PG type ``interview_type`` keeps every label;
no row is deleted. ADR-0005.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c66a31bd38bf'
down_revision: Union[str, Sequence[str], None] = '8064c71d218a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LEGACY = 'interview_type'
LEGACY_OLD = 'interview_type_old'

# --- copy of afd4074c70c2 (pinned by a test) ------------------------------

LEGACY_CHECK = 'ck_timeline_events_interview_type'
LEGACY_CHECK_SQL = (
    "(event_type = 'interview' AND interview_type IS NOT NULL) "
    "OR (event_type <> 'interview' AND interview_type IS NULL)"
)
LEGACY_UNIQUE = 'uq_timeline_events_one_initial_screening'
LEGACY_UNIQUE_WHERE = "interview_type = 'initial_screening'"

# --- byte-for-byte copy of 8064c71d218a (pinned by a test) ----------------

EVENTS = 'timeline_events'
KEY = 'interview_type_key'
SYNC_FUNCTION = 'timeline_events_interview_type_sync'
SYNC_TRIGGER = 'trg_timeline_events_interview_type_sync'

# The labels of the PG type ``interview_type`` (``afd4074c70c2``), in
# ``InterviewType`` order. A key outside them reads ``unknown`` in the
# legacy column.
LEGACY_INTERVIEW_TYPES: tuple[str, ...] = (
    'unknown',
    'initial_screening',
    'technical',
    'cultural',
    'hiring_manager',
    'take_home',
    'final',
)
FALLBACK_INTERVIEW_TYPE = 'unknown'


def _in_list(values: Sequence[str]) -> str:
    return ', '.join(f"'{value}'" for value in values)


# The legacy value a key stands for: one of the seven labels, else unknown.
def _legacy_of(key: str) -> str:
    return (
        f'CASE WHEN {key} IS NULL THEN NULL '
        f'WHEN {key} IN ({_in_list(LEGACY_INTERVIEW_TYPES)}) '
        f'THEN {key}::interview_type '
        f"ELSE '{FALLBACK_INTERVIEW_TYPE}'::interview_type END"
    )


SYNC_FUNCTION_SQL = f"""
CREATE OR REPLACE FUNCTION {SYNC_FUNCTION}() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.{KEY} IS NOT NULL THEN
            NEW.interview_type := {_legacy_of(f'NEW.{KEY}')};
        ELSIF NEW.interview_type IS NOT NULL THEN
            NEW.{KEY} := NEW.interview_type::text;
        END IF;
    ELSIF NEW.{KEY} IS DISTINCT FROM OLD.{KEY} THEN
        NEW.interview_type := {_legacy_of(f'NEW.{KEY}')};
    ELSIF NEW.interview_type IS DISTINCT FROM OLD.interview_type THEN
        NEW.{KEY} := NEW.interview_type::text;
    END IF;
    RETURN NEW;
END;
$fn$
"""

SYNC_TRIGGER_SQL = (
    f'CREATE OR REPLACE TRIGGER {SYNC_TRIGGER} '
    f'BEFORE INSERT OR UPDATE ON {EVENTS} '
    f'FOR EACH ROW EXECUTE FUNCTION {SYNC_FUNCTION}()'
)

# --- end of the copies -----------------------------------------------------

DROP_SYNC_TRIGGER_SQL = f'DROP TRIGGER IF EXISTS {SYNC_TRIGGER} ON {EVENTS}'
DROP_SYNC_FUNCTION_SQL = f'DROP FUNCTION IF EXISTS {SYNC_FUNCTION}()'
DROP_LEGACY_CHECK_SQL = (
    f'ALTER TABLE {EVENTS} DROP CONSTRAINT IF EXISTS {LEGACY_CHECK}'
)
DROP_LEGACY_UNIQUE_SQL = f'DROP INDEX IF EXISTS {LEGACY_UNIQUE}'

# A row whose legacy value does not stand for its key.
LEGACY_DISAGREES = f'{LEGACY} IS DISTINCT FROM ({_legacy_of(KEY)})'

# Every row whose legacy value does not stand for its key takes the one it
# does: the events release B wrote or edited after the upgrade.
REFILL_LEGACY_SQL = (
    f'UPDATE {EVENTS} SET {LEGACY} = {_legacy_of(KEY)} WHERE {LEGACY_DISAGREES}'
)

DISAGREEING_ROWS_SQL = (
    f'SELECT id, {LEGACY}, {KEY} FROM {EVENTS} WHERE {LEGACY_DISAGREES}'
)


def _guard_legacy_agrees(bind: sa.engine.Connection) -> None:
    """Refuse a row whose legacy value is not the one its key stands for:
    the trigger never writes it, and a rollback's refill would overwrite
    the legacy value kept in ``interview_type_old``."""
    disagreeing = bind.execute(
        sa.text(f'SELECT count(*) FROM {EVENTS} WHERE {LEGACY_DISAGREES}')
    ).scalar_one()
    if disagreeing > 0:
        raise RuntimeError(
            f'{disagreeing} {EVENTS} row(s) hold an {LEGACY} that is not the '
            f'one their {KEY} stands for ({SYNC_TRIGGER} never writes that: '
            'they were written while it was off). List them with: '
            f'{DISAGREEING_ROWS_SQL}; make the two columns of each row '
            'agree, then upgrade again'
        )


def upgrade() -> None:
    _guard_legacy_agrees(op.get_bind())

    # The trigger first: from here nothing writes the legacy column.
    op.execute(DROP_SYNC_TRIGGER_SQL)
    op.execute(DROP_SYNC_FUNCTION_SQL)
    # Constraint and index only: release B leaves the legacy column empty,
    # and the key's own CHECK and unique index hold the rules.
    op.execute(DROP_LEGACY_CHECK_SQL)
    op.execute(DROP_LEGACY_UNIQUE_SQL)

    # Rename, never drop: every value stays for the downgrade.
    op.alter_column(EVENTS, LEGACY, new_column_name=LEGACY_OLD)


def downgrade() -> None:
    op.alter_column(EVENTS, LEGACY_OLD, new_column_name=LEGACY)
    op.execute(REFILL_LEGACY_SQL)

    op.create_check_constraint(LEGACY_CHECK, EVENTS, LEGACY_CHECK_SQL)
    op.create_index(
        LEGACY_UNIQUE,
        EVENTS,
        ['application_id'],
        unique=True,
        postgresql_where=sa.text(LEGACY_UNIQUE_WHERE),
    )

    # Last: the refill above must not fire the trigger.
    op.execute(SYNC_FUNCTION_SQL)
    op.execute(SYNC_TRIGGER_SQL)
