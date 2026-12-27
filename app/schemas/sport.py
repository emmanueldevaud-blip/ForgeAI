from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class SportActivityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sport_type: str
    activity_name: Optional[str] = None
    started_at: datetime
    duration_seconds: int
    distance_m: Optional[float] = None
    elevation_gain_m: Optional[float] = None
    elevation_loss_m: Optional[float] = None
    avg_speed_m_s: Optional[float] = None
    avg_pace_sec_km: Optional[float] = None
    avg_heart_rate: Optional[float] = None
    max_heart_rate: Optional[float] = None
    avg_cadence: Optional[float] = None
    avg_power_w: Optional[float] = None
    calories: Optional[float] = None
    temperature_c: Optional[float] = None
    source_type: str
    source_file_name: Optional[str] = None
    external_id: Optional[str] = None


class SportActivityCreate(BaseModel):
    sport_type: str = Field("other", max_length=50)
    activity_name: Optional[str] = Field(None, max_length=200)
    started_at: datetime
    duration_seconds: int = Field(0, ge=0)
    distance_m: Optional[float] = Field(None, ge=0)
    elevation_gain_m: Optional[float] = Field(None, ge=0)
    elevation_loss_m: Optional[float] = Field(None, ge=0)
    avg_speed_m_s: Optional[float] = Field(None, ge=0)
    avg_pace_sec_km: Optional[float] = Field(None, ge=0)
    avg_heart_rate: Optional[float] = Field(None, ge=0)
    max_heart_rate: Optional[float] = Field(None, ge=0)
    avg_cadence: Optional[float] = Field(None, ge=0)
    avg_power_w: Optional[float] = Field(None, ge=0)
    calories: Optional[float] = Field(None, ge=0)
    temperature_c: Optional[float] = None
    metadata_json: dict[str, Any] = {}


class SportActivityListResponse(BaseModel):
    items: list[SportActivityResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class SportGoalCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    goal_type: str = Field(..., min_length=1, max_length=50)
    target_value: Optional[float] = None
    unit: Optional[str] = Field(None, max_length=30)
    target_date: Optional[date] = None
    priority: Optional[str] = Field(None, pattern="^[ABC]$")
    race_type: Optional[str] = Field(None, max_length=30)
    distance_km: Optional[float] = Field(None, ge=0)
    elevation_gain_m: Optional[float] = Field(None, ge=0)
    elevation_loss_m: Optional[float] = Field(None, ge=0)
    target_duration_seconds: Optional[int] = Field(None, ge=0)
    objective_kind: Optional[str] = Field(None, max_length=30)
    season_year: Optional[int] = Field(None, ge=2000, le=2100)
    is_locked: bool = False
    metadata_json: dict[str, Any] = {}


class SportGoalResponse(SportGoalCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    athlete_id: int
    status: str


class SportGoalUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    goal_type: Optional[str] = Field(None, min_length=1, max_length=50)
    target_value: Optional[float] = None
    unit: Optional[str] = Field(None, max_length=30)
    target_date: Optional[date] = None
    status: Optional[str] = Field(None, max_length=30)
    priority: Optional[str] = Field(None, pattern="^[ABC]$")
    race_type: Optional[str] = Field(None, max_length=30)
    distance_km: Optional[float] = Field(None, ge=0)
    elevation_gain_m: Optional[float] = Field(None, ge=0)
    elevation_loss_m: Optional[float] = Field(None, ge=0)
    target_duration_seconds: Optional[int] = Field(None, ge=0)
    objective_kind: Optional[str] = Field(None, max_length=30)
    season_year: Optional[int] = Field(None, ge=2000, le=2100)
    is_locked: Optional[bool] = None
    metadata_json: Optional[dict[str, Any]] = None


class SportDashboardResponse(BaseModel):
    period_days: int
    period_start: date
    period_end: date
    summary: dict[str, Any]
    trends: list[dict[str, Any]] = Field(default_factory=list)
    daily: list[dict[str, Any]] = Field(default_factory=list)
    weekly: list[dict[str, Any]] = Field(default_factory=list)
    sports: list[dict[str, Any]] = Field(default_factory=list)
    calendar: list[dict[str, Any]] = Field(default_factory=list)
    heart_rate: Optional[dict[str, Any]] = None
    elevation: dict[str, Any] = Field(default_factory=dict)
    latest_activity: Optional[SportActivityResponse] = None
    recent_activities: list[SportActivityResponse] = Field(default_factory=list)
    goals: list[SportGoalResponse] = Field(default_factory=list)
    ai: dict[str, Any] = Field(default_factory=lambda: {"available": False})
    analysis: dict[str, Any] = Field(default_factory=dict)
    goal_analysis: list[dict[str, Any]] = Field(default_factory=list)


class SportHealthResponse(BaseModel):
    period_days: int
    period_start: date
    period_end: date
    days_available: int
    summary: dict[str, Any] = Field(default_factory=dict)
    series: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)


class SportObservationCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)
    activity_id: Optional[int] = Field(None, ge=1)
    kind: str = Field("observed", max_length=30)


