from __future__ import annotations

from datetime import datetime, timezone
import pytest
from pathlib import Path

from openpyxl import load_workbook

from app.services.strategy_engine import (
    BOURBON_NUTRITION_DEFAULTS,
    CourseInput,
    ScenarioParams,
    SegmentInput,
    compare_scenarios,
    compute_bourbon_nutrition,
    compute_enriched_plan,
    compute_reference_plan,
    excel_serial_days_to_hours,
    excel_serial_days_to_minutes,
    get_default_scenario,
    grade_pct_down,
    grade_pct_up,
    minutes_to_excel_serial_days,
    utpma_gta_coeff_min_per_km,
)


ROOT = Path(__file__).resolve().parents[1]


def _num(v) -> float | None:
    try:
        if v is None:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _load_utpma_segments(max_segments: int | None = None) -> list[SegmentInput]:
    wb = load_workbook(ROOT / "UTPMA.xlsx")
    ws = wb["Feuil1"]
    segments: list[SegmentInput] = []
    # Row 3 = name, row 8 = km, row 11 = D+, row 12 = D-
    for c in range(2, ws.max_column + 1):
        name = ws.cell(3, c).value
        km = _num(ws.cell(8, c).value)
        dplus = _num(ws.cell(11, c).value)
        dminus = _num(ws.cell(12, c).value)
        if name is None or km is None:
            continue
        dplus = float(dplus or 0)
        dminus = float(dminus or 0)
        if km == 0 and dplus == 0 and dminus == 0:
            continue
        segments.append(SegmentInput(name=str(name), distance_km=km, dplus_m=dplus, dminus_m=dminus))
        if max_segments and len(segments) >= max_segments:
            break
    return segments


def _load_gta_segments(max_segments: int | None = None) -> list[SegmentInput]:
    wb = load_workbook(ROOT / "GTA.xlsx")
    ws = wb["Feuil1"]
    segments: list[SegmentInput] = []
    for c in range(2, ws.max_column + 1):
        name = ws.cell(3, c).value
        km = _num(ws.cell(8, c).value)
        dplus = _num(ws.cell(11, c).value)
        dminus = _num(ws.cell(12, c).value)
        if name is None or km is None:
            continue
        dplus = float(dplus or 0)
        dminus = float(dminus or 0)
        if km == 0 and dplus == 0 and dminus == 0:
            continue
        segments.append(SegmentInput(name=str(name), distance_km=km, dplus_m=dplus, dminus_m=dminus))
        if max_segments and len(segments) >= max_segments:
            break
    return segments


def _load_bourbon_segments() -> list[SegmentInput]:
    wb = load_workbook(ROOT / "BOURBON.xlsx")
    ws = wb["Feuil1"]
    segments: list[SegmentInput] = []
    # Row 1 names (cols 2..), row 3 temps estimé, row 6 km, row 7 D+, row 8 D-, row 13 ravitaillement
    for c in range(2, ws.max_column + 1):
        name = ws.cell(1, c).value
        km = ws.cell(6, c).value
        dplus = ws.cell(7, c).value
        dminus = ws.cell(8, c).value
        t = ws.cell(3, c).value
        ravito = ws.cell(13, c).value
        if name is None:
            continue
        km = float(km or 0)
        dplus = float(dplus or 0)
        dminus = float(dminus or 0)
        # explicit time in minutes from Excel time value
        explicit_min = None
        if hasattr(t, "hour"):
            explicit_min = t.hour * 60 + t.minute + t.second / 60
        elif isinstance(t, (int, float)):
            explicit_min = float(t) * 24 * 60
        if km == 0 and dplus == 0 and dminus == 0 and (explicit_min or 0) == 0:
            continue
        segments.append(
            SegmentInput(
                name=str(name),
                distance_km=km,
                dplus_m=dplus,
                dminus_m=dminus,
                explicit_time_min=explicit_min,
                has_aid_station=str(ravito).strip().lower() == "oui",
                aid_station_name=str(name) if str(ravito).strip().lower() == "oui" else None,
            )
        )
    return segments


