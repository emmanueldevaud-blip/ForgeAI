"""Add dashboard_enabled to modules

Revision ID: 20261122_0001
Revises: 20261121_0001
Create Date: 2026-12-03 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '20261122_0001'
down_revision = '20261121_0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'modules',
        sa.Column('dashboard_enabled', sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    op.drop_column('modules', 'dashboard_enabled')