class SportObservationResponse(BaseModel):
    id: int
    activity_id: Optional[int] = None
    kind: str
    content: str
    status: str
    sources: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    confirmed_at: Optional[datetime] = None


class SportNotificationConfigResponse(BaseModel):
    """État des clés VAPID (la clé privée n'est jamais renvoyée)."""

    configured: bool = False
    subject: str = ""
    public_key: str = ""


class SportNotificationConfigUpdate(BaseModel):
    private_key: Optional[str] = Field(None, max_length=2000)
    subject: Optional[str] = Field(None, max_length=200)


class SportHeartRateConfig(BaseModel):
    rest_hr: Optional[float] = Field(None, ge=20, le=250)
    max_hr: Optional[float] = Field(None, ge=80, le=250)
    custom_zones: Optional[list[float]] = Field(None, min_length=5, max_length=5)


class SportAthleteProfileResponse(BaseModel):
    athlete_id: int
    display_name: Optional[str] = None
    heart_rate: Optional[SportHeartRateConfig] = None
    profile: dict[str, Any]


class GarminConnectRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=255)
    mfa_code: Optional[str] = Field(None, max_length=20)
    initial_sync_days: int = Field(30, ge=1, le=365)


class GarminConnectionResponse(BaseModel):
    connected: bool
    status: Optional[str] = None
    garmin_email: Optional[str] = None
    last_sync_at: Optional[datetime] = None
    last_sync_status: Optional[str] = None
    last_error: Optional[str] = None
    initial_sync_days: int = 30


class GarminSyncResponse(BaseModel):
    status: str
    imported_count: int = 0
    last_sync_at: Optional[datetime] = None
    message: Optional[str] = None


class SportNormalizedActivity(BaseModel):
    sport_type: str = "other"
    activity_name: Optional[str] = None
    started_at: datetime
    duration_seconds: int = 0
    distance_m: Optional[float] = None
    elevation_gain_m: Optional[float] = None
    elevation_loss_m: Optional[float] = None
    avg_speed_m_s: Optional[float] = None
    avg_pace_sec_km: Optional[float] = None
    avg_heart_rate: Optional[float] = None
    max_heart_rate: Optional[float] = None
    avg_cadence: Optional[float] = None
    avg_power_w: Optional[float] = None
    calories: Optional[float] = None
    temperature_c: Optional[float] = None
    source_type: str = "manual"
    source_file_name: Optional[str] = None
    source_file_path: Optional[str] = None
    external_id: Optional[str] = None
    metadata_json: dict[str, Any] = {}
    track_points: list[dict[str, Any]] = []


# --------------------------------------------------------------------------- #
# Publications Instagram
# --------------------------------------------------------------------------- #

PUBLICATION_STYLES = [
    "humor", "stats", "motivation", "inspiring", "story", "ultra", "short", "custom", "mix",
]

PUBLICATION_STATUSES = ["draft", "validated", "scheduled", "shared", "failed", "refused"]

PUBLICATION_CREATED_FROM = ["activity", "calendar"]

