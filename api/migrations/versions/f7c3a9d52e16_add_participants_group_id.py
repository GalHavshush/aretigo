"""add participants group_id

Revision ID: f7c3a9d52e16
Revises: e5b9c2d71a38
Create Date: 2026-11-04 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f7c3a9d52e16'
down_revision: Union[str, Sequence[str], None] = 'e5b9c2d71a38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Nullable first, so the people that exist can be filled in, then required.
    op.add_column('participants', sa.Column('group_id', sa.Uuid(), nullable=True))
    # Everyone starts in their studio's first group by name (every studio has "Adults", step 71).
    op.execute(
        "UPDATE participants SET group_id = ("
        " SELECT g.id FROM groups g WHERE g.tenant_id = participants.tenant_id"
        " ORDER BY g.name LIMIT 1)"
    )
    op.alter_column('participants', 'group_id', nullable=False)
    op.create_foreign_key(
        'fk_participants_group_same_tenant',
        'participants',
        'groups',
        ['tenant_id', 'group_id'],
        ['tenant_id', 'id'],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_participants_group_same_tenant', 'participants', type_='foreignkey')
    op.drop_column('participants', 'group_id')
