"""Strategy calculation engine (pure, deterministic, testable).

A = Excel-reference calculations (reproduce observed workbook formulas).
B = Enriched forecast model (explicit/configurable factors).

No DB, no API, no UI dependencies.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal, Optional

ScenarioName = Literal["prudent", "equilibre", "ambitieux"]
MovementMode = Literal["run", "walk", "mixed"]

# Observed UTPMA/GTA slope buckets (formula thresholds) and coefficients (min/km).
# Labels in sheet: <2%, <5%, 5<>10%, >10% but formulas use: <3, <5, <=9, else.
UTPMA_GTA_BUCKETS = [
    {"name": "pente_lt_3", "label_sheet": "Pente <2%", "condition": "grade_up_pct < 3", "coeff_min_per_km": 6.75},
    {"name": "pente_lt_5", "label_sheet": "Pente <5%", "condition": "3 <= grade_up_pct < 5", "coeff_min_per_km": 7.25},
    {"name": "pente_5_10", "label_sheet": "Pente 5<>10%", "condition": "5 <= grade_up_pct <= 9", "coeff_min_per_km": 9.0},
    {"name": "pente_gt_10", "label_sheet": "Pente >10%", "condition": "grade_up_pct > 9", "coeff_min_per_km": 12.0},
]

BOURBON_NUTRITION_DEFAULTS = {
    "water_ml_per_h": 500.0,
    "carbs_g_per_h": 60.0,
    "sodium_g_per_h": 1.6,
}


def excel_serial_days_to_minutes(serial_days: float) -> float:
    """Excel time serial (day fraction) -> minutes."""
    return float(serial_days) * 24.0 * 60.0


def excel_serial_days_to_hours(serial_days: float) -> float:
    """Excel time serial (day fraction) -> hours."""
    return float(serial_days) * 24.0


def minutes_to_excel_serial_days(minutes: float) -> float:
    """Minutes -> Excel day serial fraction."""
    return float(minutes) / 1440.0


def hours_to_excel_serial_days(hours: float) -> float:
    return float(hours) / 24.0


def grade_pct_up(distance_km: float, dplus_m: float) -> float:
    """UTPMA/GTA observed formula: D+ / Km * 100 / 1000 (== D+/(Km*10))."""
    if distance_km <= 0:
        return 0.0
    return (float(dplus_m) / float(distance_km)) * 100.0 / 1000.0


def grade_pct_down(distance_km: float, dminus_m: float) -> float:
    """UTPMA/GTA observed formula: D- / Km * 100 / 1000."""
    if distance_km <= 0:
        return 0.0
    return (float(dminus_m) / float(distance_km)) * 100.0 / 1000.0


SLOPE_BUCKET_KEYS = ("lt3", "b3_6", "b6_10", "b10_15", "b15_plus")
SLOPE_BUCKET_LABELS = {
    "lt3": "< 3%",
    "b3_6": "3-6%",
    "b6_10": "6-10%",
    "b10_15": "10-15%",
    "b15_plus": "> 15%",
}
DEFAULT_COEFFS_UP = {"lt3": 6.75, "b3_6": 7.5, "b6_10": 9.5, "b10_15": 12.0, "b15_plus": 15.0}
DEFAULT_COEFFS_DESC = {"lt3": 5.5, "b3_6": 6.0, "b6_10": 7.0, "b10_15": 9.0, "b15_plus": 11.0}


def _normalize_slope_coeffs(raw: Optional[dict[str, float]], defaults: dict[str, float]) -> dict[str, float]:
    c = dict(defaults)
    if not raw:
        return c
    # migration douce depuis anciens seaux (<3,3-5,5-9,>9)
    legacy = {
        "lt3": raw.get("lt3"),
        "b3_6": raw.get("b3_6", raw.get("lt5")),
        "b6_10": raw.get("b6_10", raw.get("le9")),
        "b10_15": raw.get("b10_15", raw.get("gt9")),
        "b15_plus": raw.get("b15_plus", raw.get("gt15", raw.get("gt9"))),
    }
    for k, v in legacy.items():
        if v is None:
            continue
        try:
            fv = float(v)
            if fv > 0:
                c[k] = fv
        except Exception:
            pass
    return c


def _slope_bucket(grade_pct_value: float) -> str:
    g = float(grade_pct_value)
    if g < 3:
        return "lt3"
    if g < 6:
        return "b3_6"
    if g < 10:
        return "b6_10"
    if g < 15:
        return "b10_15"
    return "b15_plus"


def utpma_gta_coeff_min_per_km(grade_up_pct_value: float, coeffs: Optional[dict[str, float]] = None) -> float:
    """Return min/km coefficient using 5 slope buckets (<3,3-6,6-10,10-15,>15)."""
    c = _normalize_slope_coeffs(coeffs, DEFAULT_COEFFS_UP)
    return float(c[_slope_bucket(grade_up_pct_value)])


def utpma_gta_coeff_desc_min_per_km(grade_down_pct_value: float, coeffs: Optional[dict[str, float]] = None) -> float:
    """Return min/km coefficient for downhill using 5 slope buckets (D-%)."""
    c = _normalize_slope_coeffs(coeffs, DEFAULT_COEFFS_DESC)
    return float(c[_slope_bucket(grade_down_pct_value)])


def select_slope_coeff(grade_up: float, grade_down: float, coeffs_up: Optional[dict[str, float]] = None, coeffs_desc: Optional[dict[str, float]] = None) -> tuple[float, str, str]:
    """Select pace coeff by slope direction.

    Returns (coeff_min_per_km, direction, bucket).
    Direction is 'up' (or flat) by default to preserve existing behavior.
    Uses downhill coeffs only when descent grade dominates and is >= 3%.
    """
    up = float(grade_up)
    down = float(grade_down)
    if down >= 3 and down > up:
        bucket = _slope_bucket(down)
        return utpma_gta_coeff_desc_min_per_km(down, coeffs_desc), "desc", bucket
    bucket = _slope_bucket(up)
    return utpma_gta_coeff_min_per_km(up, coeffs_up), "up", bucket


@dataclass
class SegmentInput:
    name: str
    distance_km: float
    dplus_m: float = 0.0
    dminus_m: float = 0.0
    explicit_time_min: Optional[float] = None  # Bourbon/manual reference
    altitude_start_m: Optional[float] = None
    altitude_end_m: Optional[float] = None
    terrain: Optional[str] = None
    has_aid_station: bool = False
    aid_station_name: Optional[str] = None
    barrier_time_min_from_start: Optional[float] = None
    planned_stop_min: float = 0.0


@dataclass
class CourseInput:
    name: str
    start_time: Optional[datetime] = None
    segments: list[SegmentInput] = field(default_factory=list)
    distance_km: Optional[float] = None
    dplus_m: Optional[float] = None
    dminus_m: Optional[float] = None
    time_limit_min: Optional[float] = None


@dataclass
class ScenarioParams:
    name: ScenarioName = "equilibre"
    # A/reference
    coeffs_min_per_km: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_COEFFS_UP))
    coeffs_desc_min_per_km: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_COEFFS_DESC))
    pace_multiplier: float = 1.0  # 1.0 = reference; >1 slower, <1 faster
    use_explicit_time_when_present: bool = True
    # B/enriched
    fatigue_enabled: bool = True
    fatigue_base_pct_per_hour: float = 0.0
    fatigue_dplus_pct_per_1000m: float = 0.0
    night_enabled: bool = False
    night_slowdown_pct: float = 0.0
    night_start_hour: int = 21
    night_end_hour: int = 6
    terrain_enabled: bool = False
    terrain_slowdown_pct: dict[str, float] = field(default_factory=dict)
    walk_enabled: bool = False
    walk_grade_up_pct_threshold: Optional[float] = None
    walk_speed_kmh: float = 4.0
    stop_min_per_aid_station: float = 0.0
    stop_multiplier: float = 1.0
    target_finish_min: Optional[float] = None


DEFAULT_SCENARIOS: dict[ScenarioName, ScenarioParams] = {
    "prudent": ScenarioParams(
        name="prudent",
        pace_multiplier=1.10,
        fatigue_enabled=True,
        fatigue_base_pct_per_hour=2.0,
        fatigue_dplus_pct_per_1000m=1.0,
        night_enabled=True,
        night_slowdown_pct=8.0,
        walk_enabled=True,
        walk_grade_up_pct_threshold=12.0,
        walk_speed_kmh=4.0,
        stop_multiplier=1.15,
    ),
    "equilibre": ScenarioParams(
        name="equilibre",
        pace_multiplier=1.00,
        fatigue_enabled=True,
        fatigue_base_pct_per_hour=1.2,
        fatigue_dplus_pct_per_1000m=0.6,
        night_enabled=True,
        night_slowdown_pct=5.0,
        walk_enabled=True,
        walk_grade_up_pct_threshold=15.0,
        walk_speed_kmh=4.2,
        stop_multiplier=1.00,
    ),
    "ambitieux": ScenarioParams(
        name="ambitieux",
        pace_multiplier=0.93,
        fatigue_enabled=True,
        fatigue_base_pct_per_hour=0.8,
        fatigue_dplus_pct_per_1000m=0.3,
        night_enabled=True,
        night_slowdown_pct=3.0,
        walk_enabled=True,
        walk_grade_up_pct_threshold=18.0,
        walk_speed_kmh=4.5,
        stop_multiplier=0.90,
    ),
}


def _is_night(dt: datetime, start_hour: int, end_hour: int) -> bool:
    h = dt.hour + dt.minute / 60.0
    if start_hour == end_hour:
        return False
    if start_hour < end_hour:
        return start_hour <= h < end_hour
    # window crosses midnight (e.g. 21 -> 6)
    return h >= start_hour or h < end_hour


def _safe_num(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _fmt_hhmm(minutes_from_start: float) -> str:
    total = int(round(minutes_from_start))
    h = total // 60
    m = total % 60
    return f"{h:02d}:{m:02d}"


def compute_reference_segment(segment: SegmentInput, params: ScenarioParams) -> dict[str, Any]:
    """A: Excel-reference segment calculation (no fatigue/night/terrain)."""
    distance_km = max(0.0, _safe_num(segment.distance_km))
    dplus_m = max(0.0, _safe_num(segment.dplus_m))
    dminus_m = max(0.0, _safe_num(segment.dminus_m))
    grade_up = grade_pct_up(distance_km, dplus_m)
    grade_down = grade_pct_down(distance_km, dminus_m)

    formula = "explicit_time" if (params.use_explicit_time_when_present and segment.explicit_time_min is not None) else "utpma_gta_slope"
    slope_direction = "up"
    slope_bucket = "lt3"
    if formula == "explicit_time":
        base_time_min = max(0.0, _safe_num(segment.explicit_time_min))
        coeff = None
        pace_min_per_km = (base_time_min / distance_km) if distance_km > 0 else 0.0
    else:
        coeff, slope_direction, slope_bucket = select_slope_coeff(grade_up, grade_down, params.coeffs_min_per_km, params.coeffs_desc_min_per_km)
        pace_min_per_km = coeff * params.pace_multiplier
        base_time_min = pace_min_per_km * distance_km

    speed_kmh = (distance_km / (base_time_min / 60.0)) if base_time_min > 0 else 0.0
    return {
        "name": segment.name,
        "distance_km": distance_km,
        "dplus_m": dplus_m,
        "dminus_m": dminus_m,
        "grade_up_pct": grade_up,
        "grade_down_pct": grade_down,
        "formula": formula,
        "slope_direction": slope_direction,
        "slope_bucket": slope_bucket,
        "coeff_min_per_km": coeff,
        "pace_min_per_km": pace_min_per_km,
        "time_min": base_time_min,
        "speed_kmh": speed_kmh,
        "has_aid_station": bool(segment.has_aid_station),
        "aid_station_name": segment.aid_station_name,
        "planned_stop_min": max(0.0, _safe_num(segment.planned_stop_min)),
        "barrier_time_min_from_start": segment.barrier_time_min_from_start,
    }


def compute_reference_plan(course: CourseInput, scenario: ScenarioParams) -> dict[str, Any]:
    """A: Excel-reference plan (cumulative, deterministic)."""
    segments_out: list[dict[str, Any]] = []
    cum_distance = cum_dplus = cum_dminus = cum_time = 0.0
    for seg in course.segments:
        r = compute_reference_segment(seg, scenario)
        stop_min = r["planned_stop_min"]
        segment_total = r["time_min"] + stop_min
        cum_distance += r["distance_km"]
        cum_dplus += r["dplus_m"]
        cum_dminus += r["dminus_m"]
        cum_time += segment_total
        eta_dt = (course.start_time + timedelta(minutes=cum_time)) if course.start_time else None
        segments_out.append({
            **r,
            "stop_min": stop_min,
            "segment_total_min": segment_total,
            "cum_distance_km": cum_distance,
            "cum_dplus_m": cum_dplus,
            "cum_dminus_m": cum_dminus,
            "cum_time_min": cum_time,
            "cum_moving_time_min": cum_time - sum(s["stop_min"] for s in segments_out) - stop_min,
            "eta": eta_dt.isoformat() if eta_dt else None,
            "eta_hhmm_from_start": _fmt_hhmm(cum_time),
        })
    # recompute moving cum cleanly
    moving = 0.0
    for s in segments_out:
        moving += s["time_min"]
        s["cum_moving_time_min"] = moving
    return {
        "mode": "A_reference_excel",
        "course_name": course.name,
        "scenario": scenario.name,
        "start_time": course.start_time.isoformat() if course.start_time else None,
        "distance_km": cum_distance,
        "dplus_m": cum_dplus,
        "dminus_m": cum_dminus,
        "total_time_min": cum_time,
        "total_moving_time_min": moving,
        "total_stop_min": cum_time - moving,
        "segments": segments_out,
        "assumptions": [
            "A reproduces observed workbook formulas (UTPMA/GTA slope buckets + explicit-time mode).",
            "Slope uses D+% = D+ / Km * 100 / 1000 (observed formula).",
            "UTPMA/GTA thresholds used as coded: <3, <5, <=9, else (labels differ: <2,<5,5<>10,>10).",
            "No fatigue/night/terrain multipliers in mode A.",
        ],
    }


def _fatigue_factor(cum_moving_hours: float, cum_dplus_m: float, params: ScenarioParams) -> float:
    """Return multiplicative factor (>=1). Applied once on base segment time."""
    if not params.fatigue_enabled:
        return 1.0
    pct = 0.0
    pct += max(0.0, params.fatigue_base_pct_per_hour) * max(0.0, cum_moving_hours)
    pct += max(0.0, params.fatigue_dplus_pct_per_1000m) * (max(0.0, cum_dplus_m) / 1000.0)
    return 1.0 + (pct / 100.0)


def _terrain_factor(segment: SegmentInput, params: ScenarioParams) -> tuple[float, str | None]:
    if not params.terrain_enabled or not segment.terrain:
        return 1.0, None
    key = str(segment.terrain).strip().lower()
    pct = params.terrain_slowdown_pct.get(key)
    if pct is None:
        return 1.0, None
    return 1.0 + (float(pct) / 100.0), key


def _night_factor(current_dt: Optional[datetime], params: ScenarioParams) -> float:
    if not params.night_enabled or current_dt is None:
        return 1.0
    if _is_night(current_dt, params.night_start_hour, params.night_end_hour):
        return 1.0 + (max(0.0, params.night_slowdown_pct) / 100.0)
    return 1.0


def _walk_adjustment(segment: SegmentInput, base_time_min: float, grade_up: float, params: ScenarioParams) -> tuple[float, MovementMode, dict[str, Any]]:
    """Optional walk/run adjustment. Returns (adjusted_time_min, mode, details).

    Rule (explicit): if walk enabled and grade_up >= threshold, use walk speed on that segment.
    Conservative: take max(walk_time, base_time) to avoid making steep climbs unrealistically fast.
    """
    details = {"applied": False}
    if not params.walk_enabled or params.walk_grade_up_pct_threshold is None:
        return base_time_min, "run", details
    if grade_up < float(params.walk_grade_up_pct_threshold):
        return base_time_min, "run", details
    speed = max(0.1, float(params.walk_speed_kmh))
    walk_time_min = (max(0.0, segment.distance_km) / speed) * 60.0
    details = {
        "applied": True,
        "threshold_grade_up_pct": float(params.walk_grade_up_pct_threshold),
        "walk_speed_kmh": speed,
        "walk_time_min": walk_time_min,
        "base_time_min": base_time_min,
    }
    adjusted = max(base_time_min, walk_time_min)
    return adjusted, "walk", details


def compute_enriched_plan(course: CourseInput, scenario: ScenarioParams) -> dict[str, Any]:
    """B: Enriched forecast plan.

    Applies factors on top of A reference segment time. No double counting:
    - fatigue_factor is computed from cumulated moving time/D+ BEFORE adding current segment.
    - night_factor is computed from current ETA at segment start.
    - terrain_factor is per segment.
    - walk adjustment produces a base-for-segment then fatigue/night/terrain multipliers
      are applied once to that base.
    - stops are added once.
    """
    segments_out: list[dict[str, Any]] = []
    cum_distance = cum_dplus = cum_dminus = 0.0
    cum_moving_min = 0.0
    cum_total_min = 0.0
    cum_stops_min = 0.0

    for seg in course.segments:
        ref = compute_reference_segment(seg, scenario)
        start_elapsed_min = cum_total_min
        start_dt = (course.start_time + timedelta(minutes=start_elapsed_min)) if course.start_time else None

        fatigue_factor = _fatigue_factor(cum_moving_min / 60.0, cum_dplus, scenario)
        night_factor = _night_factor(start_dt, scenario)
        terrain_factor, terrain_key = _terrain_factor(seg, scenario)
        walk_time_min, mode, walk_details = _walk_adjustment(seg, ref["time_min"], ref["grade_up_pct"], scenario)

        adjusted_moving_min = walk_time_min * fatigue_factor * night_factor * terrain_factor
        base_stop = max(0.0, _safe_num(seg.planned_stop_min))
        aid_stop = max(0.0, scenario.stop_min_per_aid_station) if seg.has_aid_station else 0.0
        stop_min = (base_stop + aid_stop) * max(0.0, scenario.stop_multiplier)
        segment_total_min = adjusted_moving_min + stop_min

        cum_distance += ref["distance_km"]
        cum_dplus += ref["dplus_m"]
        cum_dminus += ref["dminus_m"]
        cum_moving_min += adjusted_moving_min
        cum_stops_min += stop_min
        cum_total_min += segment_total_min

        barrier = seg.barrier_time_min_from_start
        barrier_margin_min = (float(barrier) - cum_total_min) if barrier is not None else None
        barrier_status = None
        if barrier_margin_min is not None:
            barrier_status = "ok" if barrier_margin_min >= 0 else "over_barrier"

        eta_dt = (course.start_time + timedelta(minutes=cum_total_min)) if course.start_time else None
        segments_out.append({
            **ref,
            "mode": mode,
            "base_time_min": ref["time_min"],
            "walk_details": walk_details,
            "fatigue_factor": fatigue_factor,
            "night_factor": night_factor,
            "terrain_factor": terrain_factor,
            "terrain_key": terrain_key,
            "adjusted_moving_time_min": adjusted_moving_min,
            "stop_min": stop_min,
            "segment_total_min": segment_total_min,
            "cum_distance_km": cum_distance,
            "cum_dplus_m": cum_dplus,
            "cum_dminus_m": cum_dminus,
            "cum_moving_time_min": cum_moving_min,
            "cum_stop_min": cum_stops_min,
            "cum_time_min": cum_total_min,
            "eta": eta_dt.isoformat() if eta_dt else None,
            "eta_hhmm_from_start": _fmt_hhmm(cum_total_min),
            "barrier_time_min_from_start": barrier,
            "barrier_margin_min": barrier_margin_min,
            "barrier_status": barrier_status,
            "factors_applied": {
                "fatigue": scenario.fatigue_enabled,
                "night": scenario.night_enabled and night_factor != 1.0,
                "terrain": terrain_factor != 1.0,
                "walk": mode == "walk",
                "stops": stop_min > 0,
            },
        })

    return {
        "mode": "B_enriched_forecast",
        "course_name": course.name,
        "scenario": scenario.name,
        "start_time": course.start_time.isoformat() if course.start_time else None,
        "distance_km": cum_distance,
        "dplus_m": cum_dplus,
        "dminus_m": cum_dminus,
        "total_time_min": cum_total_min,
        "total_moving_time_min": cum_moving_min,
        "total_stop_min": cum_stops_min,
        "segments": segments_out,
        "assumptions": [
            "B starts from A reference segment time (Excel formula or explicit time).",
            "Fatigue factor = 1 + fatigue_base_pct_per_hour*elapsed_hours + fatigue_dplus_pct_per_1000m*(cum_dplus/1000).",
            "Night factor applied when segment start time is in night window.",
            "Terrain factor applied by terrain key when enabled.",
            "Walk adjustment applies only above configured uphill grade threshold and uses max(walk_time, base_time).",
            "Factors are multiplied once on segment base moving time (no double counting).",
            "Stops are added once (planned stop + aid-station stop) * stop_multiplier.",
            "This is an explainable estimate, not a physiological measurement.",
        ],
        "parameters": {
            "pace_multiplier": scenario.pace_multiplier,
            "coeffs_min_per_km": dict(scenario.coeffs_min_per_km),
            "coeffs_desc_min_per_km": dict(scenario.coeffs_desc_min_per_km),
            "fatigue_base_pct_per_hour": scenario.fatigue_base_pct_per_hour,
            "fatigue_dplus_pct_per_1000m": scenario.fatigue_dplus_pct_per_1000m,
            "night_enabled": scenario.night_enabled,
            "night_slowdown_pct": scenario.night_slowdown_pct,
            "night_window": [scenario.night_start_hour, scenario.night_end_hour],
            "walk_enabled": scenario.walk_enabled,
            "walk_grade_up_pct_threshold": scenario.walk_grade_up_pct_threshold,
            "walk_speed_kmh": scenario.walk_speed_kmh,
            "stop_min_per_aid_station": scenario.stop_min_per_aid_station,
            "stop_multiplier": scenario.stop_multiplier,
        },
    }


def get_default_scenario(name: ScenarioName) -> ScenarioParams:
    base = DEFAULT_SCENARIOS[name]
    # return a copy to avoid accidental mutation of defaults
    return ScenarioParams(
        name=base.name,
        coeffs_min_per_km=dict(base.coeffs_min_per_km),
        pace_multiplier=base.pace_multiplier,
        use_explicit_time_when_present=base.use_explicit_time_when_present,
        fatigue_enabled=base.fatigue_enabled,
        fatigue_base_pct_per_hour=base.fatigue_base_pct_per_hour,
        fatigue_dplus_pct_per_1000m=base.fatigue_dplus_pct_per_1000m,
        night_enabled=base.night_enabled,
        night_slowdown_pct=base.night_slowdown_pct,
        night_start_hour=base.night_start_hour,
        night_end_hour=base.night_end_hour,
        terrain_enabled=base.terrain_enabled,
        terrain_slowdown_pct=dict(base.terrain_slowdown_pct),
        walk_enabled=base.walk_enabled,
        walk_grade_up_pct_threshold=base.walk_grade_up_pct_threshold,
        walk_speed_kmh=base.walk_speed_kmh,
        stop_min_per_aid_station=base.stop_min_per_aid_station,
        stop_multiplier=base.stop_multiplier,
        target_finish_min=base.target_finish_min,
    )


def compare_scenarios(course: CourseInput, scenarios: Optional[list[ScenarioParams]] = None, mode: Literal["A", "B"] = "B") -> dict[str, Any]:
    """Compare 3 scenarios on the same course/segments."""
    if scenarios is None:
        scenarios = [get_default_scenario("prudent"), get_default_scenario("equilibre"), get_default_scenario("ambitieux")]
    results = []
    for sc in scenarios:
        plan = compute_reference_plan(course, sc) if mode == "A" else compute_enriched_plan(course, sc)
        results.append({
            "scenario": sc.name,
            "total_time_min": plan["total_time_min"],
            "total_moving_time_min": plan.get("total_moving_time_min"),
            "total_stop_min": plan.get("total_stop_min"),
            "distance_km": plan["distance_km"],
            "dplus_m": plan["dplus_m"],
            "dminus_m": plan["dminus_m"],
            "segments": plan["segments"],
            "parameters": plan.get("parameters"),
            "assumptions": plan.get("assumptions", []),
        })
    # comparison summary
    by_name = {r["scenario"]: r for r in results}
    order = [r["scenario"] for r in sorted(results, key=lambda x: x["total_time_min"])]
    return {
        "mode": "A_reference_excel" if mode == "A" else "B_enriched_forecast",
        "course_name": course.name,
        "start_time": course.start_time.isoformat() if course.start_time else None,
        "scenarios": results,
        "fastest_to_slowest": order,
        "delta_min_vs_equilibre": {
            name: (r["total_time_min"] - by_name["equilibre"]["total_time_min"]) if "equilibre" in by_name else None
            for name, r in by_name.items()
        },
    }


NUTRITION_EXCEL_WARNING = (
    "Reproduction de formule Excel (BOURBON): valeurs de reference, unite sodium telle qu'observee dans le classeur ('gr/h'). "
    "A confirmer metier; ne pas presenter comme recommandation nutritionnelle/medicale validee."
)


def compute_bourbon_nutrition(
    total_time_min: float,
    water_ml_per_h: float = 500.0,
    carbs_g_per_h: float = 60.0,
    sodium_g_per_h: float = 1.6,
) -> dict[str, Any]:
    """Bourbon-observed nutrition formulas: (time_h) * rate.

    Important: reproduces observed Excel formula only. NOT a validated nutrition prescription.
    Sodium unit follows workbook label ('gr').
    """
    hours = max(0.0, float(total_time_min)) / 60.0
    return {
        "hours": hours,
        "water_ml": hours * float(water_ml_per_h),
        "carbs_g": hours * float(carbs_g_per_h),
        "sodium_g": hours * float(sodium_g_per_h),
        "is_excel_reference": True,
        "nutrition_unit_warning": NUTRITION_EXCEL_WARNING,
    }
