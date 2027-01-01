"""Strategy orchestration service (Lot B3).

Bridges DB roadbook data and the pure strategy_engine.
No frontend/API concerns here.
"""
from __future__ import annotations

from datetime import datetime, timezone
import time
from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sport import (
    Checkpoint,
    NutritionSegment, NutritionProduct,
    RaceStrategy,
    Roadbook,
    Segment,
    SportActivity,
    SportAthlete,
    SportGoal,
)
from app.services.strategy_engine import (
    CourseInput,
    ScenarioName,
    ScenarioParams,
    SegmentInput,
    compare_scenarios,
    compute_bourbon_nutrition,
    compute_enriched_plan,
    compute_reference_plan,
    get_default_scenario,
)


SCENARIO_ORDER = ["equilibre", "ambitieux"]

# Small in-process projection cache (no DB schema change). Keyed by roadbook+fingerprint.
_COMPARE_CACHE: dict[tuple[int, str], dict[str, Any]] = {}
_COMPARE_CACHE_MAX = 64



def _utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _minutes_to_hhmm(total_min: float | None) -> str | None:
    if total_min is None:
        return None
    total = int(round(total_min))
    h, m = divmod(max(0, total), 60)
    return f"{h:02d}:{m:02d}"


class StrategyService:
    def __init__(self, db: AsyncSession, athlete: SportAthlete):
        self.db = db
        self.athlete = athlete

    async def get_owned_roadbook(self, roadbook_id: int) -> Roadbook:
        roadbook = await self.db.get(Roadbook, roadbook_id)
        if not roadbook or roadbook.athlete_id != self.athlete.id:
            raise ValueError("Roadbook non trouvé")
        return roadbook

    async def list_roadbooks(self) -> list[Roadbook]:
        res = await self.db.execute(
            select(Roadbook).where(Roadbook.athlete_id == self.athlete.id).order_by(Roadbook.created_at.desc())
        )
        return list(res.scalars().all())

    async def load_checkpoints(self, roadbook_id: int) -> list[Checkpoint]:
        res = await self.db.execute(
            select(Checkpoint).where(Checkpoint.roadbook_id == roadbook_id).order_by(Checkpoint.ord_idx, Checkpoint.id)
        )
        return list(res.scalars().all())

    async def load_segments(self, roadbook_id: int) -> list[Segment]:
        res = await self.db.execute(
            select(Segment).where(Segment.roadbook_id == roadbook_id).order_by(Segment.ord_idx, Segment.id)
        )
        return list(res.scalars().all())

    async def load_strategies(self, roadbook_id: int) -> list[RaceStrategy]:
        res = await self.db.execute(
            select(RaceStrategy).where(RaceStrategy.roadbook_id == roadbook_id).order_by(RaceStrategy.id)
        )
        return list(res.scalars().all())

    def _checkpoint_pairs(self, checkpoints: list[Checkpoint]) -> list[tuple[Checkpoint, Checkpoint]]:
        cps = checkpoints
        prev_km = 0.0
        usable: list[Checkpoint] = []
        for cp in cps:
            km_cum = float(cp.km_cumule) if cp.km_cumule is not None else prev_km + float(cp.km_depuis_precedent or 0)
            km = float(cp.km_depuis_precedent) if cp.km_depuis_precedent is not None else max(0.0, km_cum - prev_km)
            dplus = float(cp.dplus_depuis_precedent or 0)
            dminus = float(cp.dminus_depuis_precedent or 0)
            if km <= 0 and dplus == 0 and dminus == 0 and len(usable) == 0:
                prev_km = km_cum
                continue
            usable.append(cp)
            prev_km = km_cum
        pairs: list[tuple[Checkpoint, Checkpoint]] = []
        start_cp = checkpoints[0] if checkpoints else None
        if start_cp and usable and usable[0].id != start_cp.id:
            pairs.append((start_cp, usable[0]))
            for i in range(len(usable) - 1):
                pairs.append((usable[i], usable[i+1]))
        else:
            for i in range(len(usable) - 1):
                pairs.append((usable[i], usable[i+1]))
        if not pairs and len(checkpoints) >= 2:
            for i in range(len(checkpoints)-1):
                pairs.append((checkpoints[i], checkpoints[i+1]))
        return pairs

    def build_course_input(self, roadbook: Roadbook, checkpoints: list[Checkpoint]) -> CourseInput:
        # Build segments from consecutive checkpoints. Source of truth: checkpoint deltas/cumuls.
        segments: list[SegmentInput] = []
        prev_km = 0.0
        for cp in checkpoints:
            km_cum = float(cp.km_cumule) if cp.km_cumule is not None else prev_km + float(cp.km_depuis_precedent or 0)
            km = float(cp.km_depuis_precedent) if cp.km_depuis_precedent is not None else max(0.0, km_cum - prev_km)
            dplus = float(cp.dplus_depuis_precedent or 0)
            dminus = float(cp.dminus_depuis_precedent or 0)
            # Skip a pure start point with no distance
            if km <= 0 and dplus == 0 and dminus == 0 and (cp.ord_idx == 0 or len(segments) == 0):
                prev_km = km_cum
                continue
            segments.append(
                SegmentInput(
                    name=cp.nom,
                    distance_km=max(0.0, km),
                    dplus_m=max(0.0, dplus),
                    dminus_m=max(0.0, dminus),
                    barrier_time_min_from_start=float(cp.barrier_time_min_from_start) if cp.barrier_time_min_from_start is not None else None,
                    planned_stop_min=float(cp.stop_duration_min if cp.stop_duration_min is not None else (cp.temps_arret_prevu_min or 0)),
                    has_aid_station=bool(cp.has_ravitaillement),
                )
            )
            prev_km = km_cum
        return CourseInput(
            name=roadbook.nom_course or "Course",
            start_time=_utc(roadbook.date_heure_depart),
            segments=segments,
            distance_km=roadbook.distance_totale_km,
            dplus_m=roadbook.dplus_totaux_m,
            dminus_m=roadbook.dminus_totaux_m,
        )


    async def invalidate_strategies(self, roadbook_id: int, reason: str = "inputs_changed") -> None:
        strategies = await self.load_strategies(roadbook_id)
        for st in strategies:
            st.computed_at = None
            st.duree_cible_min = None
            st.temps_arret_total_min = None
            summary = dict(st.result_summary_json or {})
            summary["stale"] = True
            summary["reason"] = reason
            st.result_summary_json = summary
        roadbook = await self.db.get(Roadbook, roadbook_id)
        if roadbook:
            roadbook.temps_cours_total_min = None
            roadbook.temps_arret_total_min = None
            roadbook.heure_arrivee_estimee = None
        await self.db.flush()

    async def ensure_default_strategies(self, roadbook: Roadbook) -> list[RaceStrategy]:
        existing = await self.load_strategies(roadbook.id)
        by_type = {s.scenario_type: s for s in existing}
        created = []
        athlete_defaults = (self.athlete.metadata_json or {}) if isinstance(getattr(self.athlete, 'metadata_json', None), dict) else {}
        default_up = athlete_defaults.get('default_slope_coeffs_up') if isinstance(athlete_defaults.get('default_slope_coeffs_up'), dict) else None
        default_down = athlete_defaults.get('default_slope_coeffs_desc') if isinstance(athlete_defaults.get('default_slope_coeffs_desc'), dict) else None
        for name in SCENARIO_ORDER:
            if name in by_type:
                continue
            params = get_default_scenario(name)  # type: ignore[arg-type]
            parameters_json = {
                "name": params.name,
                "pace_multiplier": params.pace_multiplier,
                "fatigue_enabled": params.fatigue_enabled,
                "fatigue_base_pct_per_hour": params.fatigue_base_pct_per_hour,
                "fatigue_dplus_pct_per_1000m": params.fatigue_dplus_pct_per_1000m,
                "night_enabled": params.night_enabled,
                "night_slowdown_pct": params.night_slowdown_pct,
                "night_start_hour": params.night_start_hour,
                "night_end_hour": params.night_end_hour,
                "walk_enabled": params.walk_enabled,
                "walk_grade_up_pct_threshold": params.walk_grade_up_pct_threshold,
                "walk_speed_kmh": params.walk_speed_kmh,
                "stop_min_per_aid_station": params.stop_min_per_aid_station,
                "stop_multiplier": params.stop_multiplier,
            }
            if default_up:
                parameters_json["coeffs_min_per_km"] = {str(k): float(v) for k, v in default_up.items() if v is not None and str(k) in ("lt3","b3_6","b6_10","b10_15","b15_plus")}
            if default_down:
                parameters_json["coeffs_desc_min_per_km"] = {str(k): float(v) for k, v in default_down.items() if v is not None and str(k) in ("lt3","b3_6","b6_10","b10_15","b15_plus")}
            strat = RaceStrategy(
                roadbook_id=roadbook.id,
                nom=name,
                description=f"Scenario {name}",
                scenario_type=name,
                is_selected=(name == "equilibre" and not any(s.is_selected for s in existing)),
                actif=True,
                pace_multiplier=params.pace_multiplier,
                fatigue_base_pct_per_hour=params.fatigue_base_pct_per_hour,
                fatigue_dplus_pct_per_1000m=params.fatigue_dplus_pct_per_1000m,
                night_slowdown_pct=params.night_slowdown_pct,
                walk_grade_up_pct_threshold=params.walk_grade_up_pct_threshold,
                walk_speed_kmh=params.walk_speed_kmh,
                stop_multiplier=params.stop_multiplier,
                parameters_json=parameters_json,
            )
            self.db.add(strat)
            created.append(strat)
        if created:
            await self.db.flush()
            existing = await self.load_strategies(roadbook.id)
        # ensure exactly one selected if none
        if existing and not any(s.is_selected for s in existing):
            for s in existing:
                if s.scenario_type == "equilibre":
                    s.is_selected = True
                    break
            else:
                existing[0].is_selected = True
            await self.db.flush()
        return existing

    def _scenario_params_from_strategy(self, strategy: RaceStrategy) -> ScenarioParams:
        base = get_default_scenario(strategy.scenario_type if strategy.scenario_type in SCENARIO_ORDER else "equilibre")  # type: ignore[arg-type]
        # override with stored values when present
        for field in [
            "pace_multiplier", "fatigue_base_pct_per_hour", "fatigue_dplus_pct_per_1000m",
            "night_slowdown_pct", "walk_grade_up_pct_threshold", "walk_speed_kmh", "stop_multiplier",
        ]:
            val = getattr(strategy, field, None)
            if val is not None:
                setattr(base, field, float(val))
        params_json = strategy.parameters_json or {}
        if isinstance(params_json, dict):
            def _merge_coeffs(raw, defaults, legacy_map):
                cleaned = dict(defaults)
                if not isinstance(raw, dict):
                    return cleaned
                # new keys
                for k in ("lt3", "b3_6", "b6_10", "b10_15", "b15_plus"):
                    v = raw.get(k)
                    if v is None and k in legacy_map:
                        v = raw.get(legacy_map[k])
                    if v is None:
                        continue
                    try:
                        fv = float(v)
                        if fv > 0:
                            cleaned[k] = fv
                    except Exception:
                        pass
                return cleaned
            legacy_up = {"b3_6": "lt5", "b6_10": "le9", "b10_15": "gt9", "b15_plus": "gt9"}
            coeffs = params_json.get("coeffs_min_per_km")
            base.coeffs_min_per_km = _merge_coeffs(coeffs, base.coeffs_min_per_km, legacy_up)
            coeffs_desc = params_json.get("coeffs_desc_min_per_km")
            base.coeffs_desc_min_per_km = _merge_coeffs(coeffs_desc, base.coeffs_desc_min_per_km, legacy_up)
            if params_json.get("night_enabled") is not None:
                base.night_enabled = bool(params_json.get("night_enabled"))
            nw = params_json.get("night_window")
            if isinstance(nw, (list, tuple)) and len(nw) == 2:
                try:
                    base.night_start_hour = int(nw[0])
                    base.night_end_hour = int(nw[1])
                except Exception:
                    pass
            for k in ("night_start_hour", "night_end_hour"):
                if params_json.get(k) is not None:
                    try:
                        setattr(base, k, int(params_json.get(k)))
                    except Exception:
                        pass
            if params_json.get("night_slowdown_pct") is not None:
                try:
                    base.night_slowdown_pct = float(params_json.get("night_slowdown_pct"))
                except Exception:
                    pass
        base.name = strategy.scenario_type if strategy.scenario_type in SCENARIO_ORDER else "equilibre"  # type: ignore[assignment]
        return base

    async def analyze_activity_segments(self, roadbook_id: int, activity_id: int) -> dict[str, Any]:
        import math
        roadbook = await self.get_owned_roadbook(roadbook_id)
        checkpoints = await self.load_checkpoints(roadbook_id)
        segments = await self.load_segments(roadbook_id)
        # load activity with track points
        res = await self.db.execute(
            select(SportActivity).options(selectinload(SportActivity.track_points)).where(
                SportActivity.id == activity_id,
                SportActivity.athlete_id == self.athlete.id,
            )
        )
        activity = res.scalar_one_or_none()
        if activity is None:
            raise ValueError("Activité introuvable")

        def haversine_km(lat1, lon1, lat2, lon2):
            R = 6371.0
            p1, p2 = math.radians(lat1), math.radians(lat2)
            dphi = math.radians(lat2 - lat1)
            dl = math.radians(lon2 - lon1)
            a = math.sin(dphi/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
            return 2*R*math.asin(min(1, math.sqrt(a)))

        pts = sorted(list(activity.track_points or []), key=lambda p: (p.sequence or 0, p.recorded_at or datetime.min.replace(tzinfo=timezone.utc)))
        profile = []  # (cum_km, elapsed_min)
        cum_km = 0.0
        prev = None
        t0 = None
        for p in pts:
            if p.latitude is None or p.longitude is None:
                continue
            if prev is not None:
                cum_km += haversine_km(prev.latitude, prev.longitude, p.latitude, p.longitude)
            if p.recorded_at is not None:
                if t0 is None:
                    t0 = p.recorded_at
                elapsed_min = max(0.0, (p.recorded_at - t0).total_seconds() / 60.0)
            else:
                elapsed_min = None
            profile.append((cum_km, elapsed_min, p.elevation_m))
            prev = p
        # Calibrate GPS cum distance to activity official distance to avoid noisy-GPS inflation.
        gps_total_km = cum_km
        activity_km = (float(activity.distance_m) / 1000.0) if activity.distance_m else None
        if activity_km and gps_total_km > 0:
            scale = activity_km / gps_total_km
            # only apply when drift is meaningful but not absurd
            if 0.5 <= scale <= 1.0 or (1.0 < scale <= 1.2):
                profile = [(km * scale, elapsed, ele) for (km, elapsed, ele) in profile]
                gps_total_km = gps_total_km * scale
        # fallback: if no timestamps but we have points, use speed? skip
        has_time = any(e is not None for _, e, _ in profile)

        # Build stop mask using TRUE displacement over a rolling window (robust to GPS jitter).
        # Profile points align 1:1 with filtered pts (same loop / same filter).
        stop_mask = [False] * len(profile)
        if has_time and len(profile) >= 2:
            # collect aligned lat/lon/timestamp for profile points
            aligned = []
            t0_ts = None
            cum_tmp = 0.0
            prev_p = None
            for p in pts:
                if p.latitude is None or p.longitude is None:
                    continue
                elapsed_min = None
                if p.recorded_at is not None:
                    if t0_ts is None:
                        t0_ts = p.recorded_at
                    elapsed_min = max(0.0, (p.recorded_at - t0_ts).total_seconds() / 60.0)
                aligned.append((p.latitude, p.longitude, elapsed_min))
                prev_p = p
            # aligned length should match profile length
            n = min(len(aligned), len(profile))
            timed_idx = [(i, aligned[i][0], aligned[i][1], aligned[i][2]) for i in range(n) if aligned[i][2] is not None]
            j = 0
            for ii in range(len(timed_idx)):
                i, lat_i, lon_i, t_i = timed_idx[ii]
                while j + 1 < len(timed_idx) and (timed_idx[j][3] - t_i) < 1.0:
                    j += 1
                if j <= ii:
                    continue
                _, lat_j, lon_j, t_j = timed_idx[j]
                dt_min = t_j - t_i
                if dt_min < 0.75:
                    continue
                disp_m = haversine_km(lat_i, lon_i, lat_j, lon_j) * 1000.0
                # stopped/jitter: <30m displacement over ~1min
                if disp_m < 30.0:
                    for kk in range(ii, j + 1):
                        stop_mask[timed_idx[kk][0]] = True
            # also mark very slow segments by cum-distance speed (gaps / true slow)
            timed_idx2 = [(i, profile[i][0], profile[i][1]) for i in range(len(profile)) if profile[i][1] is not None]
            for ii in range(1, len(timed_idx2)):
                i0, km0, t0s = timed_idx2[ii-1]
                i1, km1, t1s = timed_idx2[ii]
                dt_min = t1s - t0s
                if dt_min <= 0:
                    continue
                dk = max(0.0, km1 - km0)
                speed_kmh = (dk / dt_min) * 60.0
                if speed_kmh <= 0.8 and dt_min * 60.0 >= 30:
                    stop_mask[i0] = True
                    stop_mask[i1] = True

        def estimate_stop_minutes_at_km(target_km: float, window_km: float = 2.0):
            # Estimate stop time near a checkpoint by summing stopped-mask time
            # within a distance window around target_km. Approximate (GPS noise possible).
            if not profile or not has_time or target_km is None:
                return None
            timed = [(profile[i][0], profile[i][1], stop_mask[i]) for i in range(len(profile)) if profile[i][1] is not None]
            if len(timed) < 2:
                return 0.0
            total_min = 0.0
            for i in range(1, len(timed)):
                km0, t0, _s0 = timed[i-1]
                km1, t1, s1 = timed[i]
                dt_min = max(0.0, t1 - t0)
                if dt_min <= 0:
                    continue
                mid_km = (km0 + km1) / 2.0
                if mid_km < (target_km - window_km) or mid_km > (target_km + window_km):
                    continue
                if s1 or _s0:
                    total_min += dt_min
            return round(total_min, 2)

        def elapsed_at_km(target_km):
            if not profile or not has_time:
                return None
            if target_km <= 0:
                return 0.0
            # find surrounding points
            prev_pt = None
            for km, elapsed, _ele in profile:
                if elapsed is None:
                    continue
                if km >= target_km:
                    if prev_pt is None:
                        return elapsed
                    km0, e0 = prev_pt
                    if km == km0:
                        return elapsed
                    ratio = (target_km - km0) / (km - km0)
                    return e0 + ratio * (elapsed - e0)
                prev_pt = (km, elapsed)
            # beyond end: return last known elapsed
            for km, elapsed, _ele in reversed(profile):
                if elapsed is not None:
                    return elapsed
            return None

        # planned segments reference: use fresh computed selected scenario (not stale DB segments)
        planned_rows = []
        seg_by_idx = {s.ord_idx: s for s in segments}
        cp_by_id = {c.id: c for c in checkpoints}
        try:
            cmp = await self.compare(roadbook_id, persist=False)
            scenarios = (cmp.get('comparison') or {}).get('scenarios') or []
            selected_name = cmp.get('selected_scenario') or 'equilibre'
            selected_scn = next((s for s in scenarios if s.get('scenario') == selected_name), (scenarios[0] if scenarios else None))
            scn_segments = (selected_scn or {}).get('segments') or []
        except Exception:
            scn_segments = []
            selected_name = 'equilibre'
        if scn_segments:
            for idx, ss in enumerate(scn_segments):
                db_seg = seg_by_idx.get(idx)
                cp = cp_by_id.get(db_seg.checkpoint_aval_id) if db_seg else None
                dist_km = None
                if cp and cp.km_depuis_precedent is not None:
                    dist_km = float(cp.km_depuis_precedent)
                elif ss.get('distance_km') is not None:
                    dist_km = float(ss.get('distance_km'))
                planned_rows.append({
                    'segment_id': db_seg.id if db_seg else None,
                    'ord_idx': idx,
                    'name': ss.get('name') or (db_seg.name if db_seg else f'Segment {idx+1}'),
                    'km_cum': float(ss['cum_distance_km']) if ss.get('cum_distance_km') is not None else (float(db_seg.km_cumules) if db_seg and db_seg.km_cumules is not None else None),
                    'distance_km': dist_km,
                    'dplus_m': float(cp.dplus_depuis_precedent) if cp and cp.dplus_depuis_precedent is not None else (float(ss.get('dplus_m')) if ss.get('dplus_m') is not None else None),
                    'dminus_m': float(cp.dminus_depuis_precedent) if cp and cp.dminus_depuis_precedent is not None else (float(ss.get('dminus_m')) if ss.get('dminus_m') is not None else None),
                    'planned_cum_min': float(ss.get('cum_time_min') or 0),
                    'planned_seg_min': float(ss.get('segment_total_min') or 0),
                    'planned_moving_min': float(ss.get('adjusted_moving_time_min') or ss.get('time_min') or 0),
                    'planned_pace_min_per_km': float(ss.get('pace_min_per_km')) if ss.get('pace_min_per_km') is not None else None,
                    'checkpoint_name': cp.nom if cp else ss.get('name'),
                })
        else:
            # fallback stale DB segments
            cum_planned_min = 0.0
            for idx, seg in enumerate(segments):
                cum_planned_min += float(seg.duree_totale_min or 0)
                planned_rows.append({
                    'segment_id': seg.id,
                    'ord_idx': seg.ord_idx,
                    'name': seg.name or f'Segment {idx+1}',
                    'km_cum': float(seg.km_cumules) if seg.km_cumules is not None else None,
                    'dplus_m': None,
                    'dminus_m': None,
                    'planned_cum_min': cum_planned_min,
                    'planned_seg_min': float(seg.duree_totale_min or 0),
                    'planned_moving_min': float(seg.duree_cours_min) if seg.duree_cours_min is not None else None,
                    'planned_pace_min_per_km': float(seg.allure_estimee_min_per_km) if seg.allure_estimee_min_per_km is not None else None,
                })
            prev_km_for_dist = 0.0
            for row, seg in zip(planned_rows, segments):
                cp = cp_by_id.get(seg.checkpoint_aval_id)
                dist_km = None
                if cp and cp.km_depuis_precedent is not None:
                    dist_km = float(cp.km_depuis_precedent)
                elif row.get('km_cum') is not None:
                    dist_km = max(0.0, float(row['km_cum']) - prev_km_for_dist)
                row['distance_km'] = dist_km
                if row.get('km_cum') is not None:
                    prev_km_for_dist = float(row['km_cum'])
                if cp:
                    row['dplus_m'] = float(cp.dplus_depuis_precedent) if cp.dplus_depuis_precedent is not None else None
                    row['dminus_m'] = float(cp.dminus_depuis_precedent) if cp.dminus_depuis_precedent is not None else None
                    row['checkpoint_name'] = cp.nom

        # compute real per segment
        prev_real = 0.0
        prev_km = 0.0
        real_available = bool(profile and has_time)
        for row in planned_rows:
            km_cum = row['km_cum']
            if real_available and km_cum is not None:
                real_cum = elapsed_at_km(float(km_cum))
            else:
                real_cum = None
            if real_cum is not None:
                row['real_cum_min'] = real_cum
                row['real_seg_min'] = max(0.0, real_cum - prev_real)
                seg_dist = (float(km_cum) - prev_km) if (km_cum is not None) else None
                row['real_pace_min_per_km'] = (row['real_seg_min'] / seg_dist) if (seg_dist and seg_dist > 0.05) else None
                row['delta_cum_min'] = real_cum - row['planned_cum_min'] if row['planned_cum_min'] is not None else None
                row['delta_seg_min'] = row['real_seg_min'] - row['planned_seg_min'] if row['planned_seg_min'] is not None else None
                prev_real = real_cum
                prev_km = float(km_cum) if km_cum is not None else prev_km
            else:
                row['real_cum_min'] = None
                row['real_seg_min'] = None
                row['real_pace_min_per_km'] = None
                row['delta_cum_min'] = None
                row['delta_seg_min'] = None
                if km_cum is not None:
                    prev_km = float(km_cum)

        # Ravito stop estimate (approx) from GPS slow periods near checkpoint km
        stop_rows = []
        stop_by_checkpoint_id = {}
        total_planned_stop = 0.0
        total_real_stop = 0.0
        for cp in checkpoints:
            planned_stop = float(cp.temps_arret_prevu_min or cp.stop_duration_min or 0)
            is_ravito = bool(cp.has_ravitaillement or planned_stop > 0)
            real_stop = None
            if real_available and cp.km_cumule is not None:
                # compute for ravitos and also for named P-points to surface detected stops
                if is_ravito or (cp.nom and str(cp.nom).strip().upper().startswith('P')):
                    real_stop = estimate_stop_minutes_at_km(float(cp.km_cumule))
            row = {
                'checkpoint_id': cp.id,
                'name': cp.nom,
                'km_cum': float(cp.km_cumule) if cp.km_cumule is not None else None,
                'planned_stop_min': planned_stop,
                'real_stop_min': real_stop,
                'delta_stop_min': (real_stop - planned_stop) if (real_stop is not None) else None,
            }
            stop_by_checkpoint_id[cp.id] = row
            if is_ravito or (real_stop is not None and real_stop >= 1.0):
                total_planned_stop += planned_stop
                if real_stop is not None:
                    total_real_stop += real_stop
                stop_rows.append(row)

        # Enrich segments with stop + moving pace (moving pace excludes estimated stops)
        for row, seg in zip(planned_rows, segments):
            stop_info = stop_by_checkpoint_id.get(seg.checkpoint_aval_id) or {}
            est_stop = stop_info.get('real_stop_min')
            row['real_stop_min'] = est_stop
            row['planned_stop_min'] = stop_info.get('planned_stop_min')
            if row.get('real_seg_min') is not None:
                moving_min = row['real_seg_min'] - (float(est_stop) if est_stop is not None else 0.0)
                row['real_moving_seg_min'] = max(0.0, moving_min)
                seg_dist = row.get('distance_km')
                if seg_dist is None and row.get('km_cum') is not None:
                    # fallback compute
                    pass
                seg_dist_f = float(seg_dist) if seg_dist is not None else None
                if seg_dist_f and seg_dist_f > 0.05:
                    row['real_moving_pace_min_per_km'] = row['real_moving_seg_min'] / seg_dist_f
                else:
                    row['real_moving_pace_min_per_km'] = row.get('real_pace_min_per_km')
            else:
                row['real_moving_seg_min'] = None
                row['real_moving_pace_min_per_km'] = None

        # Align real cumulative total with official activity duration to avoid UI mismatch
        official_dur_min = (float(activity.duration_seconds) / 60.0) if activity.duration_seconds else None
        last_real = None
        for row in reversed(planned_rows):
            if row.get('real_cum_min') is not None:
                last_real = float(row['real_cum_min'])
                break
        if official_dur_min and last_real and last_real > 0:
            factor = official_dur_min / last_real
            # keep scaling only when reasonably close (same activity/timeline)
            if 0.5 < factor < 1.5:
                prev = 0.0
                for row in planned_rows:
                    if row.get('real_cum_min') is None:
                        prev = prev
                        continue
                    row['real_cum_min'] = float(row['real_cum_min']) * factor
                    row['real_seg_min'] = max(0.0, float(row['real_cum_min']) - prev)
                    seg_dist_f = float(row['distance_km']) if row.get('distance_km') is not None else None
                    row['real_pace_min_per_km'] = (row['real_seg_min'] / seg_dist_f) if (seg_dist_f and seg_dist_f > 0.05) else row.get('real_pace_min_per_km')
                    if row.get('real_stop_min') is not None:
                        row['real_stop_min'] = float(row['real_stop_min']) * factor
                    if row.get('real_moving_seg_min') is not None:
                        moving_min = max(0.0, float(row['real_seg_min']) - float(row.get('real_stop_min') or 0.0))
                        row['real_moving_seg_min'] = moving_min
                        row['real_moving_pace_min_per_km'] = (moving_min / seg_dist_f) if (seg_dist_f and seg_dist_f > 0.05) else row.get('real_moving_pace_min_per_km')
                    row['delta_cum_min'] = row['real_cum_min'] - row['planned_cum_min'] if row.get('planned_cum_min') is not None else None
                    row['delta_seg_min'] = row['real_seg_min'] - row['planned_seg_min'] if row.get('planned_seg_min') is not None else None
                    prev = float(row['real_cum_min'])
                # scale stop rows totals/details too
                for sr in stop_rows:
                    if sr.get('real_stop_min') is not None:
                        sr['real_stop_min'] = round(float(sr['real_stop_min']) * factor, 2)
                        if sr.get('planned_stop_min') is not None:
                            sr['delta_stop_min'] = sr['real_stop_min'] - float(sr['planned_stop_min'])
                total_real_stop = round(sum((float(sr.get('real_stop_min') or 0.0) for sr in stop_rows), 0.0), 2) if stop_rows else round(total_real_stop * factor, 2)

        return {
            'roadbook_id': roadbook.id,
            'activity': {
                'id': activity.id,
                'started_at': activity.started_at.isoformat() if activity.started_at else None,
                'duration_seconds': activity.duration_seconds,
                'distance_m': activity.distance_m,
                'elevation_gain_m': activity.elevation_gain_m,
                'avg_pace_sec_km': activity.avg_pace_sec_km,
                'sport_type': activity.sport_type,
            },
            'has_track_points': bool(profile),
            'has_timestamps': has_time,
            'track_points_count': len(profile),
            'segments': planned_rows,
            'stops': {
                'available': real_available,
                'estimated': True,
                'total_planned_stop_min': round(total_planned_stop, 2),
                'total_real_stop_min': round(total_real_stop, 2) if real_available else None,
                'rows': stop_rows,
                'note': "Estimation basée sur les périodes lentes/immobiles (GPS) autour du km du checkpoint. À valider.",
            },
            'message': None if real_available else ("Aucun point GPS horodaté exploitable sur cette activité (comparaison segment par segment indisponible)." if not profile else "Points GPS sans horodatage exploitable."),
        }

    async def get_calibration_context(self) -> dict[str, Any]:
        """Derive calibration hints from real measured activities (Garmin/manual). No invented data."""
        res = await self.db.execute(
            select(SportActivity)
            .where(SportActivity.athlete_id == self.athlete.id)
            .order_by(SportActivity.started_at.desc())
            .limit(200)
        )
        activities = list(res.scalars().all())
        run_like = []
        for a in activities:
            st = (a.sport_type or "").lower()
            if any(k in st for k in ["run", "trail", "hike", "walk"]):
                # measured pace only
                pace = float(a.avg_pace_sec_km) / 60.0 if a.avg_pace_sec_km else None
                if pace and 3.0 < pace < 20.0:
                    run_like.append({
                        "pace_min_per_km": pace,
                        "distance_km": (float(a.distance_m) / 1000.0) if a.distance_m else None,
                        "dplus_m": float(a.elevation_gain_m) if a.elevation_gain_m else None,
                    })
        if not run_like:
            return {"available": False, "source": "sport_activities", "message": "Aucune activité course/trail mesurée avec allure exploitable."}
        paces = [x["pace_min_per_km"] for x in run_like]
        avg_pace = sum(paces) / len(paces)
        # simple measured-derived suggestion: trail/ultra base pace slightly slower than avg run pace
        suggested = {
            "measured_runs_count": len(run_like),
            "measured_avg_pace_min_per_km": round(avg_pace, 2),
            "suggested_base_pace_min_per_km": round(avg_pace * 1.10, 2),
            "suggested_note": "Suggestion dérivée des allures mesurées (moyenne * 1.10). Estimation à valider, pas une mesure de course.",
        }
        return {"available": True, "source": "sport_activities", "measured": True, "suggestion": suggested}

    async def recalculate(self, roadbook_id: int, persist: bool = True) -> dict[str, Any]:
        roadbook = await self.get_owned_roadbook(roadbook_id)
        checkpoints = await self.load_checkpoints(roadbook_id)
        if len(checkpoints) < 2:
            # still return a valid empty structure
            return {
                "roadbook_id": roadbook.id,
                "status": "insufficient_checkpoints",
                "message": "At least 2 checkpoints are required for strategy calculation.",
                "checkpoints_count": len(checkpoints),
                "scenarios": [],
            }
        course = self.build_course_input(roadbook, checkpoints)
        strategies = await self.ensure_default_strategies(roadbook)
        scenario_params = [self._scenario_params_from_strategy(s) for s in strategies if s.scenario_type in SCENARIO_ORDER]
        # keep stable order equilibre/ambitieux
        by_name = {p.name: p for p in scenario_params}
        ordered = [by_name[n] for n in SCENARIO_ORDER if n in by_name] or scenario_params

        reference = compute_reference_plan(course, get_default_scenario("equilibre"))
        compared = compare_scenarios(course, ordered, mode="B")
        now = datetime.now(timezone.utc)

        # Nutrition targets (global): prefer selected strategy parameters_json, fallback to defaults.
        selected_strat = next((s for s in strategies if s.is_selected and s.scenario_type in SCENARIO_ORDER), None)
        if selected_strat is None:
            selected_strat = next((s for s in strategies if s.scenario_type == "equilibre"), (strategies[0] if strategies else None))
        strat_params = (selected_strat.parameters_json if selected_strat and isinstance(selected_strat.parameters_json, dict) else {})
        def _pnum(v):
            try:
                n = float(v)
                return n if n >= 0 else None
            except Exception:
                return None
        water_ml_per_h = _pnum(strat_params.get("target_water_ml_per_h"))
        carbs_g_per_h = _pnum(strat_params.get("target_carbs_g_per_h"))
        sodium_mg_per_h = _pnum(strat_params.get("target_sodium_mg_per_h"))
        sodium_g_per_h = (sodium_mg_per_h / 1000.0) if sodium_mg_per_h is not None else None

        # persist strategy summaries
        if persist:
            by_type = {s.scenario_type: s for s in strategies}
            for result in compared["scenarios"]:
                st = by_type.get(result["scenario"])
                if not st:
                    continue
                st.result_summary_json = {
                    "total_time_min": result["total_time_min"],
                    "total_moving_time_min": result.get("total_moving_time_min"),
                    "total_stop_min": result.get("total_stop_min"),
                    "distance_km": result["distance_km"],
                    "dplus_m": result["dplus_m"],
                    "dminus_m": result["dminus_m"],
                    "delta_min_vs_equilibre": compared["delta_min_vs_equilibre"].get(result["scenario"]),
                }
                st.computed_at = now
                existing_params = st.parameters_json if isinstance(st.parameters_json, dict) else {}
                computed_params = result.get("parameters") if isinstance(result.get("parameters"), dict) else {}
                # Preserve user-saved fields (nutrition, selections) while refreshing computed params.
                st.parameters_json = {**existing_params, **computed_params}
                st.duree_cible_min = result["total_time_min"]
                st.temps_arret_total_min = int(round(result.get("total_stop_min") or 0))

            # persist selected/equilibre segment projection onto Segment rows
            selected_name = next((s.scenario_type for s in strategies if s.is_selected and s.scenario_type in SCENARIO_ORDER), "equilibre")
            selected_result = next((r for r in compared["scenarios"] if r["scenario"] == selected_name), compared["scenarios"][0])
            await self._persist_segments(roadbook, checkpoints, selected_result)
            # update checkpoint estimated passage/cum_time from selected projection
            seg_results = selected_result.get("segments", [])
            pairs = self._checkpoint_pairs(checkpoints)
            for idx, (_amont, aval) in enumerate(pairs):
                res = seg_results[idx] if idx < len(seg_results) else None
                if not res:
                    continue
                aval.cum_time_min = float(res["cum_time_min"]) if res.get("cum_time_min") is not None else None
                eta = res.get("eta")
                if eta:
                    try:
                        aval.estimated_passage_at = datetime.fromisoformat(eta)
                    except Exception:
                        pass
            # first checkpoint (start) gets 0 if present
            if checkpoints:
                checkpoints[0].cum_time_min = 0.0 if checkpoints[0].cum_time_min is None else checkpoints[0].cum_time_min
            await self.db.flush()

            # update roadbook summary
            roadbook.temps_cours_total_min = float(selected_result.get("total_moving_time_min") or 0)
            roadbook.temps_arret_total_min = float(selected_result.get("total_stop_min") or 0)
            if course.start_time and selected_result.get("total_time_min") is not None:
                from datetime import timedelta
                roadbook.heure_arrivee_estimee = _utc(course.start_time) + timedelta(minutes=float(selected_result["total_time_min"]))

            # Nutrition targets (global): prefer selected strategy parameters_json, fallback to defaults.
            selected_strat = next((s for s in strategies if s.is_selected and s.scenario_type in SCENARIO_ORDER), None)
            if selected_strat is None:
                selected_strat = next((s for s in strategies if s.scenario_type == "equilibre"), (strategies[0] if strategies else None))
            strat_params = (selected_strat.parameters_json if selected_strat and isinstance(selected_strat.parameters_json, dict) else {})
            def _pnum(v):
                try:
                    n = float(v)
                    return n if n >= 0 else None
                except Exception:
                    return None
            water_ml_per_h = _pnum(strat_params.get("target_water_ml_per_h"))
            carbs_g_per_h = _pnum(strat_params.get("target_carbs_g_per_h"))
            sodium_mg_per_h = _pnum(strat_params.get("target_sodium_mg_per_h"))
            sodium_g_per_h = (sodium_mg_per_h / 1000.0) if sodium_mg_per_h is not None else None

            # Selected foods (MVP): used to auto-suggest products/quantities per segment.
            selected_product_ids = strat_params.get("selected_nutrition_product_ids") or []
            selected_products = []
            if isinstance(selected_product_ids, list) and selected_product_ids:
                ids = []
                for x in selected_product_ids:
                    try:
                        ids.append(int(x))
                    except Exception:
                        continue
                if ids:
                    res_prod = await self.db.execute(select(NutritionProduct).where(NutritionProduct.athlete_id == self.athlete.id, NutritionProduct.id.in_(ids)))
                    by_id = {p.id: p for p in res_prod.scalars().all()}
                    selected_products = [by_id[i] for i in ids if i in by_id]

            def _suggest_products(eau_ml, glucides_g, sodium_mg, products):
                # Simple deterministic estimation: cover water with drinks, carbs with solids/gels, sodium with remaining.
                remaining_water = float(eau_ml or 0)
                remaining_carbs = float(glucides_g or 0)
                remaining_sodium = float(sodium_mg or 0)
                lines = []
                totals = {"water_ml": 0.0, "carbs_g": 0.0, "sodium_mg": 0.0}
                def add(p, qty, reason):
                    if qty <= 0: return
                    q = round(qty, 2)
                    if abs(q - round(q)) < 0.05: q = int(round(q))
                    lines.append({"product_id": p.id, "name": p.nom, "qty": q, "unit": p.unit_label or "portion", "reason": reason})
                    totals["water_ml"] += float(p.volume_ml or 0) * float(qty)
                    totals["carbs_g"] += float(p.glucides_g or 0) * float(qty)
                    totals["sodium_mg"] += float(p.sodium_mg or 0) * float(qty)
                # 1) drinks for water
                drinks = [p for p in products if (p.volume_ml or 0) > 0]
                for p in drinks:
                    if remaining_water <= 0: break
                    per = float(p.volume_ml or 0)
                    qty = remaining_water / per if per > 0 else 0
                    # cap to reasonable integer-ish portions
                    qty = max(0.0, qty)
                    add(p, qty, "eau")
                    remaining_water -= per * qty
                    remaining_carbs -= float(p.glucides_g or 0) * qty
                    remaining_sodium -= float(p.sodium_mg or 0) * qty
                # 2) carbs from solids/gels (or any product with carbs)
                carb_products = [p for p in products if (p.glucides_g or 0) > 0 and (p.volume_ml or 0) <= 0]
                if not carb_products:
                    carb_products = [p for p in products if (p.glucides_g or 0) > 0]
                for p in carb_products:
                    if remaining_carbs <= 0: break
                    per = float(p.glucides_g or 0)
                    qty = remaining_carbs / per if per > 0 else 0
                    add(p, qty, "glucides")
                    remaining_carbs -= per * qty
                    remaining_water -= float(p.volume_ml or 0) * qty
                    remaining_sodium -= float(p.sodium_mg or 0) * qty
                # 3) sodium if still missing
                sodium_products = [p for p in products if (p.sodium_mg or 0) > 0 and (p.volume_ml or 0) <= 0 and (p.glucides_g or 0) <= 0]
                for p in sodium_products:
                    if remaining_sodium <= 0: break
                    per = float(p.sodium_mg or 0)
                    qty = remaining_sodium / per if per > 0 else 0
                    add(p, qty, "sodium")
                    remaining_sodium -= per * qty
                # format
                names = []
                qty_lines = []
                for l in lines:
                    names.append(l["name"])
                    qty_lines.append(f"{l['name']}: {l['qty']} {l['unit']}")
                return {
                    "produits_recommandes": ", ".join(dict.fromkeys(names)) if names else None,
                    "quantites_emporter": " | ".join(qty_lines) if qty_lines else None,
                    "actual_plan_json": {"source": "auto_nutrition", "product_ids": [p.id for p in products], "items": lines, "totals": {k: round(v,1) for k,v in totals.items()}},
                }

            # Sync nutrition segments: create missing rows and recalculate quantities from duration + targets.
            segs_for_nut = (await self.db.execute(
                select(Segment).where(Segment.roadbook_id == roadbook.id).order_by(Segment.ord_idx.asc(), Segment.id.asc())
            )).scalars().all()
            nut_rows = (await self.db.execute(
                select(NutritionSegment).join(Segment, Segment.id == NutritionSegment.segment_id).where(Segment.roadbook_id == roadbook.id)
            )).scalars().all()
            nut_by_seg = {int(n.segment_id): n for n in nut_rows if n.segment_id is not None}
            # Fallback defaults (Bourbon reference) used for auto-fill when no target is set.
            default_water_ml_per_h = 500.0
            default_carbs_g_per_h = 60.0
            default_sodium_mg_per_h = 1600.0
            for seg in segs_for_nut:
                nut = nut_by_seg.get(int(seg.id))
                if nut is None:
                    nut = NutritionSegment(segment_id=seg.id, roadbook_id=roadbook.id)
                    self.db.add(nut)
                    nut_rows.append(nut)
                    nut_by_seg[int(seg.id)] = nut
                elif getattr(nut, 'roadbook_id', None) is None:
                    nut.roadbook_id = roadbook.id
                # Apply global targets when provided; otherwise keep per-row targets.
                if water_ml_per_h is not None:
                    nut.target_water_ml_per_h = water_ml_per_h
                if carbs_g_per_h is not None:
                    nut.target_carbs_g_per_h = carbs_g_per_h
                if sodium_mg_per_h is not None:
                    nut.target_sodium_mg_per_h = sodium_mg_per_h

                duration_min = None
                if nut.duree_estimee_min is not None:
                    duration_min = float(nut.duree_estimee_min)
                elif seg.duree_totale_min is not None:
                    duration_min = float(seg.duree_totale_min)
                if duration_min is not None and duration_min >= 0:
                    hours = duration_min / 60.0
                    w = water_ml_per_h if water_ml_per_h is not None else (_pnum(nut.target_water_ml_per_h) if _pnum(nut.target_water_ml_per_h) is not None else default_water_ml_per_h)
                    c = carbs_g_per_h if carbs_g_per_h is not None else (_pnum(nut.target_carbs_g_per_h) if _pnum(nut.target_carbs_g_per_h) is not None else default_carbs_g_per_h)
                    s = sodium_mg_per_h if sodium_mg_per_h is not None else (_pnum(nut.target_sodium_mg_per_h) if _pnum(nut.target_sodium_mg_per_h) is not None else default_sodium_mg_per_h)
                    nut.eau_ml = round(hours * w, 1)
                    nut.glucides_g = round(hours * c, 1)
                    nut.sodium_mg = round(hours * s, 1)
                    # Fill displayed targets with effective values when missing (keeps UI coherent).
                    if nut.target_water_ml_per_h is None:
                        nut.target_water_ml_per_h = w
                    if nut.target_carbs_g_per_h is None:
                        nut.target_carbs_g_per_h = c
                    if nut.target_sodium_mg_per_h is None:
                        nut.target_sodium_mg_per_h = s
                # Keep duration in sync when missing.
                if nut.duree_estimee_min is None and seg.duree_totale_min is not None:
                    nut.duree_estimee_min = round(float(seg.duree_totale_min), 1)

                # Auto-suggest products/quantities from selected foods (MVP). Do not overwrite manual entries.
                if selected_products:
                    plan = nut.actual_plan_json if isinstance(nut.actual_plan_json, dict) else {}
                    is_auto = plan.get('source') == 'auto_nutrition'
                    has_manual_content = (bool((nut.produits_recommandes or '').strip()) or bool((nut.quantites_emporter or '').strip())) and not is_auto
                    if not has_manual_content:
                        suggestion = _suggest_products(nut.eau_ml, nut.glucides_g, nut.sodium_mg, selected_products)
                        nut.produits_recommandes = suggestion['produits_recommandes']
                        nut.quantites_emporter = suggestion['quantites_emporter']
                        nut.actual_plan_json = {**plan, **suggestion['actual_plan_json']}

            await self.db.flush()
            await self.db.commit()

        nutrition = compute_bourbon_nutrition(
            reference["total_time_min"],
            water_ml_per_h=water_ml_per_h if water_ml_per_h is not None else 500.0,
            carbs_g_per_h=carbs_g_per_h if carbs_g_per_h is not None else 60.0,
            sodium_g_per_h=sodium_g_per_h if sodium_g_per_h is not None else 1.6,
        )
        nutrition["targets"] = {
            "target_water_ml_per_h": water_ml_per_h,
            "target_carbs_g_per_h": carbs_g_per_h,
            "target_sodium_mg_per_h": sodium_mg_per_h,
        }
        calibration = await self.get_calibration_context()
        segments = await self.load_segments(roadbook_id)
        checkpoints = await self.load_checkpoints(roadbook_id)
        coherence = self.validate_coherence(roadbook, checkpoints, segments)
        warnings = [
            nutrition["nutrition_unit_warning"],
            "Le mode A est une reproduction de référence Excel; le mode B est une estimation paramétrique explicable.",
            "Facteur nuit: basé sur l'heure de début du segment (limite documentée).",
        ]
        if calibration.get("available"):
            s = calibration["suggestion"]
            warnings.append(
                f"Calibration mesurée (Garmin/activités): allure moyenne mesurée {s['measured_avg_pace_min_per_km']} min/km sur {s['measured_runs_count']} activités; suggestion base {s['suggested_base_pace_min_per_km']} min/km (estimation)."
            )
        return {
            "roadbook_id": roadbook.id,
            "status": "ok",
            "coherence": coherence,
            "reference": {
                "mode": "A_excel_reference",
                "total_time_min": reference["total_time_min"],
                "distance_km": reference["distance_km"],
                "dplus_m": reference["dplus_m"],
                "dminus_m": reference["dminus_m"],
                "segments": reference["segments"],
            },
            "comparison": compared,
            "nutrition_reference": nutrition,
            "selected_scenario": next((s.scenario_type for s in strategies if s.is_selected), None),
            "calibration": calibration,
            "warnings": warnings,
        }

    async def _persist_segments(self, roadbook: Roadbook, checkpoints: list[Checkpoint], scenario_result: dict[str, Any]) -> None:
        # Rebuild segments to match checkpoints order and attach computed projection.
        existing = await self.load_segments(roadbook.id)
        by_pair = {(s.checkpoint_amont_id, s.checkpoint_aval_id): s for s in existing}
        # keep ids referenced by nutrition rows where possible
        used_ids: set[int] = set()
        seg_results = scenario_result.get("segments", [])
        # build checkpoint pairs in order (skip initial start point like in build_course_input)
        pairs: list[tuple[Checkpoint, Checkpoint]] = []
        # determine which checkpoints were used as segment starts by walking same logic
        cps = checkpoints
        prev_km = 0.0
        usable: list[Checkpoint] = []
        for cp in cps:
            km_cum = float(cp.km_cumule) if cp.km_cumule is not None else prev_km + float(cp.km_depuis_precedent or 0)
            km = float(cp.km_depuis_precedent) if cp.km_depuis_precedent is not None else max(0.0, km_cum - prev_km)
            dplus = float(cp.dplus_depuis_precedent or 0)
            dminus = float(cp.dminus_depuis_precedent or 0)
            if km <= 0 and dplus == 0 and dminus == 0 and len(usable) == 0:
                prev_km = km_cum
                continue
            usable.append(cp)
            prev_km = km_cum
        # usable checkpoints are "arrival" checkpoints of segments; create pairs from synthetic start->first? easier: pair previous usable as amont when possible
        # If there is a start checkpoint, use it.
        start_cp = checkpoints[0] if checkpoints else None
        if start_cp and usable and usable[0].id != start_cp.id:
            pairs.append((start_cp, usable[0]))
            for i in range(len(usable) - 1):
                pairs.append((usable[i], usable[i+1]))
        else:
            for i in range(len(usable) - 1):
                pairs.append((usable[i], usable[i+1]))

        # fallback: if no pairs but 2+ checkpoints
        if not pairs and len(checkpoints) >= 2:
            for i in range(len(checkpoints)-1):
                pairs.append((checkpoints[i], checkpoints[i+1]))

        for idx, (amont, aval) in enumerate(pairs):
            res = seg_results[idx] if idx < len(seg_results) else None
            seg = by_pair.get((amont.id, aval.id))
            if not seg:
                seg = Segment(roadbook_id=roadbook.id, checkpoint_amont_id=amont.id, checkpoint_aval_id=aval.id, ord_idx=idx)
                self.db.add(seg)
                await self.db.flush()
            seg.ord_idx = idx
            # Default name follows checkpoint; keep existing custom name if already set.
            if not seg.name:
                seg.name = aval.nom
            seg.actif = True
            # Preserve user metadata across recalcs: terrain_type, difficulty, intensity, notes, altitude_start_m, altitude_end_m.
            if res:
                seg.pente_moyenne_positive = res.get("grade_up_pct")
                seg.pente_moyenne_negative = res.get("grade_down_pct")
                seg.allure_estimee_min_per_km = res.get("pace_min_per_km")
                seg.duree_cours_min = res.get("adjusted_moving_time_min")
                seg.temps_arret_min = res.get("stop_min")
                seg.duree_totale_min = res.get("segment_total_min")
                seg.km_cumules = res.get("cum_distance_km")
                seg.dplus_cumules = res.get("cum_dplus_m")
                seg.dminus_cumules = res.get("cum_dminus_m")
                seg.night_factor_applied = res.get("night_factor")
                seg.movement_mode = res.get("mode")
                eta = res.get("eta")
                if eta:
                    try:
                        seg.heure_passage_estimee = datetime.fromisoformat(eta)
                    except Exception:
                        pass
                ff = float(res.get("fatigue_factor") or 1.0)
                seg.fatigue_score = max(0.0, min(100.0, (ff - 1.0) * 1000)) if ff > 1 else 0.0
            used_ids.add(seg.id)

        # delete orphan segments no longer in pairs
        for seg in existing:
            if seg.id not in used_ids and (seg.checkpoint_amont_id, seg.checkpoint_aval_id) not in {(a.id,b.id) for a,b in pairs}:
                # keep if referenced? safest: only delete if no nutrition rows
                res_n = await self.db.execute(select(NutritionSegment.id).where(NutritionSegment.segment_id == seg.id).limit(1))
                if not res_n.scalar_one_or_none():
                    await self.db.delete(seg)

        await self.db.flush()

    def _projection_fingerprint(self, roadbook, checkpoints, strategies) -> str:
        import hashlib, json
        cp = []
        for c in checkpoints:
            cp.append((
                c.id,
                c.ord_idx,
                float(c.km_cumule or 0),
                float(c.km_depuis_precedent or 0),
                float(c.dplus_depuis_precedent or 0),
                float(c.dminus_depuis_precedent or 0),
                # both stop fields matter (build uses stop_duration_min else temps_arret_prevu_min)
                float(c.temps_arret_prevu_min) if c.temps_arret_prevu_min is not None else None,
                float(c.stop_duration_min) if c.stop_duration_min is not None else None,
                float(c.barrier_time_min_from_start) if c.barrier_time_min_from_start is not None else None,
                bool(c.has_ravitaillement),
            ))
        st = []
        for s in strategies:
            st.append((
                s.id,
                s.scenario_type,
                bool(s.is_selected),
                s.pace_multiplier,
                s.fatigue_base_pct_per_hour,
                s.fatigue_dplus_pct_per_1000m,
                s.night_slowdown_pct,
                s.walk_grade_up_pct_threshold,
                s.walk_speed_kmh,
                s.stop_multiplier,
                s.target_finish_min,
                # parameters_json covers coeffs, night_enabled, night_window, nutrition targets, selected products etc.
                json.dumps(s.parameters_json or {}, sort_keys=True, default=str),
            ))
        payload = {
            'v': 2,
            'rb': (
                roadbook.id,
                roadbook.date_heure_depart.isoformat() if roadbook.date_heure_depart else None,
                float(roadbook.distance_totale_km or 0),
                float(roadbook.dplus_totaux_m or 0),
                float(roadbook.dminus_totaux_m or 0),
                float(roadbook.temps_arret_total_min or 0) if roadbook.temps_arret_total_min is not None else None,
            ),
            'cp': cp,
            'st': st,
        }
        return hashlib.sha1(json.dumps(payload, sort_keys=True, default=str).encode('utf-8')).hexdigest()

    async def compare(self, roadbook_id: int, persist: bool = False, recompute: bool = True) -> dict[str, Any]:
        # compare without forcing selected-segment persistence by default
        if not recompute:
            roadbook = await self.get_owned_roadbook(roadbook_id)
            checkpoints = await self.load_checkpoints(roadbook_id)
            strategies = await self.load_strategies(roadbook_id)
            fp = self._projection_fingerprint(roadbook, checkpoints, strategies)
            cached = _COMPARE_CACHE.get((roadbook_id, fp))
            if cached is not None:
                out = dict(cached)
                out["projection_status"] = "up_to_date_cache_hit"
                out["projection_fingerprint"] = fp
                out["perf"] = {**(out.get("perf") or {}), "cache_hit": True}
                return out
            # no valid cache -> compute in memory (no persist)
            t0 = time.perf_counter()
            result = await self.recalculate(roadbook_id, persist=False)
            compute_ms = round((time.perf_counter() - t0) * 1000, 2)
            fp2 = self._projection_fingerprint(roadbook, checkpoints, await self.load_strategies(roadbook_id))
            _COMPARE_CACHE[(roadbook_id, fp2)] = result
            if len(_COMPARE_CACHE) > _COMPARE_CACHE_MAX:
                # drop oldest-ish arbitrary
                for k in list(_COMPARE_CACHE.keys())[: len(_COMPARE_CACHE) - _COMPARE_CACHE_MAX]:
                    _COMPARE_CACHE.pop(k, None)
            result["projection_status"] = "computed_cache_miss"
            result["projection_fingerprint"] = fp2
            result["perf"] = {**(result.get("perf") or {}), "cache_hit": False, "compute_ms": compute_ms}
            return result
        t0 = time.perf_counter()
        result = await self.recalculate(roadbook_id, persist=persist)
        compute_ms = round((time.perf_counter() - t0) * 1000, 2)
        try:
            roadbook = await self.get_owned_roadbook(roadbook_id)
            checkpoints = await self.load_checkpoints(roadbook_id)
            strategies = await self.load_strategies(roadbook_id)
            fp = self._projection_fingerprint(roadbook, checkpoints, strategies)
            _COMPARE_CACHE[(roadbook_id, fp)] = result
            result["projection_fingerprint"] = fp
        except Exception:
            pass
        result["projection_status"] = "recomputed"
        result["perf"] = {**(result.get("perf") or {}), "cache_hit": False, "compute_ms": compute_ms}
        return result

    async def select_scenario(self, roadbook_id: int, scenario_type: str) -> RaceStrategy:
        roadbook = await self.get_owned_roadbook(roadbook_id)
        strategies = await self.ensure_default_strategies(roadbook)
        found = None
        for s in strategies:
            s.is_selected = (s.scenario_type == scenario_type)
            if s.is_selected:
                found = s
        if not found:
            raise ValueError("Scénario introuvable")
        await self.db.flush()
        await self.db.commit()
        # recompute to persist selected projection
        await self.recalculate(roadbook_id, persist=True)
        return found

    async def upsert_strategy(self, roadbook_id: int, payload: dict[str, Any]) -> RaceStrategy:
        roadbook = await self.get_owned_roadbook(roadbook_id)
        strategies = await self.load_strategies(roadbook_id)
        scenario_type = payload.get("scenario_type") or "custom"
        target = None
        if scenario_type in SCENARIO_ORDER:
            for s in strategies:
                if s.scenario_type == scenario_type:
                    target = s
                    break
        if target is None:
            target = RaceStrategy(roadbook_id=roadbook.id, nom=payload.get("nom") or scenario_type, scenario_type=scenario_type)
            self.db.add(target)
            await self.db.flush()
        for k in ["nom","description","allure_cible_min_per_km","temps_arret_total_min","duree_cible_min","scenario_type","is_selected",
                  "pace_multiplier","fatigue_base_pct_per_hour","fatigue_dplus_pct_per_1000m","night_slowdown_pct","walk_grade_up_pct_threshold",
                  "walk_speed_kmh","stop_multiplier","target_finish_min","parameters_json","actif"]:
            if k in payload and payload[k] is not None:
                setattr(target, k, payload[k])
        if payload.get("is_selected"):
            for s in strategies:
                if s.id != target.id:
                    s.is_selected = False
        await self.db.flush()
        await self.db.commit()
        return target

    def validate_coherence(self, roadbook: Roadbook, checkpoints: list[Checkpoint], segments: list[Segment] | None = None) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        if len(checkpoints) < 2:
            issues.append({"level": "warning", "code": "insufficient_checkpoints", "message": "Au moins 2 checkpoints sont nécessaires pour un calcul fiable."})
        prev_cum = None
        total_dplus = 0.0
        total_dminus = 0.0
        for i, cp in enumerate(checkpoints):
            name = cp.nom or f"CP#{i+1}"
            km = cp.km_depuis_precedent
            dplus = cp.dplus_depuis_precedent
            dminus = cp.dminus_depuis_precedent
            cum = cp.km_cumule
            stop = cp.stop_duration_min if cp.stop_duration_min is not None else cp.temps_arret_prevu_min
            if km is not None and km < 0:
                issues.append({"level": "error", "code": "negative_distance", "message": f"{name}: distance segment négative."})
            if dplus is not None and dplus < 0:
                issues.append({"level": "error", "code": "negative_dplus", "message": f"{name}: D+ négatif."})
            if dminus is not None and dminus < 0:
                issues.append({"level": "error", "code": "negative_dminus", "message": f"{name}: D- négatif."})
            if stop is not None and stop < 0:
                issues.append({"level": "error", "code": "negative_stop", "message": f"{name}: temps d'arrêt négatif."})
            if cum is not None and cum < 0:
                issues.append({"level": "error", "code": "negative_cum", "message": f"{name}: km cumulé négatif."})
            if cum is not None and prev_cum is not None and cum + 1e-9 < prev_cum:
                issues.append({"level": "error", "code": "km_order", "message": f"{name}: km cumulé décroissant ({cum} < {prev_cum})."})
            if km is not None and cum is not None and prev_cum is not None:
                expected = prev_cum + km
                if abs(expected - cum) > 0.25:
                    issues.append({"level": "warning", "code": "km_mismatch", "message": f"{name}: km cumulé ({cum}) incohérent avec précédent+cumul segment ({expected:.2f})."})
            if cp.barrier_time_min_from_start is not None and cp.barrier_time_min_from_start < 0:
                issues.append({"level": "error", "code": "negative_barrier", "message": f"{name}: barrière horaire négative."})
            if dplus: total_dplus += float(dplus)
            if dminus: total_dminus += float(dminus)
            if cum is not None:
                prev_cum = cum
            elif prev_cum is not None and km is not None:
                prev_cum = prev_cum + km
        last_cum = None
        for cp in reversed(checkpoints):
            if cp.km_cumule is not None:
                last_cum = float(cp.km_cumule)
                break
        if roadbook.distance_totale_km is not None and last_cum is not None and abs(float(roadbook.distance_totale_km) - last_cum) > 1.0:
            issues.append({"level": "warning", "code": "distance_total_mismatch", "message": f"Distance roadbook ({roadbook.distance_totale_km} km) != dernier km cumulé ({last_cum} km)."})
        if roadbook.dplus_totaux_m is not None and abs(float(roadbook.dplus_totaux_m) - total_dplus) > 50:
            issues.append({"level": "warning", "code": "dplus_total_mismatch", "message": f"D+ roadbook ({roadbook.dplus_totaux_m} m) != somme segments ({total_dplus:.0f} m)."})
        if roadbook.dminus_totaux_m is not None and abs(float(roadbook.dminus_totaux_m) - total_dminus) > 50:
            issues.append({"level": "warning", "code": "dminus_total_mismatch", "message": f"D- roadbook ({roadbook.dminus_totaux_m} m) != somme segments ({total_dminus:.0f} m)."})
        for cp in checkpoints:
            if cp.barrier_time_min_from_start is not None and cp.cum_time_min is not None:
                if float(cp.cum_time_min) > float(cp.barrier_time_min_from_start):
                    issues.append({"level": "error", "code": "barrier_exceeded", "message": f"{cp.nom}: temps estimé ({cp.cum_time_min:.0f} min) dépasse la barrière ({cp.barrier_time_min_from_start} min)."})
        for cp in checkpoints:
            if cp.km_cumule is None and cp.km_depuis_precedent is None:
                issues.append({"level": "warning", "code": "missing_distance", "message": f"{cp.nom}: distance manquante (km cumulé / depuis précédent)."})
        if not roadbook.date_heure_depart:
            issues.append({"level": "info", "code": "missing_start_time", "message": "Heure de départ absente: les ETA horaires ne seront pas calculées."})
        return issues

    async def load_nutrition_segments(self, roadbook_id: int) -> list[NutritionSegment]:
        res = await self.db.execute(
            select(NutritionSegment)
            .join(Segment, Segment.id == NutritionSegment.segment_id)
            .where(Segment.roadbook_id == roadbook_id)
            .options(selectinload(NutritionSegment.segment))
            .order_by(NutritionSegment.id)
        )
        return list(res.scalars().all())

    async def upsert_nutrition_segment(self, roadbook_id: int, payload: dict[str, Any], nutrition_id: int | None = None) -> NutritionSegment:
        roadbook = await self.get_owned_roadbook(roadbook_id)
        target = None
        if nutrition_id is not None:
            target = await self.db.get(NutritionSegment, nutrition_id)
            if target is not None:
                seg = await self.db.get(Segment, int(target.segment_id))
                if not seg or seg.roadbook_id != roadbook.id:
                    target = None
            if target is None:
                raise ValueError("Ligne nutrition introuvable")
        if target is None:
            seg_id = payload.get("segment_id")
            if not seg_id:
                raise ValueError("segment_id requis")
            seg = await self.db.get(Segment, int(seg_id))
            if not seg or seg.roadbook_id != roadbook.id:
                raise ValueError("Segment introuvable")
            target = NutritionSegment(segment_id=seg.id, roadbook_id=roadbook.id)
            self.db.add(target)
            await self.db.flush()

        # If segment_id changes, validate ownership of target segment.
        if "segment_id" in payload and payload["segment_id"] is not None:
            new_seg = await self.db.get(Segment, int(payload["segment_id"]))
            if not new_seg or new_seg.roadbook_id != roadbook.id:
                raise ValueError("Segment introuvable")

        for k in ["segment_id","duree_estimee_min","eau_ml","glucides_g","sodium_mg","produits_recommandes","quantites_emporter","checkpoint_id","target_carbs_g_per_h","target_water_ml_per_h","target_sodium_mg_per_h","actual_plan_json","alerts_json","is_excel_reference","nutrition_unit_warning"]:
            if k in payload:
                setattr(target, k, payload[k])
        await self.db.flush()
        await self.db.commit()
        await self.db.refresh(target)
        # Ensure derived roadbook_id is available for response serialization.
        await self.db.refresh(target, ["segment"])
        return target

    async def update_segment(self, roadbook_id: int, segment_id: int, payload: dict[str, Any]) -> Segment:
        roadbook = await self.get_owned_roadbook(roadbook_id)
        seg = await self.db.get(Segment, segment_id)
        if not seg or seg.roadbook_id != roadbook.id:
            raise ValueError("Segment introuvable")
        allowed = {"name","ord_idx","altitude_start_m","altitude_end_m","terrain_type","difficulty","movement_mode","intensity","fatigue_score","night_factor_applied","notes","actif"}
        for k, v in payload.items():
            if k in allowed:
                setattr(seg, k, v)
        await self.invalidate_strategies(roadbook_id, reason="segment_updated")
        await self.db.commit()
        await self.db.refresh(seg)
        return seg

    async def build_roadbook_view(self, roadbook_id: int) -> dict[str, Any]:
        roadbook = await self.get_owned_roadbook(roadbook_id)
        checkpoints = await self.load_checkpoints(roadbook_id)
        segments = await self.load_segments(roadbook_id)
        strategies = await self.ensure_default_strategies(roadbook)
        # nutrition (derived via segment.roadbook_id; no roadbook_id column on nutrition_segments)
        res_n = await self.db.execute(
            select(NutritionSegment)
            .join(Segment, Segment.id == NutritionSegment.segment_id)
            .where(Segment.roadbook_id == roadbook_id)
            .options(selectinload(NutritionSegment.segment))
            .order_by(NutritionSegment.id)
        )
        nutrition = list(res_n.scalars().all())
        return {
            "roadbook": roadbook,
            "checkpoints": checkpoints,
            "segments": segments,
            "strategies": strategies,
            "nutrition_segments": nutrition,
        }
