"""Add base_uom to chiffrage_cost_details (additive).

Revision ID: 20261214_0017
Revises: 20261213_0016
Create Date: 2026-12-14
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261214_0017"
down_revision = "20261213_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chiffrage_cost_details", sa.Column("base_uom", sa.String(length=50), nullable=True))


def downgrade() -> None:
    op.drop_column("chiffrage_cost_details", "base_uom")
