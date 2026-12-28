"""strategy module additive fields (roadbook/strategy/checkpoint/segment/nutrition)

Revision ID: 20261227_0021
Revises: 20261226_0020
Create Date: 2026-12-27

Additive-only migration for Strategy module (Lot B1).
- No table/column drops of existing schema.
- No data deletion.
- DateTime columns use timezone=True in ORM; convention is UTC storage.
  Existing DB values are not rewritten. Application/service layer must
  normalize to UTC on write and convert on read/display.

Downgrade removes only columns/indexes added by this migration.
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20261227_0021"
down_revision = "20261226_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- roadbooks ---
    with op.batch_alter_table("roadbooks") as batch:
        batch.add_column(sa.Column("altitude_min_m", sa.Float(), nullable=True))
        batch.add_column(sa.Column("altitude_max_m", sa.Float(), nullable=True))
        batch.add_column(sa.Column("time_limit_min", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("arrival_deadline_at", sa.DateTime(timezone=True), nullable=True))  # UTC
        batch.add_column(sa.Column("start_location", sa.String(length=200), nullable=True))
        batch.add_column(sa.Column("finish_location", sa.String(length=200), nullable=True))
        batch.add_column(sa.Column("status", sa.String(length=30), nullable=False, server_default="draft"))
        batch.add_column(sa.Column("reference_source", sa.String(length=50), nullable=True))
        batch.add_column(sa.Column("calculation_notes", sa.Text(), nullable=True))

    # --- checkpoints ---
    with op.batch_alter_table("checkpoints") as batch:
        batch.add_column(sa.Column("barrier_time_at", sa.DateTime(timezone=True), nullable=True))  # UTC
        batch.add_column(sa.Column("barrier_time_min_from_start", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("target_passage_at", sa.DateTime(timezone=True), nullable=True))  # UTC
        batch.add_column(sa.Column("estimated_passage_at", sa.DateTime(timezone=True), nullable=True))  # UTC
        batch.add_column(sa.Column("cum_time_min", sa.Float(), nullable=True))
        batch.add_column(sa.Column("stop_duration_min", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("notes", sa.Text(), nullable=True))

    # --- segments ---
    with op.batch_alter_table("segments") as batch:
        batch.add_column(sa.Column("name", sa.String(length=200), nullable=True))
        batch.add_column(sa.Column("ord_idx", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("altitude_start_m", sa.Float(), nullable=True))
        batch.add_column(sa.Column("altitude_end_m", sa.Float(), nullable=True))
        batch.add_column(sa.Column("terrain_type", sa.String(length=50), nullable=True))
        batch.add_column(sa.Column("difficulty", sa.String(length=30), nullable=True))
        batch.add_column(sa.Column("movement_mode", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("intensity", sa.String(length=30), nullable=True))
        batch.add_column(sa.Column("fatigue_score", sa.Float(), nullable=True))
        batch.add_column(sa.Column("night_factor_applied", sa.Float(), nullable=True))
        batch.add_column(sa.Column("notes", sa.Text(), nullable=True))
        batch.create_index("ix_segments_roadbook_ord_idx", ["roadbook_id", "ord_idx"])

    # --- nutrition_products ---
    with op.batch_alter_table("nutrition_products") as batch:
        batch.add_column(sa.Column("unit_label", sa.String(length=30), nullable=True))
        batch.add_column(sa.Column("is_reference_excel", sa.Boolean(), nullable=False, server_default=sa.text("0")))

    # --- nutrition_segments ---
    with op.batch_alter_table("nutrition_segments") as batch:
        batch.add_column(sa.Column("checkpoint_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("target_carbs_g_per_h", sa.Float(), nullable=True))
        batch.add_column(sa.Column("target_water_ml_per_h", sa.Float(), nullable=True))
        batch.add_column(sa.Column("target_sodium_mg_per_h", sa.Float(), nullable=True))
        batch.add_column(sa.Column("actual_plan_json", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("alerts_json", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("is_excel_reference", sa.Boolean(), nullable=False, server_default=sa.text("0")))
        batch.add_column(sa.Column("nutrition_unit_warning", sa.Text(), nullable=True))
        batch.create_foreign_key(
            "fk_nutrition_segments_checkpoint_id",
            "checkpoints",
            ["checkpoint_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_nutrition_segments_checkpoint_id", ["checkpoint_id"])

    # --- race_strategies ---
    with op.batch_alter_table("race_strategies") as batch:
        batch.add_column(sa.Column("scenario_type", sa.String(length=20), nullable=False, server_default="custom"))
        batch.add_column(sa.Column("is_selected", sa.Boolean(), nullable=False, server_default=sa.text("0")))
        batch.add_column(sa.Column("pace_multiplier", sa.Float(), nullable=True))
        batch.add_column(sa.Column("fatigue_base_pct_per_hour", sa.Float(), nullable=True))
        batch.add_column(sa.Column("fatigue_dplus_pct_per_1000m", sa.Float(), nullable=True))
        batch.add_column(sa.Column("night_slowdown_pct", sa.Float(), nullable=True))
        batch.add_column(sa.Column("walk_grade_up_pct_threshold", sa.Float(), nullable=True))
        batch.add_column(sa.Column("walk_speed_kmh", sa.Float(), nullable=True))
        batch.add_column(sa.Column("stop_multiplier", sa.Float(), nullable=True))
        batch.add_column(sa.Column("target_finish_min", sa.Float(), nullable=True))
        batch.add_column(sa.Column("parameters_json", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("result_summary_json", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True))  # UTC
        batch.create_index("ix_race_strategies_roadbook_scenario_type", ["roadbook_id", "scenario_type"])
        batch.create_index("ix_race_strategies_roadbook_is_selected", ["roadbook_id", "is_selected"])

    # Data-safe mapping for existing strategies (no blind 'equilibre').
    # Only map when the existing name clearly indicates a known scenario.
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            UPDATE race_strategies
            SET scenario_type = CASE
                WHEN LOWER(nom) LIKE '%prudent%' THEN 'prudent'
                WHEN LOWER(nom) LIKE '%ambitieu%' OR LOWER(nom) LIKE '%ambitieus%' THEN 'ambitieux'
                WHEN LOWER(nom) LIKE '%equilibr%' OR LOWER(nom) LIKE '%équilibr%' THEN 'equilibre'
                ELSE 'custom'
            END
            """
        )
    )


