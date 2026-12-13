"""Chiffrage - add item columns to cost details (additive).

Revision ID: 20261213_0013
Revises: 20261213_0012
Create Date: 2026-12-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261213_0013"
down_revision = "20261213_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chiffrage_cost_details", sa.Column("item_code", sa.String(length=100), nullable=True))
    op.add_column("chiffrage_cost_details", sa.Column("item_description", sa.String(length=500), nullable=True))
    op.add_column("chiffrage_cost_details", sa.Column("item_name", sa.String(length=255), nullable=True))
    op.create_index("ix_chiffrage_cost_details_item_code", "chiffrage_cost_details", ["item_code"])


def downgrade() -> None:
    op.drop_index("ix_chiffrage_cost_details_item_code", table_name="chiffrage_cost_details")
    op.drop_column("chiffrage_cost_details", "item_name")
    op.drop_column("chiffrage_cost_details", "item_description")
    op.drop_column("chiffrage_cost_details", "item_code")
