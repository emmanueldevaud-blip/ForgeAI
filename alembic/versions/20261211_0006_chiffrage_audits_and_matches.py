"""Chiffrage Lot 7-8 - correction audits and reference matches (additive).

Revision ID: 20261211_0006
Revises: 20261211_0005
Create Date: 2026-12-11
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261211_0006"
down_revision = "20261211_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_import_correction_audits",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("chiffrage_import_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("staged_row_id", sa.Integer(), sa.ForeignKey("chiffrage_import_staged_rows.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("author_username", sa.String(length=150), nullable=True),
        sa.Column("anomaly_code", sa.String(length=80), nullable=True),
        sa.Column("field_name", sa.String(length=80), nullable=False, server_default="imported_value"),
        sa.Column("original_value", sa.Text(), nullable=True),
        sa.Column("corrected_value", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("source_row_number", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_chiffrage_import_correction_audits_batch_id", "chiffrage_import_correction_audits", ["batch_id"])
    op.create_index("ix_chiffrage_import_correction_audits_staged_row_id", "chiffrage_import_correction_audits", ["staged_row_id"])
    op.create_index("ix_chiffrage_import_correction_audits_author_id", "chiffrage_import_correction_audits", ["author_id"])

    op.create_table(
        "chiffrage_reference_matches",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_id", sa.Integer(), sa.ForeignKey("chiffrage_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("line_id", sa.Integer(), sa.ForeignKey("chiffrage_lines.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ref_type", sa.String(length=20), nullable=False),
        sa.Column("ref_id", sa.Integer(), nullable=False),
        sa.Column("ref_code", sa.String(length=80), nullable=True),
        sa.Column("ref_label", sa.String(length=255), nullable=True),
        sa.Column("confidence", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="proposed"),
        sa.Column("proposed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("confirmed_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reverted_by_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reverted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    )
    op.create_index("ix_chiffrage_reference_matches_project_id", "chiffrage_reference_matches", ["project_id"])
    op.create_index("ix_chiffrage_reference_matches_version_id", "chiffrage_reference_matches", ["version_id"])
    op.create_index("ix_chiffrage_reference_matches_line_id", "chiffrage_reference_matches", ["line_id"])
    op.create_index("ix_chiffrage_reference_matches_ref_id", "chiffrage_reference_matches", ["ref_id"])
    op.create_index("ix_chiffrage_ref_match_version_line", "chiffrage_reference_matches", ["version_id", "line_id"])


def downgrade() -> None:
    op.drop_index("ix_chiffrage_ref_match_version_line", table_name="chiffrage_reference_matches")
    op.drop_index("ix_chiffrage_reference_matches_ref_id", table_name="chiffrage_reference_matches")
    op.drop_index("ix_chiffrage_reference_matches_line_id", table_name="chiffrage_reference_matches")
    op.drop_index("ix_chiffrage_reference_matches_version_id", table_name="chiffrage_reference_matches")
    op.drop_index("ix_chiffrage_reference_matches_project_id", table_name="chiffrage_reference_matches")
    op.drop_table("chiffrage_reference_matches")
    op.drop_index("ix_chiffrage_import_correction_audits_author_id", table_name="chiffrage_import_correction_audits")
    op.drop_index("ix_chiffrage_import_correction_audits_staged_row_id", table_name="chiffrage_import_correction_audits")
    op.drop_index("ix_chiffrage_import_correction_audits_batch_id", table_name="chiffrage_import_correction_audits")
    op.drop_table("chiffrage_import_correction_audits")
