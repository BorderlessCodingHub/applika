"""interview types, report stage types, stage reports and flags, two feature rows (Release A)

Revision ID: 8064c71d218a
Revises: 11a92f3a9dc1
Create Date: 2026-12-08 12:00:00.000000

Plan ``docs/plan/0024-interview-reports-platform-insights.md`` ``## Data``
(release A), ADR-0029 (managed interview types, anonymous stage reports,
floored cross-user numbers), ADR-0012 Delta 1 as ADR-0029 amends it,
ADR-0018 (beta features registry).

## What upgrade() does

Six new tables, in dependency order. Each one is renamed back from
``<name>_old`` when this revision's own downgrade left it, rows included;
otherwise it is created. A table that already exists under its own name is
kept as it is.

1. ``report_stage_types``: shared, admin-managed; ``key`` fixed at creation.
   Seeded screening, technical, cultural, manager, take_home, final and the
   system row ``other`` (always last).
2. ``report_stage_topics``: up to 12 suggested topics per stage type (the
   limit is the code's), in English and Portuguese. Seeded from the
   approved board ``AdminStages`` (six per stage, three for ``other``) with
   the stage types.
3. ``interview_types``: the seven ``InterviewType`` values in their
   declaration order (``app/core/enums.py``), with the names the web shows
   today (``timeline.interviewType.*`` in ``en.json`` / ``pt-BR.json``).
   ``unknown`` is the system row. Each one pre-fills a report stage type
   (``report_stage_type_id``, NOT NULL, ``ON DELETE RESTRICT``):
   unknown -> other, initial_screening -> screening, technical -> technical,
   cultural -> cultural, hiring_manager -> manager, take_home -> take_home,
   final -> final.
4. ``stage_reports``: one per timeline event, owned by the event's user.
   ``public_id`` is the opaque id the company page shows (ADR-0029). Kinds,
   delivery channels, feedback and negotiation are ``VARCHAR`` plus CHECK,
   no PG enum (0018 precedent): a skipped report carries no content; an
   answered one carries difficulty 1-5 and notes; an interview report
   carries its stage type and none of the outcome fields; an offer or a
   denial carries its own two fields and no stage.
5. ``stage_report_topics``: the topics a report names, each optionally
   matched to a suggested topic (``ON DELETE SET NULL``).
6. ``stage_report_flags``: one flag per user per report; the partial index
   ``ix_stage_report_flags_open`` serves the open flags.

The stage types with their topics, and the interview types, are seeded only
into a table this run creates. A re-adopted table keeps its rows as the
admins left them: an edited row stays edited, a deleted one stays deleted.
One exception keeps every event's interview type: a seeded interview type
an admin deleted that an event's legacy column names again (the previous
image wrote it after a downgrade) comes back, because the backfill gives
that event its key. It comes back archived (ADR-0029: a used type is
archived, never deleted) and last, pre-filling its stage type, or ``other``
when that one was deleted too.

Then, on existing tables:

* ``timeline_events.interview_type_key`` ``VARCHAR(40) NULL``, FK
  ``fk_timeline_events_interview_type_key`` to ``interview_types.key``
  ``ON DELETE RESTRICT``: renamed back from ``interview_type_key_old`` or
  added. Filled from the legacy enum column ``interview_type`` on every row
  whose key does not already map to it, so a first upgrade backfills every
  interview event, and a re-upgrade keeps a key that still agrees with its
  row (an admin-created key whose row reads ``unknown``) and refills the
  rows the previous image wrote or edited in between.
* ``ck_timeline_events_interview_type_key`` (the shape of
  ``ck_timeline_events_interview_type``) and the partial unique index
  ``uq_timeline_events_one_initial_screening_key``.
* Transitional trigger ``trg_timeline_events_interview_type_sync`` (function
  ``timeline_events_interview_type_sync()``), ``BEFORE INSERT OR UPDATE``:
  the legacy column set or changed with the key untouched gives
  ``key := interview_type::text``; the key set or changed gives
  ``interview_type :=`` the key when it is one of the seven labels, else
  ``unknown``. The image in production writes the legacy column and release
  B writes the key; both CHECKs and both unique indexes hold either way.
  When one statement writes both, the key wins. Release C drops it.
* ``timeline_events.occurred`` ``BOOLEAN NULL`` (NULL: never asked), renamed
  back from ``occurred_old`` or added.
* ``ix_applications_company_id`` and ``ix_applications_platform_id``.
* ``features`` rows ``interview_reports`` and ``platform_insights``, stage
  ``beta``, no beta list row and no opt-out row (ADR-0018).

``upgrade()`` drops nothing.

## What downgrade() does

Drops the trigger and its function first: the previous image writes only
the legacy column, and nothing may sync it into a column the parent does
not know. Then ``ck_timeline_events_interview_type_key`` (it would refuse
every interview event the previous image writes),
``uq_timeline_events_one_initial_screening_key`` and the two
``applications`` indexes, constraints and indexes only. Renames
``interview_type_key`` -> ``interview_type_key_old`` (its FK travels with
it), ``occurred`` -> ``occurred_old`` and the six tables -> ``<name>_old``
with every row, PK, FK, CHECK and index. The legacy column was kept in step
by the trigger, so the parent finds every event's interview type in it.
The two ``features`` rows stay: the previous image types ``features.key`` as
``str`` and shows them harmlessly.

## Release and rollback

Release A, migration only (``prod-release-runbook.md`` rule 4): nothing in
``app/`` maps, reads or writes any object this revision creates, and the
image in production keeps working because the trigger fills the key from
what it writes. Release B ships the code once the owner confirms
``alembic upgrade head`` ran in production. Rollback: ``alembic downgrade
11a92f3a9dc1`` inside the API container, then the previous image.

## non-destructive-migrations.md

Rule 1: ``downgrade()`` is real. Rule 2: ``upgrade()`` drops no column and
no table. Rule 3: every column and table this revision adds is retired on
downgrade with the ``_old`` suffix. Rule 5: a re-upgrade renames them back
with their rows. Rule 6: nothing shrinks. Rule 7: no ORM model maps any of
them yet, and none will map an ``_old`` name. Rule 8: the PG type
``interview_type`` keeps every label; no row is deleted. ADR-0005.
"""

