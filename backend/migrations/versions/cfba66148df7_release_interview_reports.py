"""release interview reports: retire the interview_reports feature rows to _old (ADR-0033)

Revision ID: cfba66148df7
Revises: 5b0e2c7a9d41
Create Date: 2026-12-17 10:00:00.000000

Interview reports are on for every user (ADR-0033): no code reads the
``interview_reports`` key any more, so its ``features`` row leaves the
registry (``/admin/features`` and ``/users/me/features`` list every row),
with its ``feature_beta_users`` and ``feature_admin_opt_outs`` rows. No
other table references ``features``.

## What upgrade() does

Copies, then deletes, keeping every row and value:

1. creates ``features_old``, ``feature_beta_users_old`` and
   ``feature_admin_opt_outs_old`` (``LIKE`` their source: the same columns,
   no key, no foreign key, so a later user delete leaves the copy alone);
2. copies into them the ``interview_reports`` row, its beta list and its
   opt-outs, ids and timestamps included;
3. deletes the beta list and the opt-outs (both foreign keys cascade; they
   are deleted first anyway, so the revision does not lean on the cascade),
   then the row.

## What downgrade() does

Puts the copies back as they were (the row's id, stage, ``released_at``,
name and description; each enrolment and opt-out with its id and
``added_by``), then drops the three ``_old`` tables, now empty of anything
the source tables do not hold again. An enrolment or opt-out of a user
deleted since the upgrade is not restored (the cascade would have deleted
it), and an ``added_by`` naming a deleted admin reads NULL (its ``SET
NULL``). If a row with the key exists already, it is kept and the lists
are restored onto it.

## Release

One release (ADR-0033). The image that ships with this revision no longer
reads the row, so it runs on the schema before and after it: the owner runs
``alembic upgrade head`` once that image is live
(``prod-release-runbook.md``). The image before it still gates reports on
the row, so a rollback runs this downgrade before the swarm stack points
back to the previous image.

## non-destructive-migrations.md

Rule 1: ``downgrade()`` works and is not empty. Rule 2: ``upgrade()`` drops
no column and no table. Rules 3 and 4: the retired rows move to ``_old``
tables in this revision, before they leave their sources. Rule 5:
``downgrade()`` restores them from the copies. Rule 7: no model maps an
``_old`` table. Rule 9: the ``_old`` tables are removed only in a dedicated
change the owner explicitly orders, never here.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'cfba66148df7'
down_revision: Union[str, None] = '5b0e2c7a9d41'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FEATURE_KEY = 'interview_reports'
# The source tables, parent first; each one's retired rows go to
# ``<table>_old``.
FEATURES = 'features'
BETA_USERS = 'feature_beta_users'
OPT_OUTS = 'feature_admin_opt_outs'
RETIRED_TABLES = (FEATURES, BETA_USERS, OPT_OUTS)

FEATURE_COLUMNS = (
    'id, created_at, updated_at, key, name, description, stage, released_at'
)

_FEATURE_ID = 'SELECT id FROM features WHERE key = :key'
_USER_EXISTS = 'EXISTS (SELECT 1 FROM users u WHERE u.id = {column})'


def _old(table: str) -> str:
    return f'{table}_old'


def upgrade() -> None:
    bind = op.get_bind()
    params = {'key': FEATURE_KEY}

    # Copy first, while the rows are still in their sources.
    for table in RETIRED_TABLES:
        op.execute(f'CREATE TABLE {_old(table)} (LIKE {table})')
        op.execute(
            f'COMMENT ON TABLE {_old(table)} IS '
            f"'{table} rows of the retired interview_reports feature, kept "
            'by revision cfba66148df7 (ADR-0033); its downgrade restores '
            "them.'"
        )
    bind.execute(
        sa.text(
            f'INSERT INTO {_old(FEATURES)} ({FEATURE_COLUMNS}) '
            f'SELECT {FEATURE_COLUMNS} FROM {FEATURES} WHERE key = :key'
        ),
        params,
    )
    bind.execute(
        sa.text(
            f'INSERT INTO {_old(BETA_USERS)} '
            '(id, created_at, updated_at, feature_id, user_id, added_by) '
            'SELECT id, created_at, updated_at, feature_id, user_id, added_by '
            f'FROM {BETA_USERS} WHERE feature_id IN ({_FEATURE_ID})'
        ),
        params,
    )
    bind.execute(
        sa.text(
            f'INSERT INTO {_old(OPT_OUTS)} '
            '(id, created_at, updated_at, feature_id, user_id) '
            'SELECT id, created_at, updated_at, feature_id, user_id '
            f'FROM {OPT_OUTS} WHERE feature_id IN ({_FEATURE_ID})'
        ),
        params,
    )

    # Then the registry forgets the key: lists first, the row last.
    bind.execute(
        sa.text(
            f'DELETE FROM {BETA_USERS} WHERE feature_id IN ({_FEATURE_ID})'
        ),
        params,
    )
    bind.execute(
        sa.text(f'DELETE FROM {OPT_OUTS} WHERE feature_id IN ({_FEATURE_ID})'),
        params,
    )
    bind.execute(sa.text(f'DELETE FROM {FEATURES} WHERE key = :key'), params)


def downgrade() -> None:
    bind = op.get_bind()
    params = {'key': FEATURE_KEY}

    bind.execute(
        sa.text(
            f'INSERT INTO {FEATURES} ({FEATURE_COLUMNS}) '
            f'SELECT {FEATURE_COLUMNS} FROM {_old(FEATURES)} '
            'WHERE key = :key '
            'ON CONFLICT (key) DO NOTHING'
        ),
        params,
    )
    # The lists follow the row that holds the key now: the restored one, or
    # one that existed already.
    bind.execute(
        sa.text(
            f'INSERT INTO {BETA_USERS} '
            '(id, created_at, updated_at, feature_id, user_id, added_by) '
            'SELECT o.id, o.created_at, o.updated_at, '
            f'({_FEATURE_ID}), o.user_id, '
            f'CASE WHEN {_USER_EXISTS.format(column="o.added_by")} '
            'THEN o.added_by END '
            f'FROM {_old(BETA_USERS)} o '
            f'WHERE {_USER_EXISTS.format(column="o.user_id")} '
            f'AND ({_FEATURE_ID}) IS NOT NULL '
            'ON CONFLICT DO NOTHING'
        ),
        params,
    )
    bind.execute(
        sa.text(
            f'INSERT INTO {OPT_OUTS} '
            '(id, created_at, updated_at, feature_id, user_id) '
            'SELECT o.id, o.created_at, o.updated_at, '
            f'({_FEATURE_ID}), o.user_id '
            f'FROM {_old(OPT_OUTS)} o '
            f'WHERE {_USER_EXISTS.format(column="o.user_id")} '
            f'AND ({_FEATURE_ID}) IS NOT NULL '
            'ON CONFLICT DO NOTHING'
        ),
        params,
    )

    # Every copy is back in its source: the _old tables hold nothing more.
    for table in reversed(RETIRED_TABLES):
        op.drop_table(_old(table))
