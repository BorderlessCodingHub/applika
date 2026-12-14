"""company_aliases: other spellings of a company (ADR-0032)

Revision ID: 5b0e2c7a9d41
Revises: c66a31bd38bf
Create Date: 2026-12-13 10:00:00.000000

Expand only (ADR-0005): one new table, nothing altered or dropped. The
existing applications are linked by ``app/scripts/normalize_companies.py``,
run by hand, never by this migration.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '5b0e2c7a9d41'
down_revision: Union[str, None] = 'c66a31bd38bf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'company_aliases',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('company_id', sa.BigInteger(), nullable=False),
        sa.Column('alias', sa.String(200), nullable=False),
        sa.Column('alias_key', sa.String(200), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(
            ['company_id'], ['companies.id'], ondelete='CASCADE'
        ),
        sa.UniqueConstraint('alias_key', name='uq_company_aliases_alias_key'),
    )
    op.create_index(
        'ix_company_aliases_company_id', 'company_aliases', ['company_id']
    )


def downgrade() -> None:
    op.drop_table('company_aliases')