from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.lib.types import generate_snowflake_id

revision: str = '8064c71d218a'
down_revision: Union[str, Sequence[str], None] = '11a92f3a9dc1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Dependency order: each table only references the ones before it.
NEW_TABLES: tuple[str, ...] = (
    'report_stage_types',
    'report_stage_topics',
    'interview_types',
    'stage_reports',
    'stage_report_topics',
    'stage_report_flags',
)

EVENTS = 'timeline_events'
KEY = 'interview_type_key'
KEY_TYPE = sa.String(40)
OCCURRED = 'occurred'
KEY_FK = 'fk_timeline_events_interview_type_key'
KEY_CHECK = 'ck_timeline_events_interview_type_key'
KEY_UNIQUE = 'uq_timeline_events_one_initial_screening_key'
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

# (index, table, column): the indexes on existing tables.
APPLICATION_INDEXES: tuple[tuple[str, str, str], ...] = (
    ('ix_applications_company_id', 'applications', 'company_id'),
    ('ix_applications_platform_id', 'applications', 'platform_id'),
)

REPORT_KINDS: tuple[str, ...] = ('interview', 'offer', 'denied')
OFFER_HOW: tuple[str, ...] = ('call', 'email', 'meeting', 'platform_message')
NEGOTIATION: tuple[str, ...] = ('yes', 'some', 'no', 'didnt_try')
DENIED_HOW: tuple[str, ...] = (
    'email',
    'call',
    'platform_message',
    'in_interview',
    'no_answer',
)
DENIED_FEEDBACK: tuple[str, ...] = ('specific', 'generic', 'none')
FLAG_REASONS: tuple[str, ...] = (
    'identifies',
    'abusive',
    'false',
    'other_company',
    'other',
)
FLAG_RESOLUTIONS: tuple[str, ...] = ('restore', 'remove')

