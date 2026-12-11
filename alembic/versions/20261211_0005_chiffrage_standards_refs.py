"""Chiffrage Lot 6-8 - standards and reference tables (additive).

Revision ID: 20261211_0005
Revises: 20261211_0004
Create Date: 2026-12-11
"""

from alembic import op
import sqlalchemy as sa

revision = "20261211_0005"
down_revision = "20261211_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_standard_cost_sets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("typology", sa.String(length=20), nullable=False),
        sa.Column("scope", sa.String(length=30), nullable=False, server_default="project"),
        sa.Column("unit_code", sa.String(length=30), nullable=False, server_default="m2_batiment"),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default="EUR"),
        sa.Column("version_label", sa.String(length=100), nullable=True),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chiffrage_std_sets_typology", "chiffrage_standard_cost_sets", ["typology"])

    op.create_table(
        "chiffrage_standard_cost_lines",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("standard_set_id", sa.Integer(), sa.ForeignKey("chiffrage_standard_cost_sets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nomenclature_node_id", sa.Integer(), sa.ForeignKey("chiffrage_nomenclature_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("area_code", sa.String(length=30), nullable=True),
        sa.Column("element_code", sa.String(length=30), nullable=True),
        sa.Column("subelement_code", sa.String(length=30), nullable=True),
        sa.Column("label", sa.String(length=255), nullable=True),
        sa.Column("unit_code", sa.String(length=30), nullable=False, server_default="m2_batiment"),
        sa.Column("amount", sa.Numeric(16, 2), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default="EUR"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chiffrage_std_lines_set_id", "chiffrage_standard_cost_lines", ["standard_set_id"])
    op.create_index("ix_chiffrage_std_lines_node_id", "chiffrage_standard_cost_lines", ["nomenclature_node_id"])

    op.create_table(
        "chiffrage_ratio_references",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source_name", sa.String(length=150), nullable=False, server_default="excel_ratios"),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=True),
        sa.Column("unit_code", sa.String(length=30), nullable=True),
        sa.Column("typology_scope", sa.String(length=30), nullable=True),
        sa.Column("value", sa.Numeric(16, 4), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chiffrage_ratio_refs_code", "chiffrage_ratio_references", ["code"])

    op.create_table(
        "chiffrage_article_references",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source_name", sa.String(length=150), nullable=False, server_default="excel_articles"),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=True),
        sa.Column("unit_code", sa.String(length=30), nullable=True),
        sa.Column("territory", sa.String(length=100), nullable=True),
        sa.Column("price", sa.Numeric(16, 4), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chiffrage_article_refs_code", "chiffrage_article_references", ["code"])


def downgrade() -> None:
    op.drop_index("ix_chiffrage_article_refs_code", table_name="chiffrage_article_references")
    op.drop_table("chiffrage_article_references")
    op.drop_index("ix_chiffrage_ratio_refs_code", table_name="chiffrage_ratio_references")
    op.drop_table("chiffrage_ratio_references")
    op.drop_index("ix_chiffrage_std_lines_node_id", table_name="chiffrage_standard_cost_lines")
    op.drop_index("ix_chiffrage_std_lines_set_id", table_name="chiffrage_standard_cost_lines")
    op.drop_table("chiffrage_standard_cost_lines")
    op.drop_index("ix_chiffrage_std_sets_typology", table_name="chiffrage_standard_cost_sets")
    op.drop_table("chiffrage_standard_cost_sets")
