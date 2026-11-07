"""add invites participant

Revision ID: b7c2e41f9a36
Revises: a3f19c7d5e20
Create Date: 2026-11-07 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7c2e41f9a36'
down_revision: Union[str, Sequence[str], None] = 'a3f19c7d5e20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('invites', sa.Column('participant_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(
        'fk_invites_participant_same_tenant',
        'invites',
        'participants',
        ['tenant_id', 'participant_id'],
        ['tenant_id', 'id'],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_invites_participant_same_tenant', 'invites', type_='foreignkey')
    op.drop_column('invites', 'participant_id')