# (key, English name, Portuguese name, is_system, topics as (en, pt-BR)).
# Names and English topics: board ``AdminStages`` (Approved 2026-12-08);
# Portuguese topics written for this revision, for the owner to review.
SEED_STAGE_TYPES: tuple[
    tuple[str, str, str, bool, tuple[tuple[str, str], ...]], ...
] = (
    (
        'screening',
        'Screening',
        'Triagem',
        False,
        (
            ('Background', 'Experiência'),
            ('Salary', 'Salário'),
            ('Notice period', 'Aviso prévio'),
            ('English', 'Inglês'),
            ('Remote work', 'Trabalho remoto'),
            ('Why us', 'Por que a empresa'),
        ),
    ),
    (
        'technical',
        'Technical',
        'Técnica',
        False,
        (
            ('System design', 'Design de sistemas'),
            ('Algorithms', 'Algoritmos'),
            ('Live coding', 'Código ao vivo'),
            ('SQL', 'SQL'),
            ('APIs', 'APIs'),
            ('Testing', 'Testes'),
        ),
    ),
    (
        'cultural',
        'Cultural',
        'Cultural',
        False,
        (
            ('Values', 'Valores'),
            ('Conflict', 'Conflitos'),
            ('Teamwork', 'Trabalho em equipe'),
            ('Feedback', 'Feedback'),
            ('Failure story', 'História de fracasso'),
            ('Ownership', 'Senso de dono'),
        ),
    ),
    (
        'manager',
        'Manager',
        'Gestor',
        False,
        (
            ('Past projects', 'Projetos anteriores'),
            ('Team fit', 'Encaixe no time'),
            ('Leadership', 'Liderança'),
            ('Career goals', 'Objetivos de carreira'),
            ('Salary', 'Salário'),
            ('Remote work', 'Trabalho remoto'),
        ),
    ),
    (
        'take_home',
        'Take-home',
        'Desafio para casa',
        False,
        (
            ('Build an API', 'Construir uma API'),
            ('Frontend task', 'Tarefa de frontend'),
            ('Data task', 'Tarefa de dados'),
            ('Code review', 'Revisão de código'),
            ('Time limit', 'Prazo'),
            ('Docs', 'Documentação'),
        ),
    ),
    (
        'final',
        'Final',
        'Final',
        False,
        (
            ('Founders', 'Fundadores'),
            ('Vision', 'Visão'),
            ('Salary', 'Salário'),
            ('References', 'Referências'),
            ('Start date', 'Data de início'),
            ('Q&A', 'Perguntas e respostas'),
        ),
    ),
    (
        'other',
        'Other',
        'Outro',
        True,
        (
            ('Background', 'Experiência'),
            ('Salary', 'Salário'),
            ('Q&A', 'Perguntas e respostas'),
        ),
    ),
)

# (key, English name, Portuguese name, is_system, report stage type key),
# in ``InterviewType`` order, named as ``timeline.interviewType.*`` today.
SEED_INTERVIEW_TYPES: tuple[tuple[str, str, str, bool, str], ...] = (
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
)

# (key, name, description): stage beta, no list row (ADR-0018).
SEED_FEATURES: tuple[tuple[str, str, str], ...] = (
    (
        'interview_reports',
        'Interview reports',
        'A short report on each interview stage, offer and denial, asked '
        'when an application moves on, and shown without its author on the '
        'company page.',
    ),
    (
        'platform_insights',
        'Job platform insights',
        "Each job platform's reply rate across Applika, next to the user's "
        'own.',
    ),
)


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


KEY_CHECK_SQL = (
    f"(event_type = 'interview' AND {KEY} IS NOT NULL) "
    f"OR (event_type <> 'interview' AND {KEY} IS NULL)"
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

# Every row whose key does not stand for its legacy value takes the legacy
# value: the whole backfill on a first upgrade, the rows the previous image
# wrote or edited on a re-upgrade.
BACKFILL_SQL = (
    f'UPDATE {EVENTS} SET {KEY} = interview_type::text '
    f'WHERE ({_legacy_of(KEY)}) IS DISTINCT FROM interview_type'
)


def _id_column() -> sa.Column:
    return sa.Column('id', sa.BigInteger(), nullable=False, autoincrement=False)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    ]


