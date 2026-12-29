from datetime import date, datetime
from enum import Enum as PyEnum
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, Float, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class SportAthlete(Base):
    __tablename__ = "sport_athletes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), unique=True, nullable=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    activities: Mapped[list["SportActivity"]] = relationship("SportActivity", back_populates="athlete", cascade="all, delete-orphan")
    goals: Mapped[list["SportGoal"]] = relationship("SportGoal", back_populates="athlete", cascade="all, delete-orphan")
    parametres_course: Mapped["ParametresCourse"] = relationship("ParametresCourse", back_populates="athlete", uselist=False, cascade="all, delete-orphan")
    nutrition_products: Mapped[list["NutritionProduct"]] = relationship("NutritionProduct", back_populates="athlete", cascade="all, delete-orphan")
    roadbooks: Mapped[list["Roadbook"]] = relationship("Roadbook", back_populates="athlete", cascade="all, delete-orphan")
    community_manager_strategy: Mapped["CommunityManagerStrategy"] = relationship(
        "CommunityManagerStrategy",
        back_populates="athlete",
        cascade="all, delete-orphan",
        uselist=False,
    )
    story_drafts: Mapped[list["StoryDraft"]] = relationship("StoryDraft", back_populates="athlete", cascade="all, delete-orphan", order_by="StoryDraft.created_at.desc()")


class SportActivity(Base):
    __tablename__ = "sport_activities"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)
    sport_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    activity_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    elevation_gain_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    elevation_loss_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_speed_m_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_pace_sec_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_heart_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_heart_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_cadence: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_power_w: Mapped[float | None] = mapped_column(Float, nullable=True)
    calories: Mapped[float | None] = mapped_column(Float, nullable=True)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False, default="manual", index=True)
    source_file_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    athlete: Mapped[SportAthlete] = relationship("SportAthlete", back_populates="activities")
    track_points: Mapped[list["SportTrackPoint"]] = relationship("SportTrackPoint", back_populates="activity", cascade="all, delete-orphan", order_by="SportTrackPoint.sequence")

    __table_args__ = (
        Index("ix_sport_activities_athlete_started", "athlete_id", "started_at"),
        Index("ix_sport_activities_athlete_sport_started", "athlete_id", "sport_type", "started_at"),
        Index("uq_sport_activity_source_external", "athlete_id", "source_type", "external_id", unique=True),
    )


class SportTrackPoint(Base):
    __tablename__ = "sport_track_points"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("sport_activities.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    elevation_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed_m_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    heart_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    cadence: Mapped[float | None] = mapped_column(Float, nullable=True)
    power_w: Mapped[float | None] = mapped_column(Float, nullable=True)
    temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    activity: Mapped[SportActivity] = relationship("SportActivity", back_populates="track_points")


class SportActivityAnalysis(Base):
    __tablename__ = "sport_activity_analyses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("sport_activities.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    analysis_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="calculated")
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ai_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    ai_analysis_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    ai_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ai_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ai_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    activity: Mapped[SportActivity] = relationship("SportActivity")


class SportCoachConversation(Base):
    """LEGACY — conversation de l'ancien « Coach Sport » (chat supprimé).

    Conservé pour ne pas détruire les tables existantes ; plus aucune API ni
    service ne l'utilise. L'Agent Sport (``app.services.sport_agent``) passe
    par ``sport_agent_executions`` et n'écrit jamais ici.
    """

    __tablename__ = "sport_coach_conversations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    messages: Mapped[list["SportCoachMessage"]] = relationship(
        "SportCoachMessage", back_populates="conversation", cascade="all, delete-orphan", order_by="SportCoachMessage.created_at"
    )


class SportCoachMessage(Base):
    """LEGACY — messages de l'ancien « Coach Sport ». Voir SportCoachConversation."""

    __tablename__ = "sport_coach_messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("sport_coach_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sources_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    conversation: Mapped[SportCoachConversation] = relationship("SportCoachConversation", back_populates="messages")


