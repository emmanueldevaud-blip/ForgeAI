"""Chiffrage - project fields for PT list import (additive).

Revision ID: 20261212_0007
Revises: 20261211_0006
Create Date: 2026-12-12
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261212_0007"
down_revision = "20261211_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chiffrage_projects", sa.Column("location_number", sa.String(length=50), nullable=True))
    op.add_column("chiffrage_projects", sa.Column("project_category", sa.String(length=150), nullable=True))
    op.add_column("chiffrage_projects", sa.Column("seats_count", sa.Integer(), nullable=True))
    op.create_index("ix_chiffrage_projects_location_number", "chiffrage_projects", ["location_number"])


def downgrade() -> None:
    op.drop_index("ix_chiffrage_projects_location_number", table_name="chiffrage_projects")
    op.drop_column("chiffrage_projects", "seats_count")
    op.drop_column("chiffrage_projects", "project_category")
    op.drop_column("chiffrage_projects", "location_number")
