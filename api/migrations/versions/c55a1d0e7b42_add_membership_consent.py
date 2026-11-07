"""add membership consent

Revision ID: c55a1d0e7b42
Revises: 90f74ad6041d
Create Date: 2026-11-07 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c55a1d0e7b42'
down_revision: Union[str, Sequence[str], None] = '90f74ad6041d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('memberships', sa.Column('consented_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('memberships', sa.Column('consent_version', sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('memberships', 'consent_version')
    op.drop_column('memberships', 'consented_at')