class SportAthleteObservation(Base):
    __tablename__ = "sport_athlete_observations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_id: Mapped[int | None] = mapped_column(ForeignKey("sport_activities.id", ondelete="SET NULL"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False, default="observed")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="calculated", index=True)
    sources_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SportGoal(Base):
    __tablename__ = "sport_goals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    goal_type: Mapped[str] = mapped_column(String(50), nullable=False)
    target_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(30), nullable=True)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False, index=True)
    # Saison 2027 / coaching trail
    priority: Mapped[str | None] = mapped_column(String(2), nullable=True, index=True)  # A/B/C
    race_type: Mapped[str | None] = mapped_column(String(30), nullable=True)  # trail/ultra/road/other
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    elevation_gain_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    elevation_loss_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    objective_kind: Mapped[str | None] = mapped_column(String(30), nullable=True)  # performance/preparation
    season_year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    start_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    start_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    start_elevation_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_elevation_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    athlete: Mapped[SportAthlete] = relationship("SportAthlete", back_populates="goals")


# ---------------------------------------------------------------------------
# --- Models roadbook / race planning (ForgeAI Sport 2027)
# ---------------------------------------------------------------------------


class SlopeCategory(PyEnum):
    PLAT = "plat"
    MONT_0_3 = "0-3"
    MONT_3_5 = "3-5"
    MONT_5_9 = "5-9"
    MONT_9_PLUS = "9+"
    DESCENTE_0_3 = "descente 0-3"
    DESCENTE_3_5 = "descente 3-5"
    DESCENTE_5_PLUS = "descente 5+"


