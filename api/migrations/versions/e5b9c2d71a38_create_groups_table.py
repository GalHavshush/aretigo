"""create groups table

Revision ID: e5b9c2d71a38
Revises: d2f6a8b13c47
Create Date: 2026-11-04 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5b9c2d71a38'
down_revision: Union[str, Sequence[str], None] = 'd2f6a8b13c47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'groups',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('tenant_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'id', name='uq_groups_tenant_id_id'),
    )
    op.create_index(
        'uq_groups_tenant_id_lower_name', 'groups', ['tenant_id', sa.text('lower(name)')], unique=True
    )
    # Every studio that exists keeps at least one group, because every person will need one: the
    # starter group is "Adults", and its owner can rename it.
    op.execute("INSERT INTO groups (tenant_id, name) SELECT id, 'Adults' FROM tenants")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('uq_groups_tenant_id_lower_name', table_name='groups')
    op.drop_table('groups')
