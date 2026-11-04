"""create class_type_groups table

Revision ID: a8d4e6b30f92
Revises: f7c3a9d52e16
Create Date: 2026-11-04 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a8d4e6b30f92'
down_revision: Union[str, Sequence[str], None] = 'f7c3a9d52e16'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # No rows means "for everyone", so every class type that exists keeps working as it was.
    op.create_table(
        'class_type_groups',
        sa.Column('class_type_id', sa.Uuid(), nullable=False),
        sa.Column('group_id', sa.Uuid(), nullable=False),
        sa.Column('tenant_id', sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id']),
        sa.ForeignKeyConstraint(
            ['tenant_id', 'class_type_id'],
            ['class_types.tenant_id', 'class_types.id'],
            name='fk_class_type_groups_class_type_same_tenant',
        ),
        sa.ForeignKeyConstraint(
            ['tenant_id', 'group_id'],
            ['groups.tenant_id', 'groups.id'],
            name='fk_class_type_groups_group_same_tenant',
        ),
        sa.PrimaryKeyConstraint('class_type_id', 'group_id'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('class_type_groups')
