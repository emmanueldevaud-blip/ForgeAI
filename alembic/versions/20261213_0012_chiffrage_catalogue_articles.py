"""Chiffrage - catalogue articles table (additive).

Revision ID: 20261213_0012
Revises: 20261213_0011
Create Date: 2026-12-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261213_0012"
down_revision = "20261213_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_catalogue_articles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("category", sa.String(length=255), nullable=True),
        sa.Column("code_std", sa.String(length=100), nullable=True),
        sa.Column("code_hub", sa.String(length=100), nullable=True),
        sa.Column("image_name", sa.String(length=500), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("manufacturer", sa.String(length=255), nullable=True),
        sa.Column("product_ref", sa.String(length=255), nullable=True),
        sa.Column("supplier", sa.String(length=255), nullable=True),
        sa.Column("supplier_ref", sa.String(length=255), nullable=True),
        sa.Column("supplier_description", sa.Text(), nullable=True),
        sa.Column("base_unit", sa.String(length=50), nullable=True),
        sa.Column("base_unit_price", sa.Numeric(16, 4), nullable=True),
        sa.Column("base_unit_conversion", sa.Numeric(16, 6), nullable=True),
        sa.Column("purchase_unit", sa.String(length=50), nullable=True),
        sa.Column("purchase_unit_price", sa.Numeric(16, 4), nullable=True),
        sa.Column("last_invoice_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("quoting_tool", sa.String(length=255), nullable=True),
        sa.Column("territory", sa.String(length=100), nullable=True),
        sa.Column("last_purchase_price", sa.Numeric(16, 4), nullable=True),
        sa.Column("item_type", sa.String(length=100), nullable=True),
        sa.Column("path", sa.String(length=500), nullable=True),
        sa.Column("row_hash", sa.String(length=64), nullable=False),
        sa.Column("source_file", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_chiffrage_catalogue_articles_category", "chiffrage_catalogue_articles", ["category"])
    op.create_index("ix_chiffrage_catalogue_articles_code_std", "chiffrage_catalogue_articles", ["code_std"])
    op.create_index("ix_chiffrage_catalogue_articles_code_hub", "chiffrage_catalogue_articles", ["code_hub"])
    op.create_index("ix_chiffrage_catalogue_articles_supplier", "chiffrage_catalogue_articles", ["supplier"])
    op.create_index("ix_chiffrage_catalogue_articles_territory", "chiffrage_catalogue_articles", ["territory"])
    op.create_index("ix_chiffrage_catalogue_articles_row_hash", "chiffrage_catalogue_articles", ["row_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_chiffrage_catalogue_articles_row_hash", table_name="chiffrage_catalogue_articles")
    op.drop_index("ix_chiffrage_catalogue_articles_territory", table_name="chiffrage_catalogue_articles")
    op.drop_index("ix_chiffrage_catalogue_articles_supplier", table_name="chiffrage_catalogue_articles")
    op.drop_index("ix_chiffrage_catalogue_articles_code_hub", table_name="chiffrage_catalogue_articles")
    op.drop_index("ix_chiffrage_catalogue_articles_code_std", table_name="chiffrage_catalogue_articles")
    op.drop_index("ix_chiffrage_catalogue_articles_category", table_name="chiffrage_catalogue_articles")
    op.drop_table("chiffrage_catalogue_articles")
