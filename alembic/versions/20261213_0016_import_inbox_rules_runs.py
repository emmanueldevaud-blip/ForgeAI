"""Generic inbox import rules and runs (additive).

Revision ID: 20261213_0016
Revises: 20261213_0015
Create Date: 2026-12-14
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261213_0016"
down_revision = "20261213_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_inbox_rules",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("module", sa.String(length=50), nullable=False),
        sa.Column("path_pattern", sa.String(length=255), nullable=False),
        sa.Column("handler_key", sa.String(length=100), nullable=False),
        sa.Column("options_json", sa.JSON(), nullable=True),
        sa.Column("archive_processed", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("last_run_at", sa.DateTime(), nullable=True),
        sa.Column("last_status", sa.String(length=30), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_import_inbox_rules_module", "import_inbox_rules", ["module"])
    op.create_index("ix_import_inbox_rules_handler_key", "import_inbox_rules", ["handler_key"])

    op.create_table(
        "import_inbox_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("rule_id", sa.Integer(), sa.ForeignKey("import_inbox_rules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("handler_key", sa.String(length=100), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=True),
        sa.Column("file_mtime", sa.DateTime(), nullable=True),
        sa.Column("file_hash", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_import_inbox_runs_rule_id", "import_inbox_runs", ["rule_id"])
    op.create_index("ix_import_inbox_runs_handler_key", "import_inbox_runs", ["handler_key"])
    op.create_index("ix_import_inbox_runs_file_hash", "import_inbox_runs", ["file_hash"])
    op.create_index("ix_import_inbox_runs_status", "import_inbox_runs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_import_inbox_runs_status", table_name="import_inbox_runs")
    op.drop_index("ix_import_inbox_runs_file_hash", table_name="import_inbox_runs")
    op.drop_index("ix_import_inbox_runs_handler_key", table_name="import_inbox_runs")
    op.drop_index("ix_import_inbox_runs_rule_id", table_name="import_inbox_runs")
    op.drop_table("import_inbox_runs")
    op.drop_index("ix_import_inbox_rules_handler_key", table_name="import_inbox_rules")
    op.drop_index("ix_import_inbox_rules_module", table_name="import_inbox_rules")
    op.drop_table("import_inbox_rules")