def test_excel_time_conversion():
    assert excel_serial_days_to_hours(0.5) == 12.0
    assert excel_serial_days_to_minutes(1.0 / 24.0) == 60.0
    assert minutes_to_excel_serial_days(90) == 90 / 1440
    # Bourbon row 3 example: 01:02:00 = 62 min
    assert abs(excel_serial_days_to_minutes((1 * 60 + 2) / 1440) - 62.0) < 1e-9


def test_grade_and_coeff_thresholds_utpma_gta():
    # thresholds follow observed formula: <3, <5, <=9, else
    assert utpma_gta_coeff_min_per_km(0) == 6.75
    assert utpma_gta_coeff_min_per_km(2.99) == 6.75
    assert utpma_gta_coeff_min_per_km(3.0) == 7.25
    assert utpma_gta_coeff_min_per_km(4.99) == 7.25
    assert utpma_gta_coeff_min_per_km(5.0) == 9.0
    assert utpma_gta_coeff_min_per_km(9.0) == 9.0
    assert utpma_gta_coeff_min_per_km(9.01) == 12.0
    # grade formula
    assert abs(grade_pct_up(10, 500) - 5.0) < 1e-9  # 500m over 10km = 5%
    assert abs(grade_pct_down(10, 300) - 3.0) < 1e-9
    assert grade_pct_up(0, 100) == 0.0


def test_utpma_reference_reproduces_formula():
    segments = _load_utpma_segments()
    assert len(segments) >= 25  # real file has ~30
    course = CourseInput(name="UTPMA", start_time=datetime(2027, 5, 1, 23, 0, tzinfo=timezone.utc), segments=segments)
    plan = compute_reference_plan(course, get_default_scenario("equilibre"))
    # Check a known formula case from first real climb segment (5K in sample had 0.1km/0 d+; find first with d+)
    seg = next(s for s in plan["segments"] if s["distance_km"] > 0)
    expected_grade = (seg["dplus_m"] / seg["distance_km"]) * 100.0 / 1000.0
    assert abs(seg["grade_up_pct"] - expected_grade) < 1e-9
    coeff = utpma_gta_coeff_min_per_km(expected_grade)
    assert abs(seg["coeff_min_per_km"] - coeff) < 1e-9
    assert abs(seg["time_min"] - coeff * seg["distance_km"]) < 1e-9
    # cumulative checks
    assert abs(plan["distance_km"] - sum(s["distance_km"] for s in plan["segments"])) < 1e-6
    assert abs(plan["dplus_m"] - sum(s["dplus_m"] for s in plan["segments"])) < 1e-6
    assert abs(plan["dminus_m"] - sum(s["dminus_m"] for s in plan["segments"])) < 1e-6
    assert abs(plan["total_time_min"] - sum(s["segment_total_min"] for s in plan["segments"])) < 1e-6
    # monotonic cumulative
    cum = 0.0
    for s in plan["segments"]:
        cum += s["segment_total_min"]
        assert abs(s["cum_time_min"] - cum) < 1e-6


def test_gta_reference_reproduces_formula():
    segments = _load_gta_segments()
    assert len(segments) >= 20
    course = CourseInput(name="GTA", start_time=datetime(2027, 9, 1, 3, 30, tzinfo=timezone.utc), segments=segments)
    plan = compute_reference_plan(course, get_default_scenario("equilibre"))
    assert plan["mode"] == "A_reference_excel"
    seg = next(s for s in plan["segments"] if s["distance_km"] > 0)
    coeff = utpma_gta_coeff_min_per_km(seg["grade_up_pct"])
    assert abs(seg["time_min"] - coeff * seg["distance_km"]) < 1e-9
    assert abs(plan["total_time_min"] - sum(s["segment_total_min"] for s in plan["segments"])) < 1e-6


def test_bourbon_reference_uses_explicit_times_and_nutrition():
    segments = _load_bourbon_segments()
    assert len(segments) >= 10
    assert all(s.explicit_time_min is not None for s in segments)
    course = CourseInput(name="BOURBON", segments=segments)
    plan = compute_reference_plan(course, get_default_scenario("equilibre"))
    expected = sum(s.explicit_time_min for s in segments)
    assert abs(plan["total_time_min"] - expected) < 1e-6
    nut = compute_bourbon_nutrition(plan["total_time_min"])
    hours = plan["total_time_min"] / 60.0
    assert abs(nut["water_ml"] - hours * 500) < 1e-6
    assert abs(nut["carbs_g"] - hours * 60) < 1e-6
    assert abs(nut["sodium_g"] - hours * 1.6) < 1e-6
    assert any(s["has_aid_station"] for s in plan["segments"])


