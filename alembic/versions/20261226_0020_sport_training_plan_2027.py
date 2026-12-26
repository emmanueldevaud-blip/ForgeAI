"""sport training plan 2027 (goals season + plan/adaptation)

Revision ID: 20261226_0020
Revises: 20261220_0019
Create Date: 2026-12-26
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20261226_0020"
down_revision = "20261220_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- SportGoal: saison 2027 / trail ---
    with op.batch_alter_table("sport_goals") as batch:
        batch.add_column(sa.Column("priority", sa.String(length=2), nullable=True))
        batch.add_column(sa.Column("race_type", sa.String(length=30), nullable=True))
        batch.add_column(sa.Column("distance_km", sa.Float(), nullable=True))
        batch.add_column(sa.Column("elevation_gain_m", sa.Float(), nullable=True))
        batch.add_column(sa.Column("elevation_loss_m", sa.Float(), nullable=True))
        batch.add_column(sa.Column("target_duration_seconds", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("objective_kind", sa.String(length=30), nullable=True))
        batch.add_column(sa.Column("season_year", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.text("0")))
        batch.create_index("ix_sport_goals_priority", ["priority"])
        batch.create_index("ix_sport_goals_season_year", ["season_year"])

    op.create_table(
        "sport_training_plans",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("athlete_id", sa.Integer(), sa.ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False, server_default="Plan saison"),
        sa.Column("season_year", sa.Integer(), nullable=False, server_default="2027"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("availability_json", sa.JSON(), nullable=False),
        sa.Column("focus_json", sa.JSON(), nullable=False),
        sa.Column("goal_ids_json", sa.JSON(), nullable=False),
        sa.Column("generated_from_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4", mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_sport_training_plans_athlete_id", "sport_training_plans", ["athlete_id"])
    op.create_index("ix_sport_training_plans_season_year", "sport_training_plans", ["season_year"])
    op.create_index("ix_sport_training_plans_status", "sport_training_plans", ["status"])
    op.create_index("ix_sport_training_plans_athlete_season", "sport_training_plans", ["athlete_id", "season_year"])

    op.create_table(
        "sport_training_cycles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("sport_training_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("objective_goal_id", sa.Integer(), sa.ForeignKey("sport_goals.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("cycle_type", sa.String(length=30), nullable=False, server_default="meso"),
        sa.Column("phase", sa.String(length=40), nullable=False, server_default="development"),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("focus_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4", mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_sport_training_cycles_plan_id", "sport_training_cycles", ["plan_id"])
    op.create_index("ix_sport_training_cycles_objective_goal_id", "sport_training_cycles", ["objective_goal_id"])
    op.create_index("ix_sport_training_cycles_plan_dates", "sport_training_cycles", ["plan_id", "start_date"])

    op.create_table(
        "sport_training_weeks",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("sport_training_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cycle_id", sa.Integer(), sa.ForeignKey("sport_training_cycles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("week_end", sa.Date(), nullable=False),
        sa.Column("phase", sa.String(length=40), nullable=False, server_default="development"),
        sa.Column("target_hours", sa.Float(), nullable=True),
        sa.Column("target_km", sa.Float(), nullable=True),
        sa.Column("target_dplus_m", sa.Float(), nullable=True),
        sa.Column("target_sessions_run", sa.Integer(), nullable=True),
        sa.Column("target_sessions_strength", sa.Integer(), nullable=True),
        sa.Column("load_target", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="planned"),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("summary_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4", mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_sport_training_weeks_plan_id", "sport_training_weeks", ["plan_id"])
    op.create_index("ix_sport_training_weeks_cycle_id", "sport_training_weeks", ["cycle_id"])
    op.create_index("ix_sport_training_weeks_week_start", "sport_training_weeks", ["week_start"])
    op.create_index("ix_sport_training_weeks_plan_start", "sport_training_weeks", ["plan_id", "week_start"])
    op.create_index("uq_sport_training_week_plan_start", "sport_training_weeks", ["plan_id", "week_start"], unique=True)

    op.create_table(
        "sport_training_sessions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("sport_training_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("week_id", sa.Integer(), sa.ForeignKey("sport_training_weeks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("planned_date", sa.Date(), nullable=False),
        sa.Column("sport_type", sa.String(length=30), nullable=False, server_default="run"),
        sa.Column("session_type", sa.String(length=40), nullable=False, server_default="ef"),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("duration_min", sa.Integer(), nullable=True),
        sa.Column("distance_km", sa.Float(), nullable=True),
        sa.Column("dplus_m", sa.Integer(), nullable=True),
        sa.Column("intensity_target", sa.String(length=120), nullable=True),
        sa.Column("hr_zone_target", sa.String(length=60), nullable=True),
        sa.Column("structure_json", sa.JSON(), nullable=False),
        sa.Column("nutrition_notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="planned"),
        sa.Column("locked", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("actual_activity_id", sa.Integer(), sa.ForeignKey("sport_activities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actual_metrics_json", sa.JSON(), nullable=False),
        sa.Column("coach_notes", sa.Text(), nullable=True),
        sa.Column("last_adapted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4", mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_sport_training_sessions_plan_id", "sport_training_sessions", ["plan_id"])
    op.create_index("ix_sport_training_sessions_week_id", "sport_training_sessions", ["week_id"])
    op.create_index("ix_sport_training_sessions_planned_date", "sport_training_sessions", ["planned_date"])
    op.create_index("ix_sport_training_sessions_status", "sport_training_sessions", ["status"])
    op.create_index("ix_sport_training_sessions_plan_date", "sport_training_sessions", ["plan_id", "planned_date"])
    op.create_index("ix_sport_training_sessions_week_date", "sport_training_sessions", ["week_id", "planned_date"])
    op.create_index("ix_sport_training_sessions_actual", "sport_training_sessions", ["actual_activity_id"])

    op.create_table(
        "sport_plan_adaptations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("plan_id", sa.Integer(), sa.ForeignKey("sport_training_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("week_id", sa.Integer(), sa.ForeignKey("sport_training_weeks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("sport_training_sessions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("trigger_type", sa.String(length=60), nullable=False),
        sa.Column("trigger_source", sa.String(length=40), nullable=False, server_default="system"),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("before_json", sa.JSON(), nullable=False),
        sa.Column("after_json", sa.JSON(), nullable=False),
        sa.Column("data_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4", mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_sport_plan_adaptations_plan_id", "sport_plan_adaptations", ["plan_id"])
    op.create_index("ix_sport_plan_adaptations_week_id", "sport_plan_adaptations", ["week_id"])
    op.create_index("ix_sport_plan_adaptations_session_id", "sport_plan_adaptations", ["session_id"])
    op.create_index("ix_sport_plan_adaptations_trigger_type", "sport_plan_adaptations", ["trigger_type"])
    op.create_index("ix_sport_plan_adaptations_plan_created", "sport_plan_adaptations", ["plan_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_sport_plan_adaptations_plan_created", table_name="sport_plan_adaptations")
    op.drop_index("ix_sport_plan_adaptations_trigger_type", table_name="sport_plan_adaptations")
    op.drop_index("ix_sport_plan_adaptations_session_id", table_name="sport_plan_adaptations")
    op.drop_index("ix_sport_plan_adaptations_week_id", table_name="sport_plan_adaptations")
    op.drop_index("ix_sport_plan_adaptations_plan_id", table_name="sport_plan_adaptations")
    op.drop_table("sport_plan_adaptations")

    op.drop_index("ix_sport_training_sessions_actual", table_name="sport_training_sessions")
    op.drop_index("ix_sport_training_sessions_week_date", table_name="sport_training_sessions")
    op.drop_index("ix_sport_training_sessions_plan_date", table_name="sport_training_sessions")
    op.drop_index("ix_sport_training_sessions_status", table_name="sport_training_sessions")
    op.drop_index("ix_sport_training_sessions_planned_date", table_name="sport_training_sessions")
    op.drop_index("ix_sport_training_sessions_week_id", table_name="sport_training_sessions")
    op.drop_index("ix_sport_training_sessions_plan_id", table_name="sport_training_sessions")
    op.drop_table("sport_training_sessions")

    op.drop_index("uq_sport_training_week_plan_start", table_name="sport_training_weeks")
    op.drop_index("ix_sport_training_weeks_plan_start", table_name="sport_training_weeks")
    op.drop_index("ix_sport_training_weeks_week_start", table_name="sport_training_weeks")
    op.drop_index("ix_sport_training_weeks_cycle_id", table_name="sport_training_weeks")
    op.drop_index("ix_sport_training_weeks_plan_id", table_name="sport_training_weeks")
    op.drop_table("sport_training_weeks")

    op.drop_index("ix_sport_training_cycles_plan_dates", table_name="sport_training_cycles")
    op.drop_index("ix_sport_training_cycles_objective_goal_id", table_name="sport_training_cycles")
    op.drop_index("ix_sport_training_cycles_plan_id", table_name="sport_training_cycles")
    op.drop_table("sport_training_cycles")

    op.drop_index("ix_sport_training_plans_athlete_season", table_name="sport_training_plans")
    op.drop_index("ix_sport_training_plans_status", table_name="sport_training_plans")
    op.drop_index("ix_sport_training_plans_season_year", table_name="sport_training_plans")
    op.drop_index("ix_sport_training_plans_athlete_id", table_name="sport_training_plans")
    op.drop_table("sport_training_plans")

    with op.batch_alter_table("sport_goals") as batch:
        batch.drop_index("ix_sport_goals_season_year")
        batch.drop_index("ix_sport_goals_priority")
        batch.drop_column("is_locked")
        batch.drop_column("season_year")
        batch.drop_column("objective_kind")
        batch.drop_column("target_duration_seconds")
        batch.drop_column("elevation_loss_m")
        batch.drop_column("elevation_gain_m")
        batch.drop_column("distance_km")
        batch.drop_column("race_type")
        batch.drop_column("priority")
