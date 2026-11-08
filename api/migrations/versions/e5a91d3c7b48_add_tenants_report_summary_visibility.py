"""add tenants.report_summary_visibility

Revision ID: e5a91d3c7b48
Revises: d4e8a2b61c07
Create Date: 2026-11-08 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5a91d3c7b48'
down_revision: Union[str, Sequence[str], None] = 'd4e8a2b61c07'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'tenants',
        sa.Column('report_summary_visibility', sa.String(), server_default='attendees', nullable=False),
    )
    op.create_check_constraint(
        'ck_tenants_report_summary_visibility',
        'tenants',
        "report_summary_visibility IN ('attendees', 'everyone')",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('ck_tenants_report_summary_visibility', 'tenants', type_='check')
    op.drop_column('tenants', 'report_summary_visibility')
