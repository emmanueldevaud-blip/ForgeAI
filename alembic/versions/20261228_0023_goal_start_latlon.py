"""Add start_lat/start_lon to sport_goals.

Revision ID: 20261228_0023
Revises: 20261228_0022
Create Date: 2026-12-28
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261228_0023"
down_revision: Union[str, Sequence[str], None] = "20261228_0022"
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
    _add_column_if_missing("sport_goals", sa.Column("start_lat", sa.Float(), nullable=True))
    _add_column_if_missing("sport_goals", sa.Column("start_lon", sa.Float(), nullable=True))


def downgrade() -> None:
    cols = _existing_columns("sport_goals")
    with op.batch_alter_table("sport_goals") as batch_op:
        if "start_lon" in cols:
            batch_op.drop_column("start_lon")
        if "start_lat" in cols:
            batch_op.drop_column("start_lat")
