"""Add arrival coords and start/end elevation to sport_goals and roadbooks.

Revision ID: 20261229_0024
Revises: 20261228_0023
Create Date: 2026-12-29
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261229_0024"
down_revision: Union[str, Sequence[str], None] = "20261228_0023"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _existing_columns(table: str) -> set[str]:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if not insp.has_table(table):
        return set()
    return {c["name"] for c in insp.get_columns(table)}


def _add_column_if_missing(table: str, column: sa.Column) -> None:
    if column.name in _existing_columns(table):
        return
    with op.batch_alter_table(table) as batch_op:
        batch_op.add_column(column)


def upgrade() -> None:
    for table in ("sport_goals", "roadbooks"):
        _add_column_if_missing(table, sa.Column("end_lat", sa.Float(), nullable=True))
        _add_column_if_missing(table, sa.Column("end_lon", sa.Float(), nullable=True))
        _add_column_if_missing(table, sa.Column("start_elevation_m", sa.Float(), nullable=True))
        _add_column_if_missing(table, sa.Column("end_elevation_m", sa.Float(), nullable=True))


def downgrade() -> None:
    for table in ("sport_goals", "roadbooks"):
        cols = _existing_columns(table)
        with op.batch_alter_table(table) as batch_op:
            for name in ("end_elevation_m", "start_elevation_m", "end_lon", "end_lat"):
                if name in cols:
                    batch_op.drop_column(name)