class ParametresCourse(Base):
    """Paramètres personnels de course : allures selon la pente et valeurs complémentaires."""

    __tablename__ = "parametres_course"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(
        ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Allures en min/km par catégorie de pente (positive)
    plat_allure_min_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    plat_allure_max_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Montée par tranches
    mont_0_3_allure_min_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    mont_0_3_allure_max_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    mont_3_5_allure_min_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    mont_3_5_allure_max_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    mont_5_9_allure_min_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    mont_5_9_allure_max_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    mont_9_plus_allure_min_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    mont_9_plus_allure_max_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Descente (ne pas appliquer automatiquement une allure de montée)
    descente_0_3_allure_min_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    descente_0_3_allure_max_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    descente_3_5_allure_min_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    descente_3_5_allure_max_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    descente_5_plus_allure_min_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    descente_5_plus_allure_max_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Paramètres complémentaires
    allure_terrain_roulant_min_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    coefficient_fatigue_ultra: Mapped[float | None] = mapped_column(Float, nullable=True)
    ralentissement_nocturne_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    temps_moyen_arret_ravitaillement_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Nutrition personnelle (objectifs horaires)
    objectifs_horaires_eau_ml_par_h: Mapped[int | None] = mapped_column(Integer, nullable=True)
    objectifs_horaires_glucides_g_par_h: Mapped[float | None] = mapped_column(Float, nullable=True)
    objectifs_horaires_sodium_mg_par_h: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Relations
    athlete: Mapped[SportAthlete] = relationship("SportAthlete", back_populates="parametres_course")


class Checkpoint(Base):
    """Point de passage (ravitaillement) sur le parcours d'une course."""

    __tablename__ = "checkpoints"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    roadbook_id: Mapped[int] = mapped_column(
        ForeignKey("roadbooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nom: Mapped[str] = mapped_column(String(200), nullable=False)
    km_cumule: Mapped[float | None] = mapped_column(Float, nullable=True)
    km_depuis_precedent: Mapped[float | None] = mapped_column(Float, nullable=True)
    dplus_depuis_precedent: Mapped[float | None] = mapped_column(Float, nullable=True)
    dminus_depuis_precedent: Mapped[float | None] = mapped_column(Float, nullable=True)
    has_ravitaillement: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    assistance_personnelle_autorisee: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recuperer_sac_possible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    temps_arret_prevu_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Order within roadbook
    ord_idx: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Champs additifs Strategie (Lot B1)
    barrier_time_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # UTC
    barrier_time_min_from_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_passage_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # UTC
    estimated_passage_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # UTC
    cum_time_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    stop_duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    roadbook: Mapped["Roadbook"] = relationship("Roadbook", back_populates="checkpoints")


class Segment(Base):
    """Segment calculé entre deux checkpoints consécutifs.

    Les cumuls (km, D+, D-) sont recalculés à chaque modification.
    Source de vérité distance/D+/D-: checkpoints (depuis_precedent/km_cumule).
    Le segment porte les valeurs calculées et les métadonnées d'effort.
    """
    __tablename__ = "segments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    roadbook_id: Mapped[int] = mapped_column(
        ForeignKey("roadbooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    checkpoint_amont_id: Mapped[int] = mapped_column(
        ForeignKey("checkpoints.id", ondelete="CASCADE"), nullable=False
    )
    checkpoint_aval_id: Mapped[int] = mapped_column(
        ForeignKey("checkpoints.id", ondelete="CASCADE"), nullable=False
    )
    # Données calculées (recalculés automatiquement)
    pente_moyenne_positive: Mapped[float | None] = mapped_column(Float, nullable=True)
    pente_moyenne_negative: Mapped[float | None] = mapped_column(Float, nullable=True)
    allure_estimee_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    duree_cours_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    temps_arret_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    duree_totale_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    heure_passage_estimee: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # UTC
    km_cumules: Mapped[float | None] = mapped_column(Float, nullable=True)
    dplus_cumules: Mapped[float | None] = mapped_column(Float, nullable=True)
    dminus_cumules: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Flags
    actif: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Champs additifs Strategie (Lot B1)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ord_idx: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    altitude_start_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    altitude_end_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    terrain_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    difficulty: Mapped[str | None] = mapped_column(String(30), nullable=True)
    movement_mode: Mapped[str | None] = mapped_column(String(20), nullable=True)  # run|walk|mixed
    intensity: Mapped[str | None] = mapped_column(String(30), nullable=True)
    fatigue_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    night_factor_applied: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    roadbook: Mapped["Roadbook"] = relationship("Roadbook", back_populates="segments")
    checkpoint_amont: Mapped["Checkpoint"] = relationship("Checkpoint", foreign_keys=[checkpoint_amont_id])
    checkpoint_aval: Mapped["Checkpoint"] = relationship("Checkpoint", foreign_keys=[checkpoint_aval_id])
    nutrition_segments: Mapped[list["NutritionSegment"]] = relationship("NutritionSegment", back_populates="segment", cascade="all, delete-orphan")


class NutritionProduct(Base):
    """Catalogue personnel de produits consommés pendant les courses."""

    __tablename__ = "nutrition_products"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(
        ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nom: Mapped[str] = mapped_column(String(200), nullable=False)
    quantite_par_emballage: Mapped[float | None] = mapped_column(Float, nullable=True)
    glucides_g: Mapped[float | None] = mapped_column(Float, nullable=True)
    sodium_mg: Mapped[float | None] = mapped_column(Float, nullable=True)
    calories: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume_ml: Mapped[float | None] = mapped_column(Float, nullable=True)
    type_produit: Mapped[str | None] = mapped_column(String(50), nullable=True)  # boisson, solide, capsule, etc.
    remarques: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Champs additifs Strategie (Lot B1)
    unit_label: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_reference_excel: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")

    athlete: Mapped[SportAthlete] = relationship("SportAthlete", back_populates="nutrition_products")


class NutritionSegment(Base):
    """Besoins nutritionnels estimés pour un segment."""
    __tablename__ = "nutrition_segments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    segment_id: Mapped[int] = mapped_column(
        ForeignKey("segments.id", ondelete="CASCADE"), nullable=False
    )
    duree_estimee_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    eau_ml: Mapped[int | None] = mapped_column(Integer, nullable=True)
    glucides_g: Mapped[float | None] = mapped_column(Float, nullable=True)
    sodium_mg: Mapped[float | None] = mapped_column(Float, nullable=True)
    produits_recommandes: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON string de noms
    quantites_emporter: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON string
    # Champs additifs Strategie (Lot B1)
    checkpoint_id: Mapped[int | None] = mapped_column(
        ForeignKey("checkpoints.id", ondelete="SET NULL"), nullable=True
    )
    target_carbs_g_per_h: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_water_ml_per_h: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_sodium_mg_per_h: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_plan_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    alerts_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_excel_reference: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    nutrition_unit_warning: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Relations
    segment: Mapped["Segment"] = relationship("Segment", back_populates="nutrition_segments")
    checkpoint: Mapped["Checkpoint | None"] = relationship("Checkpoint")

    @property
    def roadbook_id(self) -> int | None:
        """Derived from segment (nutrition_segments table has no roadbook_id column)."""
        seg = self.__dict__.get("segment")
        if seg is not None:
            return getattr(seg, "roadbook_id", None)
        return None


class RaceStrategy(Base):
    """Stratégie/scénario de course (prudent/equilibre/ambitieux/custom)."""
    __tablename__ = "race_strategies"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    roadbook_id: Mapped[int] = mapped_column(
        ForeignKey("roadbooks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    nom: Mapped[str] = mapped_column(String(100), nullable=False)  # "prudente", "ambitieuse", etc.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Paramètres propres à la stratégie
    allure_cible_min_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    temps_arret_total_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duree_cible_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Flags
    actif: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Champs additifs Strategie (Lot B1)
    # 'custom' par defaut pour ne pas requalifier les anciennes strategies sans certitude.
    scenario_type: Mapped[str] = mapped_column(String(20), nullable=False, default="custom", server_default="custom")
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    pace_multiplier: Mapped[float | None] = mapped_column(Float, nullable=True)
    fatigue_base_pct_per_hour: Mapped[float | None] = mapped_column(Float, nullable=True)
    fatigue_dplus_pct_per_1000m: Mapped[float | None] = mapped_column(Float, nullable=True)
    night_slowdown_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    walk_grade_up_pct_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    walk_speed_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    stop_multiplier: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_finish_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    parameters_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    result_summary_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    computed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # UTC

    roadbook: Mapped["Roadbook"] = relationship("Roadbook", back_populates="strategies")


class Roadbook(Base):
    "Dossier de course complet : objectif, parcours, horaires, nutrition, stratégies."
    __tablename__ = "roadbooks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(
        ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    goal_id: Mapped[int] = mapped_column(
        ForeignKey("sport_goals.id", ondelete="SET NULL"), nullable=True
    )
    # Informations générales de la course
    nom_course: Mapped[str] = mapped_column(String(200), nullable=True)
    distance_totale_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    dplus_totaux_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    dminus_totaux_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    date_heure_depart: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    objectif_chrono: Mapped[str | None] = mapped_column(String(100), nullable=True)  # ex: "3h45"
    strategie_principale: Mapped[str | None] = mapped_column(String(50), nullable=True)
    strategie_secondaire: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Temps de course
    heure_arrivee_estimee: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    temps_cours_total_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    temps_arret_total_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Champs additifs Strategie (Lot B1, additifs/nullable)
    altitude_min_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    altitude_max_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    time_limit_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    arrival_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # UTC
    start_location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    finish_location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    start_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    start_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    start_elevation_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_elevation_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft", server_default="draft")
    reference_source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    calculation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Relations
    athlete: Mapped[SportAthlete] = relationship("SportAthlete", back_populates="roadbooks")
    goal: Mapped[SportGoal | None] = relationship("SportGoal", back_populates="roadbooks")
    checkpoints: Mapped[list["Checkpoint"]] = relationship(
        "Checkpoint", order_by="Checkpoint.ord_idx", back_populates="roadbook"
    )
    segments: Mapped[list["Segment"]] = relationship(
        "Segment",
        order_by="Segment.ord_idx, Segment.checkpoint_amont_id, Segment.id",
        back_populates="roadbook",
    )
    strategies: Mapped[list["RaceStrategy"]] = relationship(
        "RaceStrategy", back_populates="roadbook"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


# Add reverse references on SportGoal
# 1->N: un objectif/course peut avoir plusieurs strategies/roadbooks.
SportGoal.roadbooks = relationship("Roadbook", back_populates="goal")


def _sport_goal_roadbook_compat(self):
    """Compat lecture: ancien acces singulier. Retourne le premier roadbook lie."""
    roadbooks = getattr(self, "roadbooks", None) or []
    return roadbooks[0] if roadbooks else None


# Compat attribut historique (lecture seule). Ne pas utiliser pour ecriture.
SportGoal.roadbook = property(_sport_goal_roadbook_compat)


class SportGarminConnection(Base):
    __tablename__ = "sport_garmin_connections"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, unique=True)
    garmin_email: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_tokens: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="connected", index=True)
    initial_sync_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    athlete: Mapped[SportAthlete] = relationship("SportAthlete")


class SportGarminSyncLog(Base):
    __tablename__ = "sport_garmin_sync_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    connection_id: Mapped[int] = mapped_column(ForeignKey("sport_garmin_connections.id", ondelete="CASCADE"), nullable=False, index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    imported_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class SportHealthDaily(Base):
    __tablename__ = "sport_health_daily"
    __table_args__ = (
        Index("uq_sport_health_daily", "athlete_id", "day", "source_type", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False, default="garmin")
    health_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    athlete: Mapped["SportAthlete"] = relationship("SportAthlete")


class SportAnalysis(Base):
    """Analyse automatique generee par l'IA (matin, soir ou apres activite).

    ``dedupe_key`` rend la generation idempotente : une seule analyse par
    athlete et par cible (``morning:2026-09-27``, ``evening:2026-09-27``,
    ``activity:123``).
    """

    __tablename__ = "sport_analyses"
    __table_args__ = (
        Index("uq_sport_analysis_dedupe", "athlete_id", "dedupe_key", unique=True),
        Index("ix_sport_analyses_athlete_generated", "athlete_id", "generated_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_id: Mapped[int | None] = mapped_column(ForeignKey("sport_activities.id", ondelete="CASCADE"), nullable=True, index=True)
    analysis_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    analysis_day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    dedupe_key: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fallback_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notification_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    athlete: Mapped["SportAthlete"] = relationship("SportAthlete")
    activity: Mapped["SportActivity | None"] = relationship("SportActivity")


class SportAgentExecution(Base):
    """Trace complete d'une execution de l'Agent Sport.

    Une execution correspond a un reveil de l'agent (trigger) et conserve
    l'ordre des etapes observees : c'est la reponse technique a
    « pourquoi l'agent a-t-il decide cela ? ».
    """

    __tablename__ = "sport_agent_executions"
    __table_args__ = (
        Index("ix_sport_agent_executions_trigger", "trigger", "started_at"),
        Index("ix_sport_agent_executions_athlete_status", "athlete_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    athlete_id: Mapped[int | None] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=True, index=True)
    objective_id: Mapped[int | None] = mapped_column(ForeignKey("sport_goals.id", ondelete="SET NULL"), nullable=True, index=True)
    trigger: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="running", index=True)
    step_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    steps_json: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User | None"] = relationship("User")
    athlete: Mapped["SportAthlete | None"] = relationship("SportAthlete")
    objective: Mapped["SportGoal | None"] = relationship("SportGoal")


class SportRecommendation(Base):
    """Recommandation persistee par l'Agent Sport.

    Elle porte l'objectif qui l'a fait naitre : c'est le lien concret entre
    la page Objectifs et les decisions de l'agent. Le statut permet de
    suivre les recommandations non realissees, remplacees ou expirees.
    """

    __tablename__ = "sport_recommendations"
    __table_args__ = (
        Index("ix_sport_recommendations_athlete_status", "athlete_id", "status"),
        Index("ix_sport_recommendations_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    objective_id: Mapped[int | None] = mapped_column(ForeignKey("sport_goals.id", ondelete="SET NULL"), nullable=True, index=True)
    execution_id: Mapped[int | None] = mapped_column(ForeignKey("sport_agent_executions.id", ondelete="SET NULL"), nullable=True, index=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False, default="training")
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    athlete: Mapped["SportAthlete"] = relationship("SportAthlete")
    objective: Mapped["SportGoal | None"] = relationship("SportGoal")
    execution: Mapped["SportAgentExecution | None"] = relationship("SportAgentExecution")



class SportTrainingPlan(Base):
    """Plan d'entraînement annuel/hebdomadaire (trail/ultra), adaptatif."""

    __tablename__ = "sport_training_plans"
    __table_args__ = (
        Index("ix_sport_training_plans_athlete_season", "athlete_id", "season_year"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, default="Plan saison")
    season_year: Mapped[int] = mapped_column(Integer, nullable=False, default=2027, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active", index=True)  # draft/active/archived
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    availability_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    focus_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    goal_ids_json: Mapped[list[Any]] = mapped_column(JSON, default=list, nullable=False)
    generated_from_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    athlete: Mapped[SportAthlete] = relationship("SportAthlete")
    cycles: Mapped[list["SportTrainingCycle"]] = relationship("SportTrainingCycle", back_populates="plan", cascade="all, delete-orphan", order_by="SportTrainingCycle.start_date")
    weeks: Mapped[list["SportTrainingWeek"]] = relationship("SportTrainingWeek", back_populates="plan", cascade="all, delete-orphan", order_by="SportTrainingWeek.week_start")
    sessions: Mapped[list["SportTrainingSession"]] = relationship("SportTrainingSession", back_populates="plan", cascade="all, delete-orphan")
    adaptations: Mapped[list["SportPlanAdaptation"]] = relationship("SportPlanAdaptation", back_populates="plan", cascade="all, delete-orphan", order_by="SportPlanAdaptation.created_at.desc()")


class SportTrainingCycle(Base):
    __tablename__ = "sport_training_cycles"
    __table_args__ = (
        Index("ix_sport_training_cycles_plan_dates", "plan_id", "start_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("sport_training_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    objective_goal_id: Mapped[int | None] = mapped_column(ForeignKey("sport_goals.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    cycle_type: Mapped[str] = mapped_column(String(30), nullable=False, default="meso")  # macro/meso
    phase: Mapped[str] = mapped_column(String(40), nullable=False, default="development")  # base/development/load/assimilation/specific/peak/taper/recovery
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    focus_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    plan: Mapped[SportTrainingPlan] = relationship("SportTrainingPlan", back_populates="cycles")
    objective: Mapped[SportGoal | None] = relationship("SportGoal")


class SportTrainingWeek(Base):
    __tablename__ = "sport_training_weeks"
    __table_args__ = (
        Index("ix_sport_training_weeks_plan_start", "plan_id", "week_start"),
        Index("uq_sport_training_week_plan_start", "plan_id", "week_start", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("sport_training_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey("sport_training_cycles.id", ondelete="SET NULL"), nullable=True, index=True)
    week_start: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    week_end: Mapped[date] = mapped_column(Date, nullable=False)
    phase: Mapped[str] = mapped_column(String(40), nullable=False, default="development")
    target_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_dplus_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_sessions_run: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_sessions_strength: Mapped[int | None] = mapped_column(Integer, nullable=True)
    load_target: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="planned")  # planned/current/completed/adapted
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    plan: Mapped[SportTrainingPlan] = relationship("SportTrainingPlan", back_populates="weeks")
    cycle: Mapped[SportTrainingCycle | None] = relationship("SportTrainingCycle")
    sessions: Mapped[list["SportTrainingSession"]] = relationship("SportTrainingSession", back_populates="week", cascade="all, delete-orphan", order_by="SportTrainingSession.planned_date")


class SportTrainingSession(Base):
    __tablename__ = "sport_training_sessions"
    __table_args__ = (
        Index("ix_sport_training_sessions_plan_date", "plan_id", "planned_date"),
        Index("ix_sport_training_sessions_week_date", "week_id", "planned_date"),
        Index("ix_sport_training_sessions_actual", "actual_activity_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("sport_training_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("sport_training_weeks.id", ondelete="CASCADE"), nullable=False, index=True)
    planned_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    sport_type: Mapped[str] = mapped_column(String(30), nullable=False, default="run")  # run/strength/mobility/other
    session_type: Mapped[str] = mapped_column(String(40), nullable=False, default="ef")  # ef/threshold/hills/downhill/long_run/back_to_back/strength/recovery/mobility/race_specific/taper
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False, default="")
    duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    dplus_m: Mapped[int | None] = mapped_column(Integer, nullable=True)
    intensity_target: Mapped[str | None] = mapped_column(String(120), nullable=True)
    hr_zone_target: Mapped[str | None] = mapped_column(String(60), nullable=True)
    structure_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    nutrition_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="planned", index=True)  # planned/completed/skipped/moved/adapted/canceled
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    actual_activity_id: Mapped[int | None] = mapped_column(ForeignKey("sport_activities.id", ondelete="SET NULL"), nullable=True)
    actual_metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    coach_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_adapted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    plan: Mapped[SportTrainingPlan] = relationship("SportTrainingPlan", back_populates="sessions")
    week: Mapped[SportTrainingWeek] = relationship("SportTrainingWeek", back_populates="sessions")
    actual_activity: Mapped[SportActivity | None] = relationship("SportActivity")


class SportPlanAdaptation(Base):
    __tablename__ = "sport_plan_adaptations"
    __table_args__ = (
        Index("ix_sport_plan_adaptations_plan_created", "plan_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("sport_training_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    week_id: Mapped[int | None] = mapped_column(ForeignKey("sport_training_weeks.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sport_training_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    trigger_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    trigger_source: Mapped[str] = mapped_column(String(40), nullable=False, default="system")  # system/user/garmin/agent
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    before_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    after_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    data_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    plan: Mapped[SportTrainingPlan] = relationship("SportTrainingPlan", back_populates="adaptations")
    week: Mapped[SportTrainingWeek | None] = relationship("SportTrainingWeek")
    session: Mapped[SportTrainingSession | None] = relationship("SportTrainingSession")


class SportPublication(Base):
    """Publication Instagram preparee a partir d'une activite sportive.

    Une seule publication par activite (index unique) : la regeneration
    remplace les propositions sans creer de doublon. Aucune donnee
    d'activite n'est recopiee ici, la publication reference l'activite.
    Statuts : draft -> validated -> shared.
    Sources : activity (V1) ou calendar (V2).
    """

    __tablename__ = "sport_publications"
    __table_args__ = (
        Index("uq_sport_publication_activity", "activity_id", unique=True),
        Index("ix_sport_publications_athlete_status", "athlete_id", "status"),
        Index("ix_sport_publications_calendar_entry", "calendar_entry_id"),
        Index("ix_sport_publications_created_from", "created_from"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_id: Mapped[int | None] = mapped_column(ForeignKey("sport_activities.id", ondelete="CASCADE"), nullable=True)
    calendar_entry_id: Mapped[int | None] = mapped_column(ForeignKey("editorial_calendar_entries.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft", index=True)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False, default="publication_sportive", index=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False, default="manuel", index=True)
    styles: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    custom_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposals: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    selected_proposal: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    hashtags: Mapped[str | None] = mapped_column(Text, nullable=True)
    photo_id: Mapped[int | None] = mapped_column(ForeignKey("photos.id", ondelete="SET NULL"), nullable=True)
    visual_type: Mapped[str] = mapped_column(String(30), nullable=False, default="photo")
    card_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    design: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    instagram_media_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    instagram_permalink: Mapped[str | None] = mapped_column(Text, nullable=True)
    facebook_media_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    facebook_permalink: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # V2 fields
    tone_used: Mapped[str | None] = mapped_column(String(50), nullable=True)
    visual_generation_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_generation_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_from: Mapped[str | None] = mapped_column(String(20), nullable=True)  # 'activity' or 'calendar'

    # Lock fields for UX control
    title_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    content_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    photo_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Média vidéo musical complémentaire (publications sportives) — génération async
    # Statuts : none | pending | running | ready | failed
    companion_video_status: Mapped[str] = mapped_column(String(30), nullable=False, default="none", server_default="none", index=True)
    companion_video_job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    companion_video_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    companion_video_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    companion_video_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Story Draft link
    story_draft_id: Mapped[int | None] = mapped_column(ForeignKey("story_drafts.id", ondelete="SET NULL"), nullable=True, index=True)

    athlete: Mapped["SportAthlete"] = relationship("SportAthlete", lazy="selectin")
    activity: Mapped["SportActivity | None"] = relationship("SportActivity", lazy="selectin")
    calendar_entry: Mapped["EditorialCalendarEntry | None"] = relationship("EditorialCalendarEntry", lazy="selectin")
    story_draft: Mapped["StoryDraft | None"] = relationship("StoryDraft", lazy="selectin")


class CommunityManagerStrategy(Base):
    """Stratégie éditoriale du Community Manager IA pour un athlète."""

    __tablename__ = "community_manager_strategies"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    brand_identity: Mapped[str | None] = mapped_column(String(200), nullable=True)
    tone: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    target_audience: Mapped[str | None] = mapped_column(Text, nullable=True)
    objectives: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    themes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    frequency: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    networks: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    rules: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    forbidden_topics: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    signature_hashtag: Mapped[str | None] = mapped_column(String(100), nullable=True)
    editorial_objective: Mapped[str | None] = mapped_column(String(100), nullable=True)
    editorial_pillars: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    max_hashtags: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    human_validation_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_publish: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    athlete: Mapped["SportAthlete"] = relationship("SportAthlete", back_populates="community_manager_strategy")

    __table_args__ = (
        Index("ix_community_manager_strategy_athlete", "athlete_id"),
    )


class EditorialCalendarEntry(Base):
    """Entrée du calendrier éditorial générée par le Community Manager IA."""

    __tablename__ = "editorial_calendar_entries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    strategy_id: Mapped[int] = mapped_column(ForeignKey("community_manager_strategies.id", ondelete="CASCADE"), nullable=False, index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    theme: Mapped[str | None] = mapped_column(String(100), nullable=True)
    objective: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    hashtags: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="brouillon", index=True)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False, default="manuel", index=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False, default="manuel", index=True)
    source_activity_id: Mapped[int | None] = mapped_column(ForeignKey("sport_activities.id", ondelete="SET NULL"), nullable=True, index=True)
    photo_id: Mapped[int | None] = mapped_column(ForeignKey("photos.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    strategy: Mapped["CommunityManagerStrategy"] = relationship("CommunityManagerStrategy", back_populates="calendar_entries")

    __table_args__ = (
        Index("ix_editorial_calendar_strategy_date", "strategy_id", "date"),
        Index("ix_editorial_calendar_status", "status"),
    )


SportAthlete.community_manager_strategy = relationship(
    "CommunityManagerStrategy",
    back_populates="athlete",
    cascade="all, delete-orphan",
    uselist=False,
)
CommunityManagerStrategy.calendar_entries = relationship(
    "EditorialCalendarEntry",
    back_populates="strategy",
    cascade="all, delete-orphan",
    order_by="EditorialCalendarEntry.date",
)


class MediaPublishToken(Base):
    """Token signé pour l'accès temporaire aux médias lors de la publication Meta."""

    __tablename__ = "media_publish_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    photo: Mapped["Photo"] = relationship("Photo", lazy="selectin")
    user: Mapped["User"] = relationship("User", lazy="selectin")

    __table_args__ = (
        Index("ix_media_publish_token_expires", "expires_at"),
        Index("ix_media_publish_token_consumed", "consumed"),
    )


class SportInstagramOAuthState(Base):
    """State OAuth CSRF éphémère du parcours Instagram Unified Login (10 minutes)."""

    __tablename__ = "sport_instagram_oauth_states"

    state: Mapped[str] = mapped_column(String(128), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    consumed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class StoryDraft(Base):
    """Brouillon de Story Instagram préparé automatiquement (Story Studio).

    Une Story = une séquence 9:16 (photo/vidéo + textes + stickers + musique).
    Plusieurs Stories peuvent être générées depuis une activité Garmin + sélection photos.
    L'utilisateur peut modifier chaque Story dans l'éditeur graphique avant validation.
    Statuts : draft -> preparing -> ready -> editing -> rendering -> awaiting_validation -> publishing -> published | failed | cancelled
    """

    __tablename__ = "story_drafts"
    __table_args__ = (
        Index("ix_story_drafts_athlete_status", "athlete_id", "status"),
        Index("ix_story_drafts_activity", "source_activity_id"),
        Index("ix_story_drafts_calendar_entry", "calendar_entry_id"),
        Index("ix_story_drafts_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    athlete_id: Mapped[int] = mapped_column(ForeignKey("sport_athletes.id", ondelete="CASCADE"), nullable=False, index=True)

    # Origine
    source: Mapped[str] = mapped_column(String(50), nullable=False, default="garmin", index=True)  # garmin | calendar | manual
    source_activity_id: Mapped[int | None] = mapped_column(ForeignKey("sport_activities.id", ondelete="SET NULL"), nullable=True, index=True)
    calendar_entry_id: Mapped[int | None] = mapped_column(ForeignKey("editorial_calendar_entries.id", ondelete="SET NULL"), nullable=True, index=True)

    # Sélection d'entrée
    selected_asset_ids: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)  # photo IDs dans l'ordre

    # Composition automatique (préparée par l'Orchestrateur)
    slides: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)  # chaque slide = une Story
    design_documents: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)  # document Studio v2 par Story

    # Métadonnées de publication
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)  # légende commune (optionnel)
    hashtags: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio_configuration: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # config audio globale

    # Statut global du brouillon
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft", index=True)
    # draft | preparing | ready | editing | rendering | awaiting_validation | publishing | published | failed | cancelled

    # Rendu et publication
    render_jobs: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)  # jobs de rendu par Story
    publication_results: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)  # résultats par Story

    # Erreurs
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    prepared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relations
    athlete: Mapped["SportAthlete"] = relationship("SportAthlete", lazy="selectin")
    source_activity: Mapped["SportActivity | None"] = relationship("SportActivity", lazy="selectin")
    calendar_entry: Mapped["EditorialCalendarEntry | None"] = relationship("EditorialCalendarEntry", lazy="selectin")
    sport_publication: Mapped["SportPublication | None"] = relationship("SportPublication", back_populates="story_draft", lazy="selectin")