PUBLICATION_TONES = [
    "humor", "self_deprecation", "stats", "storytelling", "inspiration", "expert", "professional",
]


class PublicationProposalResponse(BaseModel):
    title: Optional[str] = None
    content: str
    hashtags: Optional[str] = None
    style: Optional[str] = None


class SportPublicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    athlete_id: int
    activity_id: Optional[int] = None
    calendar_entry_id: Optional[int] = None
    status: str
    styles: list[str] = []
    custom_instructions: Optional[str] = None
    proposals: list[dict[str, Any]] = []
    selected_proposal: Optional[int] = None
    title: Optional[str] = None
    content: Optional[str] = None
    hashtags: Optional[str] = None
    photo_id: Optional[int] = None
    visual_type: str = "photo"
    card_path: Optional[str] = None
    design: Optional[dict] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    generated_at: Optional[datetime] = None
    validated_at: Optional[datetime] = None
    scheduled_at: Optional[datetime] = None
    shared_at: Optional[datetime] = None
    failed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    activity: Optional[SportActivityResponse] = None
    calendar_entry: Optional["EditorialCalendarEntryResponse"] = None

    # V2 fields
    tone_used: Optional[str] = None
    visual_generation_prompt: Optional[str] = None
    visual_generation_provider: Optional[str] = None
    created_from: Optional[str] = None
    title_locked: bool = False
    content_locked: bool = False
    photo_locked: bool = False

    # Média vidéo musical complémentaire (publications sportives)
    companion_video_status: str = "none"
    companion_video_job_id: Optional[str] = None
    companion_video_path: Optional[str] = None
    companion_video_error: Optional[str] = None
    companion_video_generated_at: Optional[datetime] = None


class SportPublicationListResponse(BaseModel):
    items: list[SportPublicationResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class SportPublicationGenerateRequest(BaseModel):
    styles: list[str] = Field(default_factory=list)
    custom_instructions: Optional[str] = Field(None, max_length=2000)
    regenerate: bool = False


class SportPublicationUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=200)
    content: Optional[str] = None
    hashtags: Optional[str] = None
    photo_id: Optional[int] = None
    visual_type: Optional[str] = None
    selected_proposal: Optional[int] = None
    styles: Optional[list[str]] = None
    custom_instructions: Optional[str] = None
    # V2 fields
    tone_used: Optional[str] = Field(None, max_length=50)
    visual_generation_prompt: Optional[str] = None
    visual_generation_provider: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    instagram_media_id: Optional[str] = None
    instagram_permalink: Optional[str] = None
    # Lock fields
    title_locked: Optional[bool] = None
    content_locked: Optional[bool] = None
    photo_locked: Optional[bool] = None


class SportPublicationSettingsResponse(BaseModel):
    notifications_enabled: bool = True
    last_styles: list[str] = []
    last_custom_instructions: Optional[str] = None


class SportPublicationSettingsUpdate(BaseModel):
    notifications_enabled: Optional[bool] = None
    last_styles: Optional[list[str]] = None
    last_custom_instructions: Optional[str] = None


# --------------------------------------------------------------------------- #
# Community Manager V2 - Studio de création
# --------------------------------------------------------------------------- #


class PublicationGenerateFromCalendarRequest(BaseModel):
    """Requête pour générer une publication depuis une entrée de calendrier validée."""
    calendar_entry_id: int
    tone: Optional[str] = Field(None, max_length=50)
    styles: list[str] = Field(default_factory=list)
    custom_instructions: Optional[str] = Field(None, max_length=2000)
    visual_type: str = Field("photo", pattern="^(photo|generated|carousel|reel)$")
    # Si photo_id fourni, utiliser cette photo ; sinon laisser l'IA proposer
    photo_id: Optional[int] = None


