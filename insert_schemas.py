#!/usr/bin/env python3
# Read the original schemas file
with open('D:/ForgeAI/app/schemas/sport.py', 'r') as f:
    lines = f.readlines()

# Find the line number for CommunityManagerStrategyBase
insert_line = None
for i, line in enumerate(lines):
    if 'class CommunityManagerStrategyBase' in line:
        insert_line = i
        break

# Define the new classes to insert
new_classes = '''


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
'''

# Insert the new classes before the CommunityManager section
if insert_line is not None:
    new_lines = lines[:insert_line] + [new_classes] + lines[insert_line:]
else:
    new_lines = lines + [new_classes]

with open('D:/ForgeAI/app/schemas/sport.py', 'w') as f:
    f.writelines(new_lines)
print(f'Inserted {new_classes.count("class ")} classes before CommunityManagerStrategyBase')