"""Add chiffrage_article_unit_conversions mapping table (additive).

Revision ID: 20261217_0018
Revises: 20261214_0017
Create Date: 2026-12-17
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261217_0018"
down_revision = "20261214_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_article_unit_conversions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code_hub", sa.String(length=100), nullable=True),
        sa.Column("code_std", sa.String(length=100), nullable=True),
        sa.Column("label", sa.String(length=500), nullable=True),
        sa.Column("real_unit", sa.String(length=50), nullable=True),
        sa.Column("ref_unit", sa.String(length=50), nullable=True),
        sa.Column("factor_real_to_ref", sa.Numeric(16, 6), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("source", sa.String(length=30), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chiffrage_article_unit_conversions_code_hub", "chiffrage_article_unit_conversions", ["code_hub"])
    op.create_index("ix_chiffrage_article_unit_conversions_code_std", "chiffrage_article_unit_conversions", ["code_std"])


def downgrade() -> None:
    op.drop_index("ix_chiffrage_article_unit_conversions_code_std", table_name="chiffrage_article_unit_conversions")
    op.drop_index("ix_chiffrage_article_unit_conversions_code_hub", table_name="chiffrage_article_unit_conversions")
    op.drop_table("chiffrage_article_unit_conversions")