class PublicationDraftUpdate(BaseModel):
    """Mise à jour d'un brouillon de publication en cours de création."""
    title: Optional[str] = Field(None, max_length=200)
    content: Optional[str] = None
    hashtags: Optional[str] = None
    photo_id: Optional[int] = None
    photo_ids: Optional[list[int]] = Field(
        None,
        max_length=10,
        description="Sélection multi-photos ordonnée (première = couverture)",
    )
    visual_type: Optional[str] = Field(None, pattern="^(photo|generated|carousel|reel)$")
    tone_used: Optional[str] = Field(None, max_length=50)
    visual_generation_prompt: Optional[str] = None
    visual_generation_provider: Optional[str] = None
    selected_proposal: Optional[int] = None
    proposals: Optional[list[dict[str, Any]]] = None
    styles: Optional[list[str]] = None
    custom_instructions: Optional[str] = None
    design: Optional[dict] = None
    title_locked: Optional[bool] = None
    content_locked: Optional[bool] = None
    photo_locked: Optional[bool] = None
    activity_id: Optional[int] = Field(None, ge=1)
    # Parcours Garmin rapide : évite l'analyse IA optionnelle de la photo
    # avant la mise en file du rendu FFmpeg.
    quick_generation: bool = False


class PublicationDraftCreateRequest(BaseModel):
    """Création d'un brouillon standalone (sans entrée de calendrier).

    Lot 0 (A01) : le parcours standalone (« Créer une publication ») doit
    pouvoir aboutir à un brouillon serveur avant la sauvegarde/publication.
    """
    title: Optional[str] = Field(None, max_length=200)
    content: Optional[str] = Field(None)
    hashtags: Optional[str] = Field(None, max_length=200)
    photo_id: Optional[int] = None
    visual_type: str = Field("photo", pattern="^(photo|generated|carousel|reel)$")
    styles: list[str] = Field(default_factory=list)


class PublicationDraftResponse(SportPublicationResponse):
    """Réponse complète pour un brouillon (inclut toutes les propositions)."""
    pass


class PublicationGenerateFromCalendarResponse(BaseModel):
    """Réponse pour génération depuis calendrier."""
    publication_id: int
    status: str
    proposals: list[dict[str, Any]] = []


class PublicationVariantsRequest(BaseModel):
    """Demande de génération de variantes de texte."""
    publication_id: int
    tone: Optional[str] = Field(None, max_length=50)
    styles: Optional[list[str]] = None
    custom_instructions: Optional[str] = Field(None, max_length=2000)
    count: int = Field(3, ge=1, le=5)


class PublicationVariantsResponse(BaseModel):
    """Réponse avec les variantes générées."""
    publication_id: int
    variants: list[dict[str, Any]] = []


class PublicationValidateResponse(BaseModel):
    """Réponse après validation humaine."""
    publication_id: int
    status: str
    validated_at: datetime


class PublicationPreviewResponse(BaseModel):
    """Réponse avec le rendu prévisualisé."""
    publication_id: int
    preview_html: str
    format: str


class PublicationGenerateTextRequest(BaseModel):
    """Demande de génération de texte (court ou long) selon le ton."""
    publication_id: int
    length: str = Field(..., pattern="^(short|long)$")  # "short" ou "long"
    tone: Optional[str] = Field(None, max_length=50)
    use_title: bool = True  # Utiliser le titre comme contexte
    styles: Optional[list[str]] = None
    custom_instructions: Optional[str] = Field(None, max_length=2000)


class PublicationGenerateTextResponse(BaseModel):
    """Réponse avec le texte généré."""
    publication_id: int
    title: Optional[str] = None
    content: str
    hashtags: Optional[str] = None


class PublicationPreviewRequest(BaseModel):
    """Demande de prévisualisation Instagram."""
    publication_id: int
    format: str = Field("feed", pattern="^(feed|story|reel)$")


class PublicationValidateRequest(BaseModel):
    """Validation humaine avant publication."""
    confirm: bool = True


class PublicationPublishRequest(BaseModel):
    """Publication effective sur Instagram."""
    confirm: bool = True


