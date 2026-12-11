"""Chiffrage Lot 2 - import batches and staged rows (additive).

Revision ID: 20261211_0002
Revises: 20261211_0001
Create Date: 2026-12-11
"""

from alembic import op
import sqlalchemy as sa

revision = "20261211_0002"
down_revision = "20261211_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_import_batches",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("reference", sa.String(length=64), nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("budget_id", sa.Integer(), sa.ForeignKey("chiffrage_budgets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_storage_path", sa.String(length=500), nullable=False),
        sa.Column("file_hash_sha256", sa.String(length=64), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("mime_type", sa.String(length=120), nullable=True),
        sa.Column("source_sheet", sa.String(length=100), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="analyzed"),
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rows_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_level5", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_importable", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_warning", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_blocking", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_unresolved_formula", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_missing_hierarchy", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("anomaly_summary", sa.JSON(), nullable=True),
        sa.Column("detected_project_name", sa.String(length=255), nullable=True),
        sa.Column("detected_typology", sa.String(length=50), nullable=True),
        sa.UniqueConstraint("reference", name="uq_chiffrage_import_batches_reference"),
    )
    op.create_index("ix_chiffrage_import_batches_reference", "chiffrage_import_batches", ["reference"])
    op.create_index("ix_chiffrage_import_batches_project_id", "chiffrage_import_batches", ["project_id"])
    op.create_index("ix_chiffrage_import_batches_budget_id", "chiffrage_import_batches", ["budget_id"])
    op.create_index("ix_chiffrage_import_batches_hash", "chiffrage_import_batches", ["file_hash_sha256"])
    op.create_index("ix_chiffrage_import_batches_status", "chiffrage_import_batches", ["status"])

    op.create_table(
        "chiffrage_import_staged_rows",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("chiffrage_import_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=True),
        sa.Column("area_code", sa.String(length=30), nullable=True),
        sa.Column("element_code", sa.String(length=30), nullable=True),
        sa.Column("subelement_code", sa.String(length=30), nullable=True),
        sa.Column("ratio_code", sa.String(length=60), nullable=True),
        sa.Column("label_raw", sa.Text(), nullable=True),
        sa.Column("option_phase", sa.String(length=100), nullable=True),
        sa.Column("quantity_raw", sa.String(length=100), nullable=True),
        sa.Column("unit_raw", sa.String(length=50), nullable=True),
        sa.Column("unit_cost_raw", sa.String(length=100), nullable=True),
        sa.Column("formula_origin", sa.Text(), nullable=True),
        sa.Column("computed_value_in_file", sa.String(length=100), nullable=True),
        sa.Column("imported_value", sa.String(length=100), nullable=True),
        sa.Column("resolution_status", sa.String(length=30), nullable=False, server_default="resolved"),
        sa.Column("total_raw", sa.String(length=100), nullable=True),
        sa.Column("inflation_raw", sa.String(length=100), nullable=True),
        sa.Column("total_inflation_raw", sa.String(length=100), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=True),
        sa.Column("anomaly_codes", sa.JSON(), nullable=True),
        sa.Column("anomaly_messages", sa.JSON(), nullable=True),
        sa.Column("is_blocking", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
    )
    op.create_index("ix_chiffrage_import_rows_batch_id", "chiffrage_import_staged_rows", ["batch_id"])
    op.create_index("ix_chiffrage_import_rows_batch_level", "chiffrage_import_staged_rows", ["batch_id", "level"])
    op.create_index("ix_chiffrage_import_rows_fingerprint", "chiffrage_import_staged_rows", ["fingerprint"])


def downgrade() -> None:
    op.drop_index("ix_chiffrage_import_rows_fingerprint", table_name="chiffrage_import_staged_rows")
    op.drop_index("ix_chiffrage_import_rows_batch_level", table_name="chiffrage_import_staged_rows")
    op.drop_index("ix_chiffrage_import_rows_batch_id", table_name="chiffrage_import_staged_rows")
    op.drop_table("chiffrage_import_staged_rows")
    op.drop_index("ix_chiffrage_import_batches_status", table_name="chiffrage_import_batches")
    op.drop_index("ix_chiffrage_import_batches_hash", table_name="chiffrage_import_batches")
    op.drop_index("ix_chiffrage_import_batches_budget_id", table_name="chiffrage_import_batches")
    op.drop_index("ix_chiffrage_import_batches_project_id", table_name="chiffrage_import_batches")
    op.drop_index("ix_chiffrage_import_batches_reference", table_name="chiffrage_import_batches")
    op.drop_table("chiffrage_import_batches")