def test_three_scenarios_comparable_and_ordered():
    segments = _load_utpma_segments(max_segments=10)
    course = CourseInput(name="UTPMA", start_time=datetime(2027, 5, 1, 6, 0, tzinfo=timezone.utc), segments=segments)
    cmp = compare_scenarios(course, mode="B")
    names = [s["scenario"] for s in cmp["scenarios"]]
    assert names == ["prudent", "equilibre", "ambitieux"]
    totals = {s["scenario"]: s["total_time_min"] for s in cmp["scenarios"]}
    assert totals["prudent"] > totals["equilibre"] > totals["ambitieux"]
    assert cmp["fastest_to_slowest"][0] == "ambitieux"
    assert cmp["delta_min_vs_equilibre"]["equilibre"] == 0
    assert len({len(s["segments"]) for s in cmp["scenarios"]}) == 1


def test_fatigue_increases_time_progressively():
    segs = [SegmentInput(name=f"S{i}", distance_km=5, dplus_m=200, dminus_m=50) for i in range(6)]
    course = CourseInput(name="Test", segments=segs)
    no_fatigue = ScenarioParams(name="equilibre", pace_multiplier=1.0, fatigue_enabled=False, night_enabled=False, walk_enabled=False)
    fatigue = ScenarioParams(name="equilibre", pace_multiplier=1.0, fatigue_enabled=True, fatigue_base_pct_per_hour=3.0, fatigue_dplus_pct_per_1000m=1.0, night_enabled=False, walk_enabled=False)
    p0 = compute_enriched_plan(course, no_fatigue)
    p1 = compute_enriched_plan(course, fatigue)
    assert p1["total_time_min"] > p0["total_time_min"]
    assert p1["segments"][0]["fatigue_factor"] == 1.0
    assert p1["segments"][-1]["fatigue_factor"] > p1["segments"][1]["fatigue_factor"]


def test_walk_and_run_modes():
    segs = [SegmentInput(name="steep", distance_km=1.0, dplus_m=200, dminus_m=0)]  # 20% grade
    course = CourseInput(name="Test", segments=segs)
    no_walk = ScenarioParams(name="equilibre", pace_multiplier=1.0, fatigue_enabled=False, night_enabled=False, walk_enabled=False)
    walk = ScenarioParams(name="equilibre", pace_multiplier=1.0, fatigue_enabled=False, night_enabled=False, walk_enabled=True, walk_grade_up_pct_threshold=15.0, walk_speed_kmh=4.0)
    p_run = compute_enriched_plan(course, no_walk)
    p_walk = compute_enriched_plan(course, walk)
    assert p_walk["segments"][0]["mode"] == "walk"
    assert p_run["segments"][0]["mode"] == "run"
    assert p_walk["segments"][0]["adjusted_moving_time_min"] >= p_walk["segments"][0]["walk_details"]["walk_time_min"] - 1e-9


def test_night_factor_applied_by_start_time_window():
    segs = [SegmentInput(name="S1", distance_km=10, dplus_m=0, dminus_m=0), SegmentInput(name="S2", distance_km=10, dplus_m=0, dminus_m=0)]
    course = CourseInput(name="Night", start_time=datetime(2027, 1, 1, 23, 0, tzinfo=timezone.utc), segments=segs)
    params = ScenarioParams(name="equilibre", pace_multiplier=1.0, fatigue_enabled=False, night_enabled=True, night_slowdown_pct=10.0, night_start_hour=21, night_end_hour=6, walk_enabled=False)
    plan = compute_enriched_plan(course, params)
    assert plan["segments"][0]["night_factor"] > 1.0
    assert plan["segments"][1]["night_factor"] > 1.0
    p2 = compute_enriched_plan(course, ScenarioParams(name="equilibre", pace_multiplier=1.0, fatigue_enabled=False, night_enabled=False, walk_enabled=False))
    assert plan["total_time_min"] > p2["total_time_min"]