class PublicationPublishResponse(BaseModel):
    """Réponse après publication (Instagram, Facebook, ou les deux)."""
    publication_id: int
    status: str
    job_id: Optional[str] = None
    instagram_media_id: Optional[str] = None
    instagram_permalink: Optional[str] = None
    facebook_media_id: Optional[str] = None
    facebook_permalink: Optional[str] = None
    shared_at: Optional[datetime] = None
    error_message: Optional[str] = None


# --------------------------------------------------------------------------- #
# Community Manager IA
# --------------------------------------------------------------------------- #

COMMUNITY_MANAGER_TONES = [
    "professional", "inspirational", "casual", "expert", "motivational", "educational",
]

COMMUNITY_MANAGER_OBJECTIVES = [
    "engagement", "visibility", "brand_awareness", "community_building", "lead_generation",
]

COMMUNITY_MANAGER_THEMES = [
    "running", "recovery", "nutrition", "training", "gear", "mental", "races", "lifestyle",
]

COMMUNITY_MANAGER_NETWORKS = [
    "instagram", "facebook", "linkedin", "twitter", "threads",
]

CALENDAR_ENTRY_STATUSES = [
    "brouillon", "planifié", "publié", "refusé",
    "pending", "accepted", "refused", "published",
    "failed",
]





class RoadbookCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    goal_id: int
    distance_totale_km: Optional[float] = Field(None, ge=0)
    dplus_totaux_m: Optional[float] = Field(None, ge=0)
    dminus_totaux_m: Optional[float] = Field(None, ge=0)
    date_heure_depart: Optional[datetime] = None
    objectif_chrono: Optional[str] = Field(None, max_length=100)
    strategie_principale: Optional[str] = Field(None, max_length=50)
    strategie_secondaire: Optional[str] = Field(None, max_length=50)


class RoadbookResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    athlete_id: int
    goal_id: Optional[int] = None
    nom_course: Optional[str] = None
    distance_totale_km: Optional[float] = None
    dplus_totaux_m: Optional[float] = None
    dminus_totaux_m: Optional[float] = None
    date_heure_depart: Optional[datetime] = None
    objectif_chrono: Optional[str] = None
    strategie_principale: Optional[str] = None
    strategie_secondaire: Optional[str] = None
    heure_arrivee_estimee: Optional[datetime] = None
    temps_cours_total_min: Optional[float] = None
    temps_arret_total_min: Optional[float] = None
    created_at: datetime
    updated_at: datetime
    goal: Optional["SportGoalResponse"] = None


class RoadbookDetailResponse(RoadbookResponse):
    checkpoints: list["CheckpointResponse"] = []
    segments: list["SegmentResponse"] = []
    nutrition_segments: list["NutritionSegmentResponse"] = []
    strategies: list["RaceStrategyResponse"] = []


class CheckpointCreate(BaseModel):
    nom: str = Field(..., min_length=1, max_length=200)
    km_cumule: Optional[float] = None
    km_depuis_precedent: Optional[float] = Field(None, ge=0)
    dplus_depuis_precedent: Optional[float] = Field(None, ge=0)
    dminus_depuis_precedent: Optional[float] = Field(None, ge=0)
    has_ravitaillement: bool = False
    assistance_personnelle_autorisee: bool = False
    recuperer_sac_possible: bool = False
    temps_arret_prevu_min: Optional[int] = Field(None, ge=0)
    ord_idx: int = 0

class SegmentCreate(BaseModel):
    nom: str = Field(..., min_length=1, max_length=200)
    km_cumule: Optional[float] = None
    km_depuis_precedent: Optional[float] = Field(None, ge=0)
    dplus_depuis_precedent: Optional[float] = Field(None, ge=0)
    dminus_depuis_precedent: Optional[float] = Field(None, ge=0)
    has_ravitaillement: bool = False
    assistance_personnelle_autorisee: bool = False
    recuperer_sac_possible: bool = False
    temps_arret_prevu_min: Optional[int] = Field(None, ge=0)
    ord_idx: int = 0



class CheckpointResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    roadbook_id: int
    nom: str
    km_cumule: Optional[float] = None
    km_depuis_precedent: Optional[float] = None
    dplus_depuis_precedent: Optional[float] = None
    dminus_depuis_precedent: Optional[float] = None
    has_ravitaillement: bool
    assistance_personnelle_autorisee: bool
    recuperer_sac_possible: bool
    temps_arret_prevu_min: Optional[int] = None
    ord_idx: int


class SegmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    roadbook_id: int
    checkpoint_amont_id: int
    checkpoint_aval_id: int
    pente_moyenne_positive: Optional[float] = None
    pente_moyenne_negative: Optional[float] = None
    allure_estimee_min_per_km: Optional[float] = None
    duree_cours_min: Optional[float] = None
    temps_arret_min: Optional[float] = None
    duree_totale_min: Optional[float] = None
    heure_passage_estimee: Optional[datetime] = None
    km_cumules: Optional[float] = None
    dplus_cumules: Optional[float] = None
    dminus_cumules: Optional[float] = None
    actif: bool


class NutritionProductCreate(BaseModel):
    nom: str = Field(..., min_length=1, max_length=200)
    quantite_par_emballage: Optional[float] = Field(None, ge=0)
    glucides_g: Optional[float] = Field(None, ge=0)
    sodium_mg: Optional[float] = Field(None, ge=0)
    calories: Optional[float] = Field(None, ge=0)
    volume_ml: Optional[float] = Field(None, ge=0)
    type_produit: Optional[str] = Field(None, max_length=50)
    remarques: Optional[str] = None


class NutritionProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    athlete_id: int
    nom: str
    quantite_par_emballage: Optional[float] = None
    glucides_g: Optional[float] = None
    sodium_mg: Optional[float] = None
    calories: Optional[float] = None
    volume_ml: Optional[float] = None
    type_produit: Optional[str] = None
    remarques: Optional[str] = None


class NutritionSegmentCreate(BaseModel):
    duree_estimee_min: Optional[float] = Field(None, ge=0)
    eau_ml: Optional[int] = Field(None, ge=0)
    glucides_g: Optional[float] = Field(None, ge=0)
    sodium_mg: Optional[float] = Field(None, ge=0)
    produits_recommandes: Optional[str] = None
    quantites_emporter: Optional[str] = None


class NutritionSegmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    segment_id: int
    duree_estimee_min: Optional[float] = None
    eau_ml: Optional[int] = None
    glucides_g: Optional[float] = None
    sodium_mg: Optional[float] = None
    produits_recommandes: Optional[str] = None
    quantites_emporter: Optional[str] = None


class RaceStrategyCreate(BaseModel):
    nom: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    allure_cible_min_per_km: Optional[float] = Field(None, ge=0)
    temps_arret_total_min: Optional[int] = Field(None, ge=0)
    duree_cible_min: Optional[float] = Field(None, ge=0)


class RaceStrategyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    roadbook_id: int
    nom: str
    description: Optional[str] = None
    allure_cible_min_per_km: Optional[float] = None
    temps_arret_total_min: Optional[int] = None
    duree_cible_min: Optional[float] = None
    actif: bool


class SportGoalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    athlete_id: int
    name: str
    goal_type: str
    target_value: Optional[float] = None
    unit: Optional[str] = None
    target_date: Optional[date] = None
    priority: Optional[str] = Field(None, pattern="^[ABC]$")
    race_type: Optional[str] = Field(None, max_length=30)
    distance_km: Optional[float] = Field(None, ge=0)
    elevation_gain_m: Optional[float] = Field(None, ge=0)
    elevation_loss_m: Optional[float] = Field(None, ge=0)
    target_duration_seconds: Optional[int] = Field(None, ge=0)
    objective_kind: Optional[str] = Field(None, max_length=30)
    season_year: Optional[int] = Field(None, ge=2000, le=2100)
    is_locked: bool = False
    metadata_json: dict[str, Any] = {}
    created_at: datetime
    updated_at: datetime
    roadbook: Optional["RoadbookResponse"] = None
