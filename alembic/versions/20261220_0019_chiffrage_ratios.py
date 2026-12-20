"""chiffrage ratios

Revision ID: 20261220_0019
Revises: 20261217_0018
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20261220_0019"
down_revision = "20261217_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_ratios",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("rate_label", sa.String(length=255), nullable=True),
        sa.Column("group_code", sa.String(length=80), nullable=True),
        sa.Column("group_label", sa.String(length=255), nullable=True),
        sa.Column("unit_code", sa.String(length=30), nullable=True),
        sa.Column("hours_per_unit", sa.Numeric(16, 6), nullable=True),
        sa.Column("total_pu", sa.Numeric(16, 4), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("source_file", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_chiffrage_ratios_code", "chiffrage_ratios", ["code"], unique=False)
    op.create_index("ix_chiffrage_ratios_group_code", "chiffrage_ratios", ["group_code"], unique=False)

    op.create_table(
        "chiffrage_ratio_lines",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("ratio_id", sa.Integer(), sa.ForeignKey("chiffrage_ratios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("line_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("article_name", sa.String(length=500), nullable=True),
        sa.Column("quantity", sa.Numeric(16, 6), nullable=True),
        sa.Column("unit_code", sa.String(length=30), nullable=True),
        sa.Column("unit_price", sa.Numeric(16, 4), nullable=True),
        sa.Column("line_total", sa.Numeric(16, 4), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("matched_catalogue_code_std", sa.String(length=120), nullable=True),
        sa.Column("matched_catalogue_code_hub", sa.String(length=120), nullable=True),
        sa.Column("matched_catalogue_label", sa.String(length=500), nullable=True),
        sa.Column("match_score", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_chiffrage_ratio_lines_ratio_id", "chiffrage_ratio_lines", ["ratio_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_chiffrage_ratio_lines_ratio_id", table_name="chiffrage_ratio_lines")
    op.drop_table("chiffrage_ratio_lines")
    op.drop_index("ix_chiffrage_ratios_group_code", table_name="chiffrage_ratios")
    op.drop_index("ix_chiffrage_ratios_code", table_name="chiffrage_ratios")
    op.drop_table("chiffrage_ratios")
