"""VAT basis of prices (E1.8): tenders.vat_included, tender_items.price_vat_basis and price_vat_factor

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-29

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('tenders', sa.Column('vat_included', sa.Boolean(), nullable=True))
    op.add_column('tender_items', sa.Column('price_vat_basis', sa.String(length=20), nullable=True))
    op.add_column('tender_items', sa.Column('price_vat_factor', sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column('tender_items', 'price_vat_factor')
    op.drop_column('tender_items', 'price_vat_basis')
    op.drop_column('tenders', 'vat_included')
