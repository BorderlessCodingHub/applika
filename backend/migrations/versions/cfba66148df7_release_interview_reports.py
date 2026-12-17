"""release interview reports: drop the interview_reports feature row (ADR-0033)

Revision ID: cfba66148df7
Revises: 5b0e2c7a9d41
Create Date: 2026-12-17 10:00:00.000000

Interview reports are on for every user (ADR-0033): no code reads the
``interview_reports`` key any more, so its ``features`` row goes, with its
``feature_beta_users`` and ``feature_admin_opt_outs`` rows (both FKs
cascade; they are deleted first anyway, so the revision does not lean on
the cascade). No other table references ``features``.

The downgrade puts the row back as revision ``8064c71d218a`` seeded it:
``interview_reports`` / "Interview reports" / the same description, stage
``beta``, ``released_at`` NULL, no beta list, ``ON CONFLICT (key) DO
NOTHING``. The enrolments and opt-outs are not restored.
"""

from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.lib.types import generate_snowflake_id

revision: str = 'cfba66148df7'
down_revision: Union[str, None] = '5b0e2c7a9d41'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FEATURE_KEY = 'interview_reports'
# As revision ``8064c71d218a`` ``SEED_FEATURES`` seeded it.
FEATURE_NAME = 'Interview reports'
FEATURE_DESCRIPTION = (
    'A short report on each interview stage, offer and denial, asked '
    'when an application moves on, and shown without its author on the '
    'company page.'
)

_FEATURE_ID = 'SELECT id FROM features WHERE key = :key'


def upgrade() -> None:
    bind = op.get_bind()
    params = {'key': FEATURE_KEY}
    bind.execute(
        sa.text(
            f'DELETE FROM feature_beta_users WHERE feature_id IN ({_FEATURE_ID})'
        ),
        params,
    )
    bind.execute(
        sa.text(
            'DELETE FROM feature_admin_opt_outs '
            f'WHERE feature_id IN ({_FEATURE_ID})'
        ),
        params,
    )
    bind.execute(sa.text('DELETE FROM features WHERE key = :key'), params)


def downgrade() -> None:
    op.get_bind().execute(
        sa.text(
            'INSERT INTO features '
            '(id, key, name, description, stage, released_at, created_at) '
            "VALUES (:id, :key, :name, :description, 'beta', NULL, :now) "
            'ON CONFLICT (key) DO NOTHING'
        ),
        {
            'id': generate_snowflake_id(),
            'key': FEATURE_KEY,
            'name': FEATURE_NAME,
            'description': FEATURE_DESCRIPTION,
            'now': datetime.now(timezone.utc),
        },
    )