class CommunityManagerStrategyBase(BaseModel):
    brand_identity: Optional[str] = Field(None, max_length=200)
    signature_hashtag: Optional[str] = Field(None, max_length=100)
    tone: list[str] = Field(default_factory=list)
    target_audience: Optional[str] = Field(None, max_length=1000)
    objectives: list[str] = Field(default_factory=list)
    editorial_objective: Optional[str] = Field(None, max_length=100)
    themes: list[str] = Field(default_factory=list)
    frequency: int = Field(3, ge=1, le=14)
    networks: list[str] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)
    forbidden_topics: list[str] = Field(default_factory=list)
    editorial_pillars: Optional[dict[str, Any]] = None
    max_hashtags: int = Field(5, ge=1, le=30)
    human_validation_required: bool = Field(True)
    auto_publish: bool = Field(False)


class CommunityManagerStrategyCreate(CommunityManagerStrategyBase):
    pass


class CommunityManagerStrategyUpdate(CommunityManagerStrategyBase):
    brand_identity: Optional[str] = Field(None, max_length=200)
    signature_hashtag: Optional[str] = Field(None, max_length=100)
    tone: Optional[list[str]] = None
    target_audience: Optional[str] = Field(None, max_length=1000)
    objectives: Optional[list[str]] = None
    editorial_objective: Optional[str] = Field(None, max_length=100)
    themes: Optional[list[str]] = None
    frequency: Optional[int] = Field(None, ge=1, le=14)
    networks: Optional[list[str]] = None
    rules: Optional[list[str]] = None
    forbidden_topics: Optional[list[str]] = None
    editorial_pillars: Optional[dict[str, Any]] = None
    max_hashtags: Optional[int] = Field(None, ge=1, le=30)
    human_validation_required: Optional[bool] = None
    auto_publish: Optional[bool] = None


