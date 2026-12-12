"""Chiffrage - cost details table (additive).

Revision ID: 20261212_0009
Revises: 20261212_0008
Create Date: 2026-12-12
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261212_0009"
down_revision = "20261212_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_cost_details",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("project_number", sa.String(length=50), nullable=True),
        sa.Column("proj_dim_code", sa.String(length=60), nullable=True),
        sa.Column("source_corp_code", sa.String(length=100), nullable=True),
        sa.Column("transaction_description", sa.String(length=500), nullable=True),
        sa.Column("extended_cost", sa.Numeric(16, 2), nullable=True),
        sa.Column("document_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("posting_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cost_type", sa.String(length=50), nullable=True),
        sa.Column("source_trans_no", sa.String(length=100), nullable=True),
        sa.Column("transaction_type", sa.String(length=100), nullable=True),
        sa.Column("trans_no", sa.String(length=100), nullable=True),
        sa.Column("tag_sequence_number", sa.String(length=100), nullable=True),
        sa.Column("project_code", sa.String(length=100), nullable=True),
        sa.Column("row_hash", sa.String(length=64), nullable=False),
        sa.Column("source_file", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_chiffrage_cost_details_project_number", "chiffrage_cost_details", ["project_number"])
    op.create_index("ix_chiffrage_cost_details_dim_code", "chiffrage_cost_details", ["proj_dim_code"])
    op.create_index("ix_chiffrage_cost_details_row_hash", "chiffrage_cost_details", ["row_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_chiffrage_cost_details_row_hash", table_name="chiffrage_cost_details")
    op.drop_index("ix_chiffrage_cost_details_dim_code", table_name="chiffrage_cost_details")
    op.drop_index("ix_chiffrage_cost_details_project_number", table_name="chiffrage_cost_details")
    op.drop_table("chiffrage_cost_details")
