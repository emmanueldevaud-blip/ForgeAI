from datetime import datetime, timezone, timedelta

import pytest
from pydantic import ValidationError

from app.schemas.sport import (
    SCENARIO_TYPES,
    RoadbookCreate,
    RoadbookUpdate,
    RoadbookResponse,
    CheckpointCreate,
    CheckpointUpdate,
    CheckpointResponse,
    SegmentCreate,
    SegmentUpdate,
    SegmentResponse,
    NutritionProductCreate,
    NutritionProductUpdate,
    NutritionProductResponse,
    NutritionSegmentCreate,
    NutritionSegmentUpdate,
    NutritionSegmentResponse,
    RaceStrategyCreate,
    RaceStrategyUpdate,
    RaceStrategyResponse,
)


def test_roadbook_create_legacy_payload_still_valid():
    payload = {
        "name": "UTMB",
        "goal_id": 1,
        "distance_totale_km": 170.0,
        "dplus_totaux_m": 10000,
        "dminus_totaux_m": 10000,
    }
    obj = RoadbookCreate(**payload)
    assert obj.name == "UTMB"
    assert obj.goal_id == 1
    assert obj.status is None  # optional, compat


def test_roadbook_create_new_fields_and_utc_normalization():
    naive = datetime(2027, 8, 28, 6, 0, 0)
    aware = datetime(2027, 8, 28, 8, 0, 0, tzinfo=timezone(timedelta(hours=2)))
    obj = RoadbookCreate(
        name="UTMB",
        goal_id=2,
        date_heure_depart=naive,
        arrival_deadline_at=aware,
        status="ready",
        altitude_min_m=800,
        altitude_max_m=2500,
        time_limit_min=2700,
    )
    assert obj.date_heure_depart.tzinfo == timezone.utc
    assert obj.date_heure_depart.hour == 6  # naive treated as UTC
    assert obj.arrival_deadline_at.tzinfo == timezone.utc
    assert obj.arrival_deadline_at.hour == 6  # converted to UTC
    assert obj.status == "ready"


def test_roadbook_invalid_status_and_altitude_range():
    with pytest.raises(ValidationError):
        RoadbookCreate(name="X", goal_id=1, status="unknown")
    with pytest.raises(ValidationError):
        RoadbookCreate(name="X", goal_id=1, altitude_min_m=1000, altitude_max_m=900)


def test_roadbook_update_partial_and_utc():
    obj = RoadbookUpdate(nom_course="Renamed", date_heure_depart=datetime(2027, 1, 1, 10, 0))
    assert obj.nom_course == "Renamed"
    assert obj.distance_totale_km is None
    assert obj.date_heure_depart.tzinfo == timezone.utc


def test_checkpoint_create_legacy_and_new_fields():
    legacy = CheckpointCreate(nom="CP1", km_cumule=10.0, ord_idx=0)
    assert legacy.nom == "CP1"
    assert legacy.has_ravitaillement is False

    new = CheckpointCreate(
        nom="CP2",
        barrier_time_at=datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc),
        target_passage_at=datetime(2027, 1, 1, 10, 30),
        stop_duration_min=5,
        notes="ravito",
    )
    assert new.barrier_time_at.tzinfo == timezone.utc
    assert new.target_passage_at.tzinfo == timezone.utc
    assert new.stop_duration_min == 5


def test_checkpoint_update_rejects_negative_values():
    with pytest.raises(ValidationError):
        CheckpointUpdate(km_cumule=-1)
    with pytest.raises(ValidationError):
        CheckpointUpdate(stop_duration_min=-5)
    obj = CheckpointUpdate(notes="ok")
    assert obj.nom is None


def test_segment_create_legacy_payload_still_valid():
    obj = SegmentCreate(nom="Depart->CP1", km_depuis_precedent=10.0, dplus_depuis_precedent=200.0)
    assert obj.nom == "Depart->CP1"
    assert obj.ord_idx == 0


def test_segment_create_new_metadata_and_validation():
    obj = SegmentCreate(nom="S1", movement_mode="walk", difficulty="hard", fatigue_score=50, night_factor_applied=1.1)
    assert obj.movement_mode == "walk"
    with pytest.raises(ValidationError):
        SegmentCreate(nom="S1", movement_mode="fly")
    with pytest.raises(ValidationError):
        SegmentCreate(nom="S1", difficulty="impossible")
    with pytest.raises(ValidationError):
        SegmentCreate(nom="S1", fatigue_score=101)
    with pytest.raises(ValidationError):
        SegmentCreate(nom="S1", night_factor_applied=0)


