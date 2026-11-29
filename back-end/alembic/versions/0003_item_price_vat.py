"""tender_items: price_vat_included, the VAT flag that comes with the price (E1.11)

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('tender_items', sa.Column('price_vat_included', sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column('tender_items', 'price_vat_included')
