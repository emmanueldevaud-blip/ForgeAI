"""Chiffrage Lot 4 - materialized lines + aggregates (additive).

Revision ID: 20261211_0004
Revises: 20261211_0003
Create Date: 2026-12-11
"""

from alembic import op
import sqlalchemy as sa

revision = "20261211_0004"
down_revision = "20261211_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_lines",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("version_id", sa.Integer(), sa.ForeignKey("chiffrage_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("budget_id", sa.Integer(), sa.ForeignKey("chiffrage_budgets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("import_batch_id", sa.Integer(), sa.ForeignKey("chiffrage_import_batches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("staged_row_id", sa.Integer(), sa.ForeignKey("chiffrage_import_staged_rows.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parent_line_id", sa.Integer(), sa.ForeignKey("chiffrage_lines.id", ondelete="SET NULL"), nullable=True),
        sa.Column("nomenclature_node_id", sa.Integer(), sa.ForeignKey("chiffrage_nomenclature_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("area_code", sa.String(length=30), nullable=True),
        sa.Column("element_code", sa.String(length=30), nullable=True),
        sa.Column("subelement_code", sa.String(length=30), nullable=True),
        sa.Column("ratio_code", sa.String(length=60), nullable=True),
        sa.Column("label", sa.String(length=500), nullable=True),
        sa.Column("option_phase", sa.String(length=100), nullable=True),
        sa.Column("is_option", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("quantity", sa.Numeric(16, 4), nullable=True),
        sa.Column("quantity_formula", sa.Text(), nullable=True),
        sa.Column("quantity_resolution_status", sa.String(length=30), nullable=True),
        sa.Column("unit_code", sa.String(length=20), nullable=True),
        sa.Column("unit_cost", sa.Numeric(16, 4), nullable=True),
        sa.Column("amount_excl_inflation", sa.Numeric(16, 2), nullable=True),
        sa.Column("inflation_amount", sa.Numeric(16, 2), nullable=True),
        sa.Column("amount_incl_inflation", sa.Numeric(16, 2), nullable=True),
        sa.Column("source_quantity", sa.String(length=100), nullable=True),
        sa.Column("source_unit_cost", sa.String(length=100), nullable=True),
        sa.Column("source_amount_excl_inflation", sa.String(length=100), nullable=True),
        sa.Column("source_inflation_amount", sa.String(length=100), nullable=True),
        sa.Column("source_amount_incl_inflation", sa.String(length=100), nullable=True),
        sa.Column("is_computed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source_row_number", sa.Integer(), nullable=True),
        sa.Column("anomaly_flags", sa.JSON(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chiffrage_lines_version_id", "chiffrage_lines", ["version_id"])
    op.create_index("ix_chiffrage_lines_budget_id", "chiffrage_lines", ["budget_id"])
    op.create_index("ix_chiffrage_lines_project_id", "chiffrage_lines", ["project_id"])
    op.create_index("ix_chiffrage_lines_batch_id", "chiffrage_lines", ["import_batch_id"])
    op.create_index("ix_chiffrage_lines_staged_row_id", "chiffrage_lines", ["staged_row_id"])
    op.create_index("ix_chiffrage_lines_parent_id", "chiffrage_lines", ["parent_line_id"])
    op.create_index("ix_chiffrage_lines_nom_id", "chiffrage_lines", ["nomenclature_node_id"])
    op.create_index("ix_chiffrage_lines_ver_level", "chiffrage_lines", ["version_id", "level"])
    op.create_index("ix_chiffrage_lines_ver_parent", "chiffrage_lines", ["version_id", "parent_line_id"])
    op.create_index("ix_chiffrage_lines_ver_nom", "chiffrage_lines", ["version_id", "nomenclature_node_id"])
    op.create_index("ix_chiffrage_lines_ver_codes", "chiffrage_lines", ["version_id", "area_code", "element_code", "subelement_code"])


def downgrade() -> None:
    op.drop_index("ix_chiffrage_lines_ver_codes", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_ver_nom", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_ver_parent", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_ver_level", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_nom_id", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_parent_id", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_staged_row_id", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_batch_id", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_project_id", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_budget_id", table_name="chiffrage_lines")
    op.drop_index("ix_chiffrage_lines_version_id", table_name="chiffrage_lines")
    op.drop_table("chiffrage_lines")