def test_segment_update_excludes_calculated_fields():
    # Calculated fields are not exposed for client update.
    assert "duree_cours_min" not in SegmentUpdate.model_fields
    assert "duree_totale_min" not in SegmentUpdate.model_fields
    assert "heure_passage_estimee" not in SegmentUpdate.model_fields
    assert "km_cumules" not in SegmentUpdate.model_fields
    obj = SegmentUpdate(name="climb", movement_mode="run", actif=False)
    assert obj.name == "climb"
    assert obj.actif is False


def test_nutrition_product_create_update_response_compat():
    create = NutritionProductCreate(nom="Gel", glucides_g=25, sodium_mg=100, unit_label="sachet")
    assert create.is_reference_excel is False
    upd = NutritionProductUpdate(sodium_mg=120)
    assert upd.nom is None
    resp = NutritionProductResponse(id=1, athlete_id=2, nom="Gel", is_reference_excel=True)
    assert resp.is_reference_excel is True


def test_nutrition_segment_create_update_validation():
    obj = NutritionSegmentCreate(
        duree_estimee_min=60,
        eau_ml=500,
        glucides_g=60,
        sodium_mg=1600,
        target_carbs_g_per_h=60,
        target_water_ml_per_h=500,
        target_sodium_mg_per_h=800,
        is_excel_reference=True,
        nutrition_unit_warning="Unite Excel a confirmer; non recommandation nutritionnelle.",
    )
    assert obj.is_excel_reference is True
    with pytest.raises(ValidationError):
        NutritionSegmentCreate(target_carbs_g_per_h=-1)
    upd = NutritionSegmentUpdate(nutrition_unit_warning="warning")
    assert upd.eau_ml is None


def test_race_strategy_scenario_types_and_defaults():
    assert SCENARIO_TYPES == ["prudent", "equilibre", "ambitieux", "custom"]
    s = RaceStrategyCreate(nom="Prudent", scenario_type="prudent", pace_multiplier=1.1)
    assert s.scenario_type == "prudent"
    assert s.is_selected is False
    custom = RaceStrategyCreate(nom="Ancienne")
    assert custom.scenario_type == "custom"


def test_race_strategy_invalid_values_rejected():
    with pytest.raises(ValidationError):
        RaceStrategyCreate(nom="Bad", scenario_type="fast")
    with pytest.raises(ValidationError):
        RaceStrategyCreate(nom="Bad", pace_multiplier=0)
    with pytest.raises(ValidationError):
        RaceStrategyCreate(nom="Bad", night_slowdown_pct=101)
    with pytest.raises(ValidationError):
        RaceStrategyCreate(nom="Bad", walk_speed_kmh=0)
    with pytest.raises(ValidationError):
        RaceStrategyCreate(nom="Bad", stop_multiplier=6)


def test_race_strategy_update_partial():
    upd = RaceStrategyUpdate(scenario_type="ambitieux", is_selected=True)
    assert upd.nom is None
    assert upd.scenario_type == "ambitieux"
    assert upd.is_selected is True


def test_response_models_accept_new_fields():
    seg = SegmentResponse(
        id=1, roadbook_id=1, checkpoint_amont_id=1, checkpoint_aval_id=2, actif=True,
        name="S1", ord_idx=2, movement_mode="walk", fatigue_score=12.5,
    )
    assert seg.ord_idx == 2
    cp = CheckpointResponse(
        id=1, roadbook_id=1, nom="CP", has_ravitaillement=True,
        assistance_personnelle_autorisee=False, recuperer_sac_possible=False,
        ord_idx=0, barrier_time_min_from_start=120, cum_time_min=90.0,
    )
    assert cp.cum_time_min == 90.0
    strat = RaceStrategyResponse(id=1, roadbook_id=1, nom="Eq", actif=True, scenario_type="equilibre", is_selected=True)
    assert strat.scenario_type == "equilibre"
    nut = NutritionSegmentResponse(id=1, segment_id=1, roadbook_id=1, is_excel_reference=True, nutrition_unit_warning="warn")
    assert nut.roadbook_id == 1