def test_stops_and_barriers():
    segs = [
        SegmentInput(name="A", distance_km=10, dplus_m=100, dminus_m=0, has_aid_station=True, planned_stop_min=5, barrier_time_min_from_start=120),
        SegmentInput(name="B", distance_km=10, dplus_m=100, dminus_m=0, has_aid_station=False, planned_stop_min=0, barrier_time_min_from_start=30),
    ]
    course = CourseInput(name="Barriers", segments=segs)
    params = ScenarioParams(name="equilibre", pace_multiplier=1.0, fatigue_enabled=False, night_enabled=False, walk_enabled=False, stop_min_per_aid_station=3, stop_multiplier=1.0)
    plan = compute_enriched_plan(course, params)
    assert plan["segments"][0]["stop_min"] == 8.0
    assert plan["segments"][0]["barrier_status"] == "ok"
    assert plan["segments"][1]["barrier_status"] == "over_barrier"
    assert plan["segments"][1]["barrier_margin_min"] < 0


def test_missing_data_and_edge_cases():
    course = CourseInput(name="Edge", segments=[SegmentInput(name="empty", distance_km=0, dplus_m=0, dminus_m=0)])
    plan = compute_reference_plan(course, get_default_scenario("equilibre"))
    assert plan["total_time_min"] == 0
    assert plan["segments"][0]["grade_up_pct"] == 0
    course2 = CourseInput(name="NoStart", segments=[SegmentInput(name="S1", distance_km=5, dplus_m=100)])
    plan2 = compute_enriched_plan(course2, get_default_scenario("prudent"))
    assert plan2["segments"][0]["eta"] is None
    assert plan2["segments"][0]["eta_hhmm_from_start"] != ""


def test_a_vs_b_no_factors_equals_reference_moving_time():
    segments = _load_utpma_segments(max_segments=5)
    course = CourseInput(name="UTPMA", segments=segments)
    params = ScenarioParams(name="equilibre", pace_multiplier=1.0, fatigue_enabled=False, night_enabled=False, walk_enabled=False, stop_multiplier=1.0, stop_min_per_aid_station=0)
    a = compute_reference_plan(course, params)
    b = compute_enriched_plan(course, params)
    assert abs(a["total_moving_time_min"] - b["total_moving_time_min"]) < 1e-6
    assert abs(a["total_time_min"] - b["total_time_min"]) < 1e-6


def test_decision_a_b_applies_pace_multiplier_to_explicit_times_but_a_unchanged():
    # Bourbon-like explicit times: A must stay identical; B must differ by scenario.
    segments = [
        SegmentInput(name="S1", distance_km=10, dplus_m=100, dminus_m=50, explicit_time_min=60),
        SegmentInput(name="S2", distance_km=10, dplus_m=100, dminus_m=50, explicit_time_min=60),
    ]
    course = CourseInput(name="Bourbon-like", segments=segments)
    a = compare_scenarios(course, mode="A")
    b = compare_scenarios(course, mode="B")
    # A unchanged/fixed (Excel reference never modified)
    assert [s["total_time_min"] for s in a["scenarios"]] == [120.0, 120.0, 120.0]
    # B differs (pace multiplier applies to explicit times too) and remains ordered.
    totals = {s["scenario"]: s["total_time_min"] for s in b["scenarios"]}
    assert totals["prudent"] > totals["equilibre"] > totals["ambitieux"]
    # B is enriched (fatigue/night/walk factors may apply), so not identical to raw A.
    assert totals["equilibre"] >= 120.0


def test_bourbon_nutrition_reference_has_warning_metadata():
    nutrition = compute_bourbon_nutrition(80.0)  # 1h20
    assert nutrition["water_ml"] == pytest.approx(500.0 * (80.0 / 60.0), rel=1e-9)
    assert nutrition["carbs_g"] == pytest.approx(60.0 * (80.0 / 60.0), rel=1e-9)
    assert nutrition["sodium_g"] == pytest.approx(1.6 * (80.0 / 60.0), rel=1e-9)
    assert nutrition["is_excel_reference"] is True
    assert "recommandation nutritionnelle" in nutrition["nutrition_unit_warning"].lower()
    assert "confirmer" in nutrition["nutrition_unit_warning"].lower()