class CommunityManagerStrategyResponse(CommunityManagerStrategyBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    athlete_id: int
    created_at: datetime
    updated_at: datetime


class EditorialCalendarEntryBase(BaseModel):
    date: date
    topic: str = Field(..., min_length=1, max_length=500)
    theme: Optional[str] = Field(None, max_length=100, pattern="^(running|recovery|nutrition|training|gear|mental|races|lifestyle)$")
    objective: Optional[str] = Field(None, max_length=100, pattern="^(engagement|visibility|brand_awareness|community_building|lead_generation)$")
    notes: Optional[str] = Field(None, max_length=2000)
    hashtags: Optional[str] = Field(None, max_length=500)
    status: str = Field("brouillon", max_length=30, pattern="^(brouillon|planifié|publié|refusé|pending|accepted|refused|published|failed)$")


class EditorialCalendarEntryCreate(EditorialCalendarEntryBase):
    pass


class EditorialCalendarEntryUpdate(BaseModel):
    date: Optional[date] = None
    topic: Optional[str] = Field(None, min_length=1, max_length=500)
    theme: Optional[str] = Field(None, max_length=100, pattern="^(running|recovery|nutrition|training|gear|mental|races|lifestyle)$")
    objective: Optional[str] = Field(None, max_length=100, pattern="^(engagement|visibility|brand_awareness|community_building|lead_generation)$")
    notes: Optional[str] = Field(None, max_length=2000)
    hashtags: Optional[str] = Field(None, max_length=500)
    status: Optional[str] = Field(None, max_length=30, pattern="^(brouillon|planifié|publié|refusé|pending|accepted|refused|published|failed)$")


class EditorialCalendarEntryResponse(EditorialCalendarEntryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    strategy_id: int
    created_at: datetime
    updated_at: datetime
    publication_id: Optional[int] = None
    publication_status: Optional[str] = None
    source_activity_id: Optional[int] = None
    # Avant flush (objets en mémoire), ces champs peuvent être None
    source: Optional[str] = "manuel"
    content_type: Optional[str] = "manuel"


class CalendarGenerateRequest(BaseModel):
    count: int = Field(5, ge=1, le=20)


class CalendarGenerateResponse(BaseModel):
    calendar: list[EditorialCalendarEntryResponse]



# --------------------------------------------------------------------------- #
# Plan d'entraînement 2027 (V1)
# --------------------------------------------------------------------------- #


class SportTrainingSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    week_id: int
    planned_date: date
    sport_type: str
    session_type: str
    title: str
    objective: str = ""
    duration_min: Optional[int] = None
    distance_km: Optional[float] = None
    dplus_m: Optional[int] = None
    intensity_target: Optional[str] = None
    hr_zone_target: Optional[str] = None
    structure_json: dict[str, Any] = Field(default_factory=dict)
    nutrition_notes: Optional[str] = None
    status: str
    locked: bool = False
    actual_activity_id: Optional[int] = None
    actual_metrics_json: dict[str, Any] = Field(default_factory=dict)
    coach_notes: Optional[str] = None
    last_adapted_at: Optional[datetime] = None


class SportTrainingWeekResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    cycle_id: Optional[int] = None
    week_start: date
    week_end: date
    phase: str
    target_hours: Optional[float] = None
    target_km: Optional[float] = None
    target_dplus_m: Optional[float] = None
    target_sessions_run: Optional[int] = None
    target_sessions_strength: Optional[int] = None
    load_target: Optional[float] = None
    status: str
    locked: bool = False
    notes: Optional[str] = None
    summary_json: dict[str, Any] = Field(default_factory=dict)
    sessions: list[SportTrainingSessionResponse] = Field(default_factory=list)


class SportTrainingCycleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    objective_goal_id: Optional[int] = None
    name: str
    cycle_type: str
    phase: str
    start_date: date
    end_date: date
    focus_json: dict[str, Any] = Field(default_factory=dict)


class SportPlanAdaptationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    week_id: Optional[int] = None
    session_id: Optional[int] = None
    trigger_type: str
    trigger_source: str
    reason: str
    before_json: dict[str, Any] = Field(default_factory=dict)
    after_json: dict[str, Any] = Field(default_factory=dict)
    data_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class SportTrainingPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    athlete_id: int
    name: str
    season_year: int
    status: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    availability_json: dict[str, Any] = Field(default_factory=dict)
    focus_json: dict[str, Any] = Field(default_factory=dict)
    goal_ids_json: list[Any] = Field(default_factory=list)
    generated_from_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class SportTrainingPlanDetailResponse(SportTrainingPlanResponse):
    cycles: list[SportTrainingCycleResponse] = Field(default_factory=list)
    weeks: list[SportTrainingWeekResponse] = Field(default_factory=list)
    adaptations: list[SportPlanAdaptationResponse] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)


class SportPlanGenerateRequest(BaseModel):
    season_year: int = Field(2027, ge=2024, le=2100)
    name: Optional[str] = Field(None, max_length=200)
    availability_hours_min: float = Field(6, ge=2, le=20)
    availability_hours_max: float = Field(8, ge=2, le=30)
    run_sessions_per_week: int = Field(4, ge=2, le=7)
    strength_sessions_per_week: int = Field(2, ge=0, le=5)
    focus: list[str] = Field(default_factory=lambda: ["endurance", "dplus", "muscular_endurance", "downhill", "back_to_back"])
    goal_ids: list[int] = Field(default_factory=list)
    replace_existing: bool = False


class SportPlanAdaptRequest(BaseModel):
    trigger_type: str = Field("manual", max_length=60)
    reason: Optional[str] = Field(None, max_length=2000)
    window_days: int = Field(28, ge=7, le=90)


class SportSessionLockRequest(BaseModel):
    locked: bool


class SportWeekLockRequest(BaseModel):
    locked: bool


class RoadbookUpdate(BaseModel):
    nom_course: Optional[str] = Field(None, max_length=200)
    distance_totale_km: Optional[float] = Field(None, ge=0)
    dplus_totaux_m: Optional[float] = Field(None, ge=0)
    dminus_totaux_m: Optional[float] = Field(None, ge=0)
    date_heure_depart: Optional[datetime] = None
    objectif_chrono: Optional[str] = Field(None, max_length=100)
    strategie_principale: Optional[str] = Field(None, max_length=50)
    strategie_secondaire: Optional[str] = Field(None, max_length=50)


