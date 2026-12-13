"""Chiffrage - widen cost detail qty/unit_cost precision (additive).

Revision ID: 20261213_0015
Revises: 20261213_0014
Create Date: 2026-12-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261213_0015"
down_revision = "20261213_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "chiffrage_cost_details",
        "quantity",
        existing_type=sa.Numeric(16, 4),
        type_=sa.Numeric(18, 6),
        existing_nullable=True,
    )
    op.alter_column(
        "chiffrage_cost_details",
        "unit_cost",
        existing_type=sa.Numeric(16, 4),
        type_=sa.Numeric(18, 6),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "chiffrage_cost_details",
        "unit_cost",
        existing_type=sa.Numeric(18, 6),
        type_=sa.Numeric(16, 4),
        existing_nullable=True,
    )
    op.alter_column(
        "chiffrage_cost_details",
        "quantity",
        existing_type=sa.Numeric(18, 6),
        type_=sa.Numeric(16, 4),
        existing_nullable=True,
    )
