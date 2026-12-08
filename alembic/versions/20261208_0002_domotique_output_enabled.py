"""Add enabled flag to domotique outputs (additive, MySQL).

Allows hiding unused physical outputs from the UI while keeping them in config.

Revision ID: 20261208_0002
Revises: 20261208_0001
Create Date: 2026-12-08
"""

from alembic import op

revision = "20261208_0002"
down_revision = "20261208_0001"
branch_labels = None
depends_on = None


def _is_mysql() -> bool:
    bind = op.get_bind()
    return bind.dialect.name == "mysql"


def upgrade() -> None:
    if not _is_mysql():
        return
    op.execute(
        """
        ALTER TABLE domotique_outputs
        ADD COLUMN enabled TINYINT(1) NOT NULL DEFAULT 1
        """
    )
    # Masque par dǸfaut les sorties "autre" / inutilisǸes existantes.
    op.execute(
        """
        UPDATE domotique_outputs
        SET enabled = 0
        WHERE role = 'other' OR name LIKE 'Sortie inutilis%'
        """
    )


def downgrade() -> None:
    if not _is_mysql():
        return
    op.execute("ALTER TABLE domotique_outputs DROP COLUMN enabled")
