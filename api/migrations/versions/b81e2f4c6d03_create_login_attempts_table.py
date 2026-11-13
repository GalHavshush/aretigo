"""create login_attempts table

Revision ID: b81e2f4c6d03
Revises: a70d5c1e9b42
Create Date: 2026-11-13 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b81e2f4c6d03'
down_revision: Union[str, Sequence[str], None] = 'a70d5c1e9b42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'login_attempts',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('email', sa.String(), nullable=False),
        sa.Column('ip', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_login_attempts_pair', 'login_attempts', ['email', 'ip', 'created_at'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_login_attempts_pair', table_name='login_attempts')
    op.drop_table('login_attempts')
