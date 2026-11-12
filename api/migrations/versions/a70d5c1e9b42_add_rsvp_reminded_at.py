"""add rsvp_reminded_at

Revision ID: a70d5c1e9b42
Revises: 82cb9404f429
Create Date: 2026-11-12 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a70d5c1e9b42'
down_revision: Union[str, Sequence[str], None] = '82cb9404f429'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('class_sessions', sa.Column('rsvp_reminded_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('class_sessions', 'rsvp_reminded_at')
