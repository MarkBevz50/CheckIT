"""tender_ids: our own UA-ID -> tender ID (hex) table (E1.7a)

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-29

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'tender_ids',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('ua_id', sa.String(length=40), nullable=False),
        sa.Column('hex_id', sa.String(length=32), nullable=False),
        sa.Column('source', sa.String(length=20), nullable=False),
        sa.Column('resolved_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_tender_ids')),
        sa.UniqueConstraint('ua_id', name=op.f('uq_tender_ids_ua_id')),
    )
    op.create_index(op.f('ix_tender_ids_hex_id'), 'tender_ids', ['hex_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_tender_ids_hex_id'), table_name='tender_ids')
    op.drop_table('tender_ids')
