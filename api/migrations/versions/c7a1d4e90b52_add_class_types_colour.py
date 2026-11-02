"""add class_types colour

Revision ID: c7a1d4e90b52
Revises: b434d13731cb
Create Date: 2026-11-02 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7a1d4e90b52'
down_revision: Union[str, Sequence[str], None] = 'b434d13731cb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('class_types', sa.Column('colour', sa.String(), server_default='orange', nullable=False))
    op.create_check_constraint(
        'ck_class_types_colour', 'class_types', "colour IN ('orange', 'peach', 'blue', 'green', 'purple', 'grey')"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_class_types_colour', 'class_types', type_='check')
    op.drop_column('class_types', 'colour')
