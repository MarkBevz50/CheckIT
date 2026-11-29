"""tender_items: unit_code, the Prozorro unit code of the item (E1.17)

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-29

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('tender_items', sa.Column('unit_code', sa.String(length=10), nullable=True))


def downgrade() -> None:
    op.drop_column('tender_items', 'unit_code')