def downgrade() -> None:
    with op.batch_alter_table("race_strategies") as batch:
        batch.drop_index("ix_race_strategies_roadbook_is_selected")
        batch.drop_index("ix_race_strategies_roadbook_scenario_type")
        batch.drop_column("computed_at")
        batch.drop_column("result_summary_json")
        batch.drop_column("parameters_json")
        batch.drop_column("target_finish_min")
        batch.drop_column("stop_multiplier")
        batch.drop_column("walk_speed_kmh")
        batch.drop_column("walk_grade_up_pct_threshold")
        batch.drop_column("night_slowdown_pct")
        batch.drop_column("fatigue_dplus_pct_per_1000m")
        batch.drop_column("fatigue_base_pct_per_hour")
        batch.drop_column("pace_multiplier")
        batch.drop_column("is_selected")
        batch.drop_column("scenario_type")

    with op.batch_alter_table("nutrition_segments") as batch:
        # MySQL requires dropping FK before dropping the index it relies on.
        batch.drop_constraint("fk_nutrition_segments_checkpoint_id", type_="foreignkey")
        batch.drop_index("ix_nutrition_segments_checkpoint_id")
        batch.drop_column("nutrition_unit_warning")
        batch.drop_column("is_excel_reference")
        batch.drop_column("alerts_json")
        batch.drop_column("actual_plan_json")
        batch.drop_column("target_sodium_mg_per_h")
        batch.drop_column("target_water_ml_per_h")
        batch.drop_column("target_carbs_g_per_h")
        batch.drop_column("checkpoint_id")

    with op.batch_alter_table("nutrition_products") as batch:
        batch.drop_column("is_reference_excel")
        batch.drop_column("unit_label")

    with op.batch_alter_table("segments") as batch:
        batch.drop_index("ix_segments_roadbook_ord_idx")
        batch.drop_column("notes")
        batch.drop_column("night_factor_applied")
        batch.drop_column("fatigue_score")
        batch.drop_column("intensity")
        batch.drop_column("movement_mode")
        batch.drop_column("difficulty")
        batch.drop_column("terrain_type")
        batch.drop_column("altitude_end_m")
        batch.drop_column("altitude_start_m")
        batch.drop_column("ord_idx")
        batch.drop_column("name")

    with op.batch_alter_table("checkpoints") as batch:
        batch.drop_column("notes")
        batch.drop_column("stop_duration_min")
        batch.drop_column("cum_time_min")
        batch.drop_column("estimated_passage_at")
        batch.drop_column("target_passage_at")
        batch.drop_column("barrier_time_min_from_start")
        batch.drop_column("barrier_time_at")

    with op.batch_alter_table("roadbooks") as batch:
        batch.drop_column("calculation_notes")
        batch.drop_column("reference_source")
        batch.drop_column("status")
        batch.drop_column("finish_location")
        batch.drop_column("start_location")
        batch.drop_column("arrival_deadline_at")
        batch.drop_column("time_limit_min")
        batch.drop_column("altitude_max_m")
        batch.drop_column("altitude_min_m")
