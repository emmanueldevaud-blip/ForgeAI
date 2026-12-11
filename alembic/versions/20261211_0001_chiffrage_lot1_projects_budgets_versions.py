"""Chiffrage Lot 1 - projects, budgets, versions (additive).

Revision ID: 20261211_0001
Revises: 20261208_0002
Create Date: 2026-12-11
"""

from alembic import op
import sqlalchemy as sa

revision = "20261211_0001"
down_revision = "20261208_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chiffrage_projects",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("reference", sa.String(length=50), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("typology", sa.String(length=20), nullable=False),
        sa.Column("building_id", sa.Integer(), sa.ForeignKey("buildings.id", ondelete="SET NULL"), nullable=True),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="SET NULL"), nullable=True),
        sa.Column("location_country", sa.String(length=100), nullable=True),
        sa.Column("location_region", sa.String(length=100), nullable=True),
        sa.Column("location_city", sa.String(length=120), nullable=True),
        sa.Column("site_name", sa.String(length=255), nullable=True),
        sa.Column("reference_year", sa.Integer(), nullable=True),
        sa.Column("study_phase", sa.String(length=50), nullable=True),
        sa.Column("land_area_m2", sa.Numeric(12, 2), nullable=True),
        sa.Column("building_area_m2", sa.Numeric(12, 2), nullable=True),
        sa.Column("floor_area_m2", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default="EUR"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("reference", name="uq_chiffrage_projects_reference"),
    )
    op.create_index("ix_chiffrage_projects_reference", "chiffrage_projects", ["reference"])
    op.create_index("ix_chiffrage_projects_name", "chiffrage_projects", ["name"])
    op.create_index("ix_chiffrage_projects_typology", "chiffrage_projects", ["typology"])
    op.create_index("ix_chiffrage_projects_building_id", "chiffrage_projects", ["building_id"])
    op.create_index("ix_chiffrage_projects_site_id", "chiffrage_projects", ["site_id"])
    op.create_index("ix_chiffrage_projects_status", "chiffrage_projects", ["status"])

    op.create_table(
        "chiffrage_project_housing",
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("housing_units_count", sa.Integer(), nullable=True),
        sa.Column("total_habitable_area_m2", sa.Numeric(12, 2), nullable=True),
        sa.Column("buildings_count", sa.Integer(), nullable=True),
        sa.Column("housing_type", sa.String(length=50), nullable=True),
    )

    op.create_table(
        "chiffrage_project_worship",
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("seating_capacity", sa.Integer(), nullable=True),
        sa.Column("main_hall_area_m2", sa.Numeric(12, 2), nullable=True),
        sa.Column("annex_areas_m2", sa.Numeric(12, 2), nullable=True),
    )

    op.create_table(
        "chiffrage_budgets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("phase", sa.String(length=50), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_chiffrage_budgets_project_id", "chiffrage_budgets", ["project_id"])
    op.create_index("ix_chiffrage_budgets_status", "chiffrage_budgets", ["status"])

    op.create_table(
        "chiffrage_versions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("budget_id", sa.Integer(), sa.ForeignKey("chiffrage_budgets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("chiffrage_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=150), nullable=True),
        sa.Column("source_type", sa.String(length=30), nullable=False, server_default="manual"),
        sa.Column("import_batch_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("is_baseline", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("value_date", sa.Date(), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=True),
        sa.Column("total_excl_inflation", sa.Numeric(16, 2), nullable=True),
        sa.Column("total_inflation", sa.Numeric(16, 2), nullable=True),
        sa.Column("total_incl_inflation", sa.Numeric(16, 2), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("validated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("budget_id", "version_number", name="uq_chiffrage_versions_budget_number"),
    )
    op.create_index("ix_chiffrage_versions_budget_id", "chiffrage_versions", ["budget_id"])
    op.create_index("ix_chiffrage_versions_project_id", "chiffrage_versions", ["project_id"])
    op.create_index("ix_chiffrage_versions_project_baseline", "chiffrage_versions", ["project_id", "is_baseline"])


def downgrade() -> None:
    op.drop_index("ix_chiffrage_versions_project_baseline", table_name="chiffrage_versions")
    op.drop_index("ix_chiffrage_versions_project_id", table_name="chiffrage_versions")
    op.drop_index("ix_chiffrage_versions_budget_id", table_name="chiffrage_versions")
    op.drop_table("chiffrage_versions")
    op.drop_index("ix_chiffrage_budgets_status", table_name="chiffrage_budgets")
    op.drop_index("ix_chiffrage_budgets_project_id", table_name="chiffrage_budgets")
    op.drop_table("chiffrage_budgets")
    op.drop_table("chiffrage_project_worship")
    op.drop_table("chiffrage_project_housing")
    op.drop_index("ix_chiffrage_projects_status", table_name="chiffrage_projects")
    op.drop_index("ix_chiffrage_projects_site_id", table_name="chiffrage_projects")
    op.drop_index("ix_chiffrage_projects_building_id", table_name="chiffrage_projects")
    op.drop_index("ix_chiffrage_projects_typology", table_name="chiffrage_projects")
    op.drop_index("ix_chiffrage_projects_name", table_name="chiffrage_projects")
    op.drop_index("ix_chiffrage_projects_reference", table_name="chiffrage_projects")
    op.drop_table("chiffrage_projects")
