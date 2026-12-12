\"\"\"Chiffrage - budget EDE details table (additive).

Revision ID: 20261212_0010
Revises: 20261212_0009
Create Date: 2026-12-12
\"\"\"

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261212_0010"
down_revision = "20261212_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_budget_ede_details",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("project_no", sa.String(length=50), nullable=True),
        sa.Column("project_name", sa.String(length=255), nullable=True),
        sa.Column("project_dim_code", sa.String(length=60), nullable=True),
        sa.Column("project_dimension_name", sa.String(length=255), nullable=True),
        sa.Column("item_description", sa.String(length=500), nullable=True),
        sa.Column("quantity", sa.Numeric(16, 4), nullable=True),
        sa.Column("base_uom_code", sa.String(length=30), nullable=True),
        sa.Column("unit_price", sa.Numeric(16, 2), nullable=True),
        sa.Column("material_total", sa.Numeric(16, 2), nullable=True),
        sa.Column("row_hash", sa.String(length=64), nullable=False),
        sa.Column("source_file", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_chiffrage_budget_ede_details_project_no", "chiffrage_budget_ede_details", ["project_no"])
    op.create_index("ix_chiffrage_budget_ede_details_dim_code", "chiffrage_budget_ede_details", ["project_dim_code"])
    op.create_index("ix_chiffrage_budget_ede_details_row_hash", "chiffrage_budget_ede_details", ["row_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_chiffrage_budget_ede_details_row_hash", table_name="chiffrage_budget_ede_details")
    op.drop_index("ix_chiffrage_budget_ede_details_dim_code", table_name="chiffrage_budget_ede_details")
    op.drop_index("ix_chiffrage_budget_ede_details_project_no", table_name="chiffrage_budget_ede_details")
    op.drop_table("chiffrage_budget_ede_details")
