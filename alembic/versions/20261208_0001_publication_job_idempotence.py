"""Q8 idempotence publication jobs (additive, MySQL).

Ajoute une contrainte d'unicité logique pour les jobs community_publish actifs.
No-op hors MySQL (SQLite/tests).

Revision ID: 20261208_0001
Revises: 20261122_0001
Create Date: 2026-12-08
"""

from alembic import op
import sqlalchemy as sa

revision = "20261208_0001"
down_revision = "20261122_0001"
branch_labels = None
depends_on = None


def _is_mysql() -> bool:
    bind = op.get_bind()
    return bind.dialect.name == "mysql"


def upgrade() -> None:
    if not _is_mysql():
        return
    # Colonnes générées (MySQL 8.0+). Additif, non destructif.
    op.execute(
        """
        ALTER TABLE photo_jobs
        ADD COLUMN publication_id_ref BIGINT
          GENERATED ALWAYS AS (
            CAST(JSON_UNQUOTE(JSON_EXTRACT(payload_json, '$.publication_id')) AS UNSIGNED)
          ) STORED
        """
    )
    op.execute(
        """
        ALTER TABLE photo_jobs
        ADD COLUMN is_active TINYINT(1)
          GENERATED ALWAYS AS (
            CASE WHEN status IN ('pending', 'running') THEN 1 ELSE NULL END
          ) STORED
        """
    )
    # Index unique: MySQL autorise plusieurs NULL => seuls jobs actifs sont contraints.
    op.execute(
        """
        CREATE UNIQUE INDEX uq_photo_jobs_active_publication
        ON photo_jobs (type, publication_id_ref, is_active)
        """
    )


def downgrade() -> None:
    if not _is_mysql():
        return
    op.execute("DROP INDEX uq_photo_jobs_active_publication ON photo_jobs")
    op.execute("ALTER TABLE photo_jobs DROP COLUMN is_active")
    op.execute("ALTER TABLE photo_jobs DROP COLUMN publication_id_ref")
