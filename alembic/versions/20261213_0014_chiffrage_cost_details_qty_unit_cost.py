"""Chiffrage - add quantity and unit_cost to cost details (additive).

Revision ID: 20261213_0014
Revises: 20261213_0013
Create Date: 2026-12-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261213_0014"
down_revision = "20261213_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chiffrage_cost_details", sa.Column("quantity", sa.Numeric(16, 4), nullable=True))
    op.add_column("chiffrage_cost_details", sa.Column("unit_cost", sa.Numeric(16, 4), nullable=True))


def downgrade() -> None:
    op.drop_column("chiffrage_cost_details", "unit_cost")
    op.drop_column("chiffrage_cost_details", "quantity")
