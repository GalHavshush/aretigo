"""add participants removed_at

Revision ID: 90f74ad6041d
Revises: 6873552fac47
Create Date: 2026-11-06 20:39:56.383249

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '90f74ad6041d'
down_revision: Union[str, Sequence[str], None] = '6873552fac47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('participants', sa.Column('removed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('participants', 'removed_at')
