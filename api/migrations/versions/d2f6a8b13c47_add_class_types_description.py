"""add class_types description

Revision ID: d2f6a8b13c47
Revises: c7a1d4e90b52
Create Date: 2026-11-02 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd2f6a8b13c47'
down_revision: Union[str, Sequence[str], None] = 'c7a1d4e90b52'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('class_types', sa.Column('description', sa.String(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('class_types', 'description')
