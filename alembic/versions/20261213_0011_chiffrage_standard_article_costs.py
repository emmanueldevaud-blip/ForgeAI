"""Chiffrage - standard article costs table (additive).

Revision ID: 20261213_0011
Revises: 20261212_0010
Create Date: 2026-12-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261213_0011"
down_revision = "20261212_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_standard_article_costs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(length=100), nullable=True),
        sa.Column("designation", sa.String(length=500), nullable=True),
        sa.Column("item_name_en", sa.String(length=500), nullable=True),
        sa.Column("category", sa.String(length=255), nullable=True),
        sa.Column("unit", sa.String(length=50), nullable=True),
        sa.Column("pu_fra", sa.Numeric(16, 4), nullable=True),

        sa.Column("pu_glp", sa.Numeric(16, 4), nullable=True),
        sa.Column("pu_glp_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pu_glp_var", sa.Numeric(10, 6), nullable=True),
        sa.Column("eff_glp", sa.Numeric(16, 4), nullable=True),

        sa.Column("pu_guf", sa.Numeric(16, 4), nullable=True),
        sa.Column("pu_guf_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pu_guf_var", sa.Numeric(10, 6), nullable=True),
        sa.Column("eff_guf", sa.Numeric(16, 4), nullable=True),

        sa.Column("pu_idf", sa.Numeric(16, 4), nullable=True),
        sa.Column("pu_idf_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pu_idf_var", sa.Numeric(10, 6), nullable=True),
        sa.Column("eff_idf", sa.Numeric(16, 4), nullable=True),

        sa.Column("pu_mtq", sa.Numeric(16, 4), nullable=True),
        sa.Column("pu_mtq_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pu_mtq_var", sa.Numeric(10, 6), nullable=True),
        sa.Column("eff_mtq", sa.Numeric(16, 4), nullable=True),

        sa.Column("pu_myt", sa.Numeric(16, 4), nullable=True),
        sa.Column("pu_myt_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pu_myt_var", sa.Numeric(10, 6), nullable=True),
        sa.Column("eff_myt", sa.Numeric(16, 4), nullable=True),

        sa.Column("pu_mus", sa.Numeric(16, 4), nullable=True),
        sa.Column("pu_mus_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pu_mus_var", sa.Numeric(10, 6), nullable=True),
        sa.Column("eff_mus", sa.Numeric(16, 4), nullable=True),

        sa.Column("pu_reu", sa.Numeric(16, 4), nullable=True),
        sa.Column("pu_reu_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pu_reu_var", sa.Numeric(10, 6), nullable=True),
        sa.Column("eff_reu", sa.Numeric(16, 4), nullable=True),

        sa.Column("pu_syc", sa.Numeric(16, 4), nullable=True),
        sa.Column("pu_syc_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pu_syc_var", sa.Numeric(10, 6), nullable=True),
        sa.Column("eff_syc", sa.Numeric(16, 4), nullable=True),

        sa.Column("eff_fra", sa.Numeric(16, 4), nullable=True),
        sa.Column("remark", sa.String(length=500), nullable=True),

        sa.Column("row_hash", sa.String(length=64), nullable=False),
        sa.Column("source_file", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_chiffrage_std_article_costs_code", "chiffrage_standard_article_costs", ["code"])
    op.create_index("ix_chiffrage_std_article_costs_category", "chiffrage_standard_article_costs", ["category"])
    op.create_index("ix_chiffrage_std_article_costs_row_hash", "chiffrage_standard_article_costs", ["row_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_chiffrage_std_article_costs_row_hash", table_name="chiffrage_standard_article_costs")
    op.drop_index("ix_chiffrage_std_article_costs_category", table_name="chiffrage_standard_article_costs")
    op.drop_index("ix_chiffrage_std_article_costs_code", table_name="chiffrage_standard_article_costs")
    op.drop_table("chiffrage_standard_article_costs")