def _managed_type_columns() -> list[sa.Column]:
    """The columns ``report_stage_types`` and ``interview_types`` share."""
    return [
        sa.Column('key', sa.String(40), nullable=False),
        sa.Column('name_en', sa.String(60), nullable=False),
        sa.Column('name_pt_br', sa.String(60), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.Column(
            'is_system',
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    ]


def _create_report_stage_types() -> None:
    op.create_table(
        'report_stage_types',
        _id_column(),
        *_timestamps(),
        *_managed_type_columns(),
        sa.PrimaryKeyConstraint('id', name='pk_report_stage_types'),
        sa.UniqueConstraint('key', name='uq_report_stage_types_key'),
    )


def _create_report_stage_topics() -> None:
    op.create_table(
        'report_stage_topics',
        _id_column(),
        *_timestamps(),
        sa.Column('report_stage_type_id', sa.BigInteger(), nullable=False),
        sa.Column('label_en', sa.String(40), nullable=False),
        sa.Column('label_pt_br', sa.String(40), nullable=False),
        sa.Column('sort_order', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_report_stage_topics'),
        sa.ForeignKeyConstraint(
            ['report_stage_type_id'],
            ['report_stage_types.id'],
            name='fk_report_stage_topics_report_stage_type_id',
            ondelete='CASCADE',
        ),
    )


def _create_interview_types() -> None:
    op.create_table(
        'interview_types',
        _id_column(),
        *_timestamps(),
        *_managed_type_columns(),
        sa.Column('report_stage_type_id', sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_interview_types'),
        sa.UniqueConstraint('key', name='uq_interview_types_key'),
        sa.ForeignKeyConstraint(
            ['report_stage_type_id'],
            ['report_stage_types.id'],
            name='fk_interview_types_report_stage_type_id',
            ondelete='RESTRICT',
        ),
    )


def _create_stage_reports() -> None:
    op.create_table(
        'stage_reports',
        _id_column(),
        *_timestamps(),
        sa.Column('timeline_event_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('public_id', sa.String(22), nullable=False),
        sa.Column('kind', sa.String(10), nullable=False),
        sa.Column(
            'skipped',
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column('report_stage_type_id', sa.BigInteger(), nullable=True),
        sa.Column('stage_name', sa.String(40), nullable=True),
        sa.Column('difficulty', sa.SmallInteger(), nullable=True),
        sa.Column('notes', sa.String(1000), nullable=True),
        sa.Column('how', sa.String(20), nullable=True),
        sa.Column('feedback', sa.String(10), nullable=True),
        sa.Column('negotiation', sa.String(10), nullable=True),
        sa.Column('hidden_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('removed_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id', name='pk_stage_reports'),
        sa.ForeignKeyConstraint(
            ['timeline_event_id'],
            ['timeline_events.id'],
            name='fk_stage_reports_timeline_event_id',
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['user_id'],
            ['users.id'],
            name='fk_stage_reports_user_id',
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['report_stage_type_id'],
            ['report_stage_types.id'],
            name='fk_stage_reports_report_stage_type_id',
            ondelete='RESTRICT',
        ),
        sa.UniqueConstraint(
            'timeline_event_id', name='uq_stage_reports_timeline_event_id'
        ),
        sa.UniqueConstraint('public_id', name='uq_stage_reports_public_id'),
        sa.CheckConstraint(
            f'kind IN ({_in_list(REPORT_KINDS)})',
            name='ck_stage_reports_kind',
        ),
        # Skipped: no content. Answered: difficulty and notes.
        sa.CheckConstraint(
            '(skipped AND report_stage_type_id IS NULL '
            'AND stage_name IS NULL AND difficulty IS NULL '
            'AND notes IS NULL AND how IS NULL AND feedback IS NULL '
            'AND negotiation IS NULL) '
            'OR (NOT skipped AND difficulty IS NOT NULL '
            'AND notes IS NOT NULL)',
            name='ck_stage_reports_content',
        ),
        sa.CheckConstraint(
            'difficulty BETWEEN 1 AND 5',
            name='ck_stage_reports_difficulty',
        ),
        sa.CheckConstraint(
            "kind <> 'interview' OR (how IS NULL AND feedback IS NULL "
            'AND negotiation IS NULL '
            'AND (skipped OR report_stage_type_id IS NOT NULL))',
            name='ck_stage_reports_interview',
        ),
        # A CHECK that evaluates to NULL passes: ``IS NOT NULL`` first, so
        # a missing value is refused, not let through by ``NULL IN (...)``.
        sa.CheckConstraint(
            "kind <> 'offer' OR (report_stage_type_id IS NULL "
            'AND stage_name IS NULL AND feedback IS NULL '
            'AND (skipped OR (how IS NOT NULL AND negotiation IS NOT NULL '
            f'AND how IN ({_in_list(OFFER_HOW)}) '
            f'AND negotiation IN ({_in_list(NEGOTIATION)}))))',
            name='ck_stage_reports_offer',
        ),
        sa.CheckConstraint(
            "kind <> 'denied' OR (report_stage_type_id IS NULL "
            'AND stage_name IS NULL AND negotiation IS NULL '
            'AND (skipped OR (how IS NOT NULL AND feedback IS NOT NULL '
            f'AND how IN ({_in_list(DENIED_HOW)}) '
            f'AND feedback IN ({_in_list(DENIED_FEEDBACK)}))))',
            name='ck_stage_reports_denied',
        ),
    )
    op.create_index('ix_stage_reports_user_id', 'stage_reports', ['user_id'])


def _create_stage_report_topics() -> None:
    op.create_table(
        'stage_report_topics',
        _id_column(),
        *_timestamps(),
        sa.Column('stage_report_id', sa.BigInteger(), nullable=False),
        sa.Column('report_stage_topic_id', sa.BigInteger(), nullable=True),
        sa.Column('label', sa.String(40), nullable=False),
        sa.Column('position', sa.SmallInteger(), nullable=False),
        sa.PrimaryKeyConstraint('id', name='pk_stage_report_topics'),
        sa.ForeignKeyConstraint(
            ['stage_report_id'],
            ['stage_reports.id'],
            name='fk_stage_report_topics_stage_report_id',
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['report_stage_topic_id'],
            ['report_stage_topics.id'],
            name='fk_stage_report_topics_report_stage_topic_id',
            ondelete='SET NULL',
        ),
    )
    op.create_index(
        'ix_stage_report_topics_stage_report_id',
        'stage_report_topics',
        ['stage_report_id'],
    )
    op.create_index(
        'ix_stage_report_topics_report_stage_topic_id',
        'stage_report_topics',
        ['report_stage_topic_id'],
    )


def _create_stage_report_flags() -> None:
    op.create_table(
        'stage_report_flags',
        _id_column(),
        *_timestamps(),
        sa.Column('stage_report_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('reason', sa.String(20), nullable=False),
        sa.Column('details', sa.String(500), nullable=True),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('resolution', sa.String(10), nullable=True),
        sa.Column('resolved_by', sa.BigInteger(), nullable=True),
        sa.PrimaryKeyConstraint('id', name='pk_stage_report_flags'),
        sa.ForeignKeyConstraint(
            ['stage_report_id'],
            ['stage_reports.id'],
            name='fk_stage_report_flags_stage_report_id',
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['user_id'],
            ['users.id'],
            name='fk_stage_report_flags_user_id',
            ondelete='CASCADE',
        ),
        sa.ForeignKeyConstraint(
            ['resolved_by'],
            ['users.id'],
            name='fk_stage_report_flags_resolved_by',
            ondelete='SET NULL',
        ),
        sa.UniqueConstraint(
            'stage_report_id',
            'user_id',
            name='uq_stage_report_flags_report_user',
        ),
        sa.CheckConstraint(
            f'reason IN ({_in_list(FLAG_REASONS)})',
            name='ck_stage_report_flags_reason',
        ),
        # Open: no resolution. Resolved: restore or remove.
        sa.CheckConstraint(
            '(resolved_at IS NULL AND resolution IS NULL) '
            'OR (resolved_at IS NOT NULL AND resolution IS NOT NULL '
            f'AND resolution IN ({_in_list(FLAG_RESOLUTIONS)}))',
            name='ck_stage_report_flags_resolution',
        ),
    )
    op.create_index(
        'ix_stage_report_flags_open',
        'stage_report_flags',
        ['stage_report_id'],
        postgresql_where=sa.text('resolved_at IS NULL'),
    )


_CREATORS = {
    'report_stage_types': _create_report_stage_types,
    'report_stage_topics': _create_report_stage_topics,
    'interview_types': _create_interview_types,
    'stage_reports': _create_stage_reports,
    'stage_report_topics': _create_stage_report_topics,
    'stage_report_flags': _create_stage_report_flags,
}


def _tables(bind: sa.engine.Connection) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def _column_names(bind: sa.engine.Connection, table: str) -> set[str]:
    return {column['name'] for column in sa.inspect(bind).get_columns(table)}


def _index_names(bind: sa.engine.Connection, table: str) -> set[str]:
    return {
        name
        for index in sa.inspect(bind).get_indexes(table)
        if (name := index['name']) is not None
    }


def _constraint_exists(bind: sa.engine.Connection, name: str) -> bool:
    return (
        bind.execute(
            sa.text(
                'SELECT 1 FROM pg_constraint WHERE conname = :name '
                f"AND conrelid = '{EVENTS}'::regclass"
            ),
            {'name': name},
        ).first()
        is not None
    )


def _adopt_tables(bind: sa.engine.Connection) -> set[str]:
    """Rename back the ``_old`` twin this revision's downgrade left, rows
    included; else create the table. One that exists is kept. Returns the
    tables created in this run: only those take the seeds."""
    tables = _tables(bind)
    created: set[str] = set()
    for table in NEW_TABLES:
        if table in tables:
            continue
        if f'{table}_old' in tables:
            op.rename_table(f'{table}_old', table)
        else:
            _CREATORS[table]()
            created.add(table)
    return created


def _adopt_column(
    bind: sa.engine.Connection, name: str, type_: sa.types.TypeEngine
) -> None:
    columns = _column_names(bind, EVENTS)
    if name in columns:
        return
    if f'{name}_old' in columns:
        op.alter_column(
            EVENTS,
            f'{name}_old',
            new_column_name=name,
            existing_type=type_,
            existing_nullable=True,
        )
    else:
        op.add_column(EVENTS, sa.Column(name, type_, nullable=True))


def _seed_stage_types(bind: sa.engine.Connection) -> None:
    """Into ``report_stage_types`` as this run creates it, topics included."""
    now = datetime.now(timezone.utc)
    for order, (key, name_en, name_pt_br, is_system, topics) in enumerate(
        SEED_STAGE_TYPES, start=1
    ):
        stage_type_id = bind.execute(
            sa.text(
                'INSERT INTO report_stage_types '
                '(id, created_at, key, name_en, name_pt_br, sort_order, '
                'is_system) '
                'VALUES (:id, :now, :key, :name_en, :name_pt_br, :order, '
                ':is_system) '
                'RETURNING id'
            ),
            {
                'id': generate_snowflake_id(),
                'now': now,
                'key': key,
                'name_en': name_en,
                'name_pt_br': name_pt_br,
                'order': order,
                'is_system': is_system,
            },
        ).scalar_one()
        for position, (label_en, label_pt_br) in enumerate(topics, start=1):
            bind.execute(
                sa.text(
                    'INSERT INTO report_stage_topics '
                    '(id, created_at, report_stage_type_id, label_en, '
                    'label_pt_br, sort_order) '
                    'VALUES (:id, :now, :stage_type_id, :label_en, '
                    ':label_pt_br, :order)'
                ),
                {
                    'id': generate_snowflake_id(),
                    'now': now,
                    'stage_type_id': stage_type_id,
                    'label_en': label_en,
                    'label_pt_br': label_pt_br,
                    'order': position,
                },
            )


def _seed_interview_types(bind: sa.engine.Connection, *, created: bool) -> None:
    """All seven, in order, into ``interview_types`` as this run creates it.

    Into a re-adopted one, only a seeded type an admin deleted that an
    event's legacy column names again: the backfill gives that event the
    key, which must exist. It comes back archived (``unknown``, the system
    row, never is), last, pre-filling its stage type or else ``other``.
    """
    now = datetime.now(timezone.utc)
    for key, name_en, name_pt_br, is_system, stage in SEED_INTERVIEW_TYPES:
        bind.execute(
            sa.text(
                'INSERT INTO interview_types '
                '(id, created_at, key, name_en, name_pt_br, sort_order, '
                'is_system, archived_at, report_stage_type_id) '
                'SELECT :id, :now, :key, :name_en, :name_pt_br, '
                '(SELECT COALESCE(MAX(sort_order), 0) + 1 '
                'FROM interview_types), :is_system, :archived_at, s.id '
                'FROM report_stage_types s '
                "WHERE s.key IN (:stage, 'other') "
                'AND (CAST(:created AS boolean) OR EXISTS ('
                'SELECT 1 FROM timeline_events e '
                'WHERE e.interview_type::text = :legacy)) '
                'ORDER BY s.key = :stage DESC LIMIT 1 '
                'ON CONFLICT (key) DO NOTHING'
            ),
            {
                'id': generate_snowflake_id(),
                'now': now,
                'key': key,
                'name_en': name_en,
                'name_pt_br': name_pt_br,
                'is_system': is_system,
                'archived_at': None if created or is_system else now,
                'stage': stage,
                'created': created,
                # Its own parameter: Postgres types ``:key`` varchar above
                # and would type it text here.
                'legacy': key,
            },
        )


def _seed_features(bind: sa.engine.Connection) -> None:
    now = datetime.now(timezone.utc)
    for key, name, description in SEED_FEATURES:
        bind.execute(
            sa.text(
                'INSERT INTO features '
                '(id, key, name, description, stage, released_at, '
                'created_at) '
                "VALUES (:id, :key, :name, :description, 'beta', NULL, "
                ':now) '
                'ON CONFLICT (key) DO NOTHING'
            ),
            {
                'id': generate_snowflake_id(),
                'key': key,
                'name': name,
                'description': description,
                'now': now,
            },
        )


def _adopt_interview_type_key(bind: sa.engine.Connection) -> None:
    _adopt_column(bind, KEY, KEY_TYPE)
    op.execute(BACKFILL_SQL)
    # The FK travels with a renamed column; a new column gets it once every
    # row holds a seeded key.
    if not _constraint_exists(bind, KEY_FK):
        op.create_foreign_key(
            KEY_FK,
            EVENTS,
            'interview_types',
            [KEY],
            ['key'],
            ondelete='RESTRICT',
        )
    if not _constraint_exists(bind, KEY_CHECK):
        op.create_check_constraint(KEY_CHECK, EVENTS, KEY_CHECK_SQL)
    if KEY_UNIQUE not in _index_names(bind, EVENTS):
        op.create_index(
            KEY_UNIQUE,
            EVENTS,
            ['application_id'],
            unique=True,
            postgresql_where=sa.text(f"{KEY} = 'initial_screening'"),
        )
    op.execute(SYNC_FUNCTION_SQL)
    op.execute(SYNC_TRIGGER_SQL)


def _create_application_indexes(bind: sa.engine.Connection) -> None:
    existing = _index_names(bind, 'applications')
    for index, table, column in APPLICATION_INDEXES:
        if index not in existing:
            op.create_index(index, table, [column])


def upgrade() -> None:
    bind = op.get_bind()

    created = _adopt_tables(bind)
    if 'report_stage_types' in created:
        _seed_stage_types(bind)
    _seed_interview_types(bind, created='interview_types' in created)

    _adopt_interview_type_key(bind)
    _adopt_column(bind, OCCURRED, sa.Boolean())

    _create_application_indexes(bind)
    _seed_features(bind)


def _retire_column(
    bind: sa.engine.Connection, name: str, type_: sa.types.TypeEngine
) -> None:
    columns = _column_names(bind, EVENTS)
    if name in columns and f'{name}_old' not in columns:
        op.alter_column(
            EVENTS,
            name,
            new_column_name=f'{name}_old',
            existing_type=type_,
            existing_nullable=True,
        )


def downgrade() -> None:
    bind = op.get_bind()

    # The trigger goes first: the parent's image writes the legacy column
    # only, and nothing may sync it into a column the parent does not know.
    op.execute(f'DROP TRIGGER IF EXISTS {SYNC_TRIGGER} ON {EVENTS}')
    op.execute(f'DROP FUNCTION IF EXISTS {SYNC_FUNCTION}()')
    # Constraints and indexes, no data: the key CHECK would refuse every
    # interview event the parent's image writes.
    op.execute(f'ALTER TABLE {EVENTS} DROP CONSTRAINT IF EXISTS {KEY_CHECK}')
    op.execute(f'DROP INDEX IF EXISTS {KEY_UNIQUE}')
    for index, _table, _column in reversed(APPLICATION_INDEXES):
        op.execute(f'DROP INDEX IF EXISTS {index}')

    # Rename, never drop: every value stays for the re-upgrade.
    _retire_column(bind, OCCURRED, sa.Boolean())
    _retire_column(bind, KEY, KEY_TYPE)

    tables = _tables(bind)
    for table in reversed(NEW_TABLES):
        if table in tables and f'{table}_old' not in tables:
            op.rename_table(table, f'{table}_old')

    # Kept: the interview_reports and platform_insights feature rows.
