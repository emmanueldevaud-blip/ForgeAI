"""V1 coaching trail/ultra 2027 : planification + adaptation + traçabilité.

Moteur déterministe (explicable) :
- génération d'un plan annuel/hebdomadaire à partir des objectifs 2027 et de l'historique Garmin ;
- analyse post-séance (faits observés, données manquantes) ;
- adaptation des séances futures non verrouillées selon fatigue/récup/charge/manques/course ;
- journalisation before/after de chaque modification.

L'IA peut être ajoutée plus tard pour la formulation, mais aucune donnée n'est inventée.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import Select, and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.sport import (
    SportActivity,
    SportAthlete,
    SportGoal,
    SportPlanAdaptation,
    SportTrainingCycle,
    SportTrainingPlan,
    SportTrainingSession,
    SportTrainingWeek,
)
from app.services.sport import SportService

WEEKDAY = 0  # lundi
RUN_TYPES = {"ef", "threshold", "hills", "downhill", "long_run", "back_to_back", "recovery", "race_specific", "taper"}
STRENGTH_TYPES = {"strength", "mobility"}


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday() - WEEKDAY)


def _sunday(d: date) -> date:
    return _monday(d) + timedelta(days=6)


def _iso(d: date | datetime | None) -> str | None:
    if d is None:
        return None
    if isinstance(d, datetime):
        return d.isoformat()
    return d.isoformat()


def _safe_float(v: Any) -> float | None:
    try:
        if v is None:
            return None
        return float(v)
    except Exception:
        return None


def _safe_int(v: Any) -> int | None:
    try:
        if v is None:
            return None
        return int(v)
    except Exception:
        return None


def _km(distance_m: float | None) -> float | None:
    if distance_m is None:
        return None
    return round(distance_m / 1000.0, 2)


def _pace_sec_km(activity: SportActivity) -> float | None:
    if activity.avg_pace_sec_km:
        return float(activity.avg_pace_sec_km)
    if activity.avg_speed_m_s and activity.avg_speed_m_s > 0:
        return 1000.0 / float(activity.avg_speed_m_s)
    if activity.distance_m and activity.distance_m > 0 and activity.duration_seconds:
        return float(activity.duration_seconds) / (float(activity.distance_m) / 1000.0)
    return None


def _fmt_pace(sec_km: float | None) -> str | None:
    if not sec_km or sec_km <= 0:
        return None
    minutes = int(sec_km // 60)
    seconds = int(round(sec_km % 60))
    if seconds == 60:
        minutes += 1
        seconds = 0
    return f"{minutes}:{seconds:02d}/km"


def _session_snapshot(s: SportTrainingSession) -> dict[str, Any]:
    return {
        "id": s.id,
        "planned_date": _iso(s.planned_date),
        "sport_type": s.sport_type,
        "session_type": s.session_type,
        "title": s.title,
        "objective": s.objective,
        "duration_min": s.duration_min,
        "distance_km": s.distance_km,
        "dplus_m": s.dplus_m,
        "intensity_target": s.intensity_target,
        "hr_zone_target": s.hr_zone_target,
        "structure_json": s.structure_json or {},
        "status": s.status,
        "locked": bool(s.locked),
        "actual_activity_id": s.actual_activity_id,
        "actual_metrics_json": s.actual_metrics_json or {},
        "coach_notes": s.coach_notes,
    }


def _week_snapshot(w: SportTrainingWeek) -> dict[str, Any]:
    return {
        "id": w.id,
        "week_start": _iso(w.week_start),
        "week_end": _iso(w.week_end),
        "phase": w.phase,
        "target_hours": w.target_hours,
        "target_km": w.target_km,
        "target_dplus_m": w.target_dplus_m,
        "target_sessions_run": w.target_sessions_run,
        "target_sessions_strength": w.target_sessions_strength,
        "load_target": w.load_target,
        "status": w.status,
        "locked": bool(w.locked),
        "notes": w.notes,
    }


@dataclass
class AthleteBaseline:
    weekly_km: float
    weekly_hours: float
    weekly_dplus_m: float
    weekly_runs: float
    long_run_km: float
    longest_recent_km: float
    avg_pace_sec_km: float | None
    endurance_index: float | None
    history_weeks: int
    evidence: dict[str, Any]

    @property
    def level_label(self) -> str:
        if self.weekly_km >= 60 or self.long_run_km >= 28:
            return "avance_trail"
        if self.weekly_km >= 35 or self.long_run_km >= 18:
            return "intermediaire"
        return "construction"


class SportPlanningService:
    def __init__(self, db: AsyncSession, current_user):
        self.db = db
        self.current_user = current_user
        self.sport = SportService(db, current_user)

    async def get_or_create_athlete(self) -> SportAthlete:
        return await self.sport.get_or_create_athlete()

    # ------------------------------------------------------------------
    # Goals / season
    # ------------------------------------------------------------------

    async def list_goals(self, season_year: int | None = None) -> list[SportGoal]:
        athlete = await self.get_or_create_athlete()
        stmt = select(SportGoal).where(SportGoal.athlete_id == athlete.id)
        if season_year is not None:
            stmt = stmt.where((SportGoal.season_year == season_year) | ((SportGoal.season_year.is_(None)) & (func.extract("year", SportGoal.target_date) == season_year)))
        # NULLS LAST portable : MySQL ne supporte pas la syntaxe NULLS LAST.
        stmt = stmt.order_by(
            case((SportGoal.target_date.is_(None), 1), else_=0).asc(),
            SportGoal.target_date.asc(),
            case((SportGoal.priority.is_(None), 1), else_=0).asc(),
            SportGoal.priority.asc(),
            SportGoal.created_at.asc(),
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def season_summary(self, season_year: int = 2027) -> dict[str, Any]:
        athlete = await self.get_or_create_athlete()
        goals = await self.list_goals(season_year)
        today = date.today()
        year_start = date(season_year, 1, 1)
        year_end = date(season_year, 12, 31)
        # Progression annuelle réalisée (Garmin/activités)
        stmt = select(SportActivity).where(SportActivity.athlete_id == athlete.id, SportActivity.started_at >= datetime.combine(year_start, datetime.min.time(), tzinfo=timezone.utc), SportActivity.started_at <= datetime.combine(year_end, datetime.max.time(), tzinfo=timezone.utc))
        activities = list((await self.db.execute(stmt)).scalars().all())
        realized = {
            "distance_km": round(sum((a.distance_m or 0) for a in activities) / 1000.0, 2),
            "dplus_m": round(sum((a.elevation_gain_m or 0) for a in activities), 0),
            "duration_hours": round(sum((a.duration_seconds or 0) for a in activities) / 3600.0, 2),
            "activities_count": len(activities),
            "active_days": len({a.started_at.date() for a in activities if a.started_at}),
        }
        # Activités des 28 derniers jours : fenêtre glissante indépendante de la
        # saison. Sans elle, en décembre 2026 la fenêtre 28 j tombe dans 2026
        # alors que activities ne contient que 2027 → le réalisé récent est
        # toujours vide (« pas couru dans les 28 jours » alors que c'est faux).
        recent_start = today - timedelta(days=28)
        recent_stmt = select(SportActivity).where(
            SportActivity.athlete_id == athlete.id,
            SportActivity.started_at >= datetime.combine(recent_start, datetime.min.time(), tzinfo=timezone.utc),
        )
        recent_activities = list((await self.db.execute(recent_stmt)).scalars().all())
        recent_summary = {
            "distance_km": round(sum((a.distance_m or 0) for a in recent_activities) / 1000.0, 2),
            "dplus_m": round(sum((a.elevation_gain_m or 0) for a in recent_activities), 0),
            "duration_hours": round(sum((a.duration_seconds or 0) for a in recent_activities) / 3600.0, 2),
            "activities_count": len(recent_activities),
            "active_days": len({a.started_at.date() for a in recent_activities if a.started_at}),
            "window_days": 28,
        }
        # Charge/récupération (si dispo)
        recovery = await self.sport.recovery_context()
        health = await self.sport.health(28)
        # Projection annuelle : extrapolation YTD si la saison est commencée et
        # des activités existent ; sinon rythme des 28 derniers jours (base
        # explicitée dans "basis" pour ne pas présenter un 0 comme une vérité).
        if realized["activities_count"] > 0:
            weeks_elapsed = max(1, min(52, ((min(today, year_end) - year_start).days + 1) / 7.0))
            projected = {
                "distance_km": round(realized["distance_km"] / weeks_elapsed * 52, 1),
                "dplus_m": round(realized["dplus_m"] / weeks_elapsed * 52, 0),
                "duration_hours": round(realized["duration_hours"] / weeks_elapsed * 52, 1),
                "basis": "year_to_date",
            }
        elif recent_activities:
            projected = {
                "distance_km": round(sum((a.distance_m or 0) for a in recent_activities) / 1000.0 / 28 * 365, 1),
                "dplus_m": round(sum((a.elevation_gain_m or 0) for a in recent_activities) / 28 * 365, 0),
                "duration_hours": round(sum((a.duration_seconds or 0) for a in recent_activities) / 3600.0 / 28 * 365, 1),
                "basis": "recent_28d",
            }
        else:
            projected = {"distance_km": None, "dplus_m": None, "duration_hours": None, "basis": "none"}
        # Cibles saison : somme des objectifs distance/d+ si présents + baseline
        target_distance = sum(float(g.distance_km) for g in goals if g.distance_km)
        target_dplus = sum(float(g.elevation_gain_m) for g in goals if g.elevation_gain_m)
        goal_rows = []
        for g in goals:
            goal_rows.append(await self._goal_progress_row(g, recent_activities, today))
        return {
            "season_year": season_year,
            "today": _iso(today),
            "goals": goal_rows,
            "realized": realized,
            "recent_28d": recent_summary,
            "projected": projected,
            "targets": {
                "distance_km": round(target_distance, 1) if target_distance else None,
                "dplus_m": round(target_dplus, 0) if target_dplus else None,
                "note": "Cibles agrégées depuis les objectifs renseignés (distance/D+). Compléter les objectifs pour affiner." if (target_distance or target_dplus) else "Aucune cible distance/D+ renseignée sur les objectifs : renseigner les courses pour obtenir une comparaison prévu/réalisé fiable.",
            },
            "recovery": {
                "available": recovery.get("available"),
                "latest": (recovery.get("latest") or {}),
                "sleep_available": recovery.get("sleep_available"),
                "hrv_available": recovery.get("hrv_available"),
                "days_with_data": recovery.get("days_with_data"),
            },
            "health_summary": health.get("summary") or {},
            "risks": self._season_risks(goal_rows, realized, recovery),
        }

    async def _goal_progress_row(self, goal: SportGoal, recent_activities: list[SportActivity], today: date) -> dict[str, Any]:
        days_remaining = (goal.target_date - today).days if goal.target_date else None
        # réalisé récent 28j : activities reçues déjà bornées à 28 jours par
        # season_summary (fenêtre glissante, indépendante de l'année de saison)
        recent = [a for a in recent_activities if a.started_at]
        recent_km = round(sum((a.distance_m or 0) for a in recent) / 1000.0, 2)
        recent_dplus = round(sum((a.elevation_gain_m or 0) for a in recent), 0)
        recent_hours = round(sum((a.duration_seconds or 0) for a in recent) / 3600.0, 2)
        status = "on_track"
        reasons = []
        if goal.target_date and days_remaining is not None:
            if days_remaining < 0 and goal.status == "active":
                status = "late"
                reasons.append("Date cible dépassée, objectif encore actif.")
            elif days_remaining <= 21 and goal.priority == "A":
                status = "approaching"
                reasons.append("Objectif A proche : priorité à l'affûtage/fraîcheur.")
        # signal D+ si objectif trail
        if goal.elevation_gain_m and recent_dplus < (goal.elevation_gain_m / max(1, (days_remaining or 28) / 7)) * 0.4 and days_remaining and days_remaining > 21:
            status = "at_risk"
            reasons.append("D+ récent insuffisant par rapport au D+ cible de la course.")
        if goal.distance_km and recent_km < 10 and days_remaining and days_remaining > 21:
            status = "at_risk"
            reasons.append("Volume récent faible par rapport à l'objectif.")
        if not reasons:
            reasons.append("Progression suivie sur les données Garmin disponibles.")
        return {
            "id": goal.id,
            "name": goal.name,
            "goal_type": goal.goal_type,
            "priority": goal.priority,
            "race_type": goal.race_type,
            "target_date": _iso(goal.target_date),
            "days_remaining": days_remaining,
            "distance_km": goal.distance_km,
            "elevation_gain_m": goal.elevation_gain_m,
            "elevation_loss_m": goal.elevation_loss_m,
            "target_duration_seconds": goal.target_duration_seconds,
            "objective_kind": goal.objective_kind,
            "status": goal.status,
            "season_year": goal.season_year,
            "is_locked": bool(goal.is_locked),
            "metadata_json": goal.metadata_json or {},
            "recent_28d": {"distance_km": recent_km, "dplus_m": recent_dplus, "duration_hours": recent_hours, "activities": len(recent)},
            "progress_status": status,
            "reasons": reasons,
        }

    def _season_risks(self, goal_rows: list[dict[str, Any]], realized: dict[str, Any], recovery: dict[str, Any]) -> list[dict[str, Any]]:
        risks: list[dict[str, Any]] = []
        latest = recovery.get("latest") or {}
        readiness = latest.get("readiness_score")
        sleep_min = latest.get("sleep_total_minutes")
        hrv = latest.get("hrv_ms")
        if readiness is not None and readiness < 35:
            risks.append({"level": "high", "type": "recovery", "message": f"Readiness Garmin faible ({readiness}) : privilégier récupération/EF.", "data": {"readiness": readiness}})
        if sleep_min is not None and sleep_min < 360:
            risks.append({"level": "medium", "type": "sleep", "message": f"Sommeil dernier point bas ({round(sleep_min/60,1)} h) : risque de fatigue accumulée.", "data": {"sleep_minutes": sleep_min}})
        if hrv is not None and hrv < 25:
            risks.append({"level": "medium", "type": "hrv", "message": f"HRV basse ({hrv} ms) : surveiller la charge.", "data": {"hrv_ms": hrv}})
        for g in goal_rows:
            if g["progress_status"] in {"at_risk", "late"}:
                risks.append({"level": "high" if g["progress_status"] == "late" else "medium", "type": "goal", "message": f"{g['name']}: {g['reasons'][0]}", "data": {"goal_id": g["id"], "priority": g["priority"]}})
        if not risks:
            risks.append({"level": "low", "type": "ok", "message": "Aucun risque majeur détecté sur les données disponibles.", "data": {}})
        return risks

    # ------------------------------------------------------------------
    # Baseline from Garmin/history
    # ------------------------------------------------------------------

    async def compute_baseline(self, lookback_days: int = 84) -> AthleteBaseline:
        athlete = await self.get_or_create_athlete()
        today = date.today()
        start = today - timedelta(days=lookback_days)
        stmt = select(SportActivity).where(SportActivity.athlete_id == athlete.id, SportActivity.started_at >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc))
        activities = list((await self.db.execute(stmt)).scalars().all())
        run_acts = [a for a in activities if (a.sport_type or "").lower() in {"running", "trail_running", "run", "trail", "hiking", "walking"} or "run" in (a.sport_type or "").lower() or "trail" in (a.sport_type or "").lower()]
        if not run_acts:
            run_acts = activities
        weeks = max(1, lookback_days / 7.0)
        total_km = sum((a.distance_m or 0) for a in run_acts) / 1000.0
        total_hours = sum((a.duration_seconds or 0) for a in run_acts) / 3600.0
        total_dplus = sum((a.elevation_gain_m or 0) for a in run_acts)
        paces = [_pace_sec_km(a) for a in run_acts]
        paces = [p for p in paces if p and 180 < p < 900]
        avg_pace = sum(paces) / len(paces) if paces else None
        long_run_km = max(((_km(a.distance_m) or 0) for a in run_acts), default=0.0)
        # moyenne des meilleures sorties longues hebdo (approx)
        by_week: dict[str, float] = {}
        for a in run_acts:
            wk = _iso(_monday(a.started_at.date()))
            by_week[wk] = max(by_week.get(wk, 0.0), _km(a.distance_m) or 0.0)
        long_run_avg = sum(by_week.values()) / len(by_week) if by_week else long_run_km
        endurance_index = None
        if avg_pace and total_hours > 0:
            endurance_index = round((total_km / weeks) * (1 + (total_dplus / max(total_km, 1)) / 100), 2)
        evidence = {
            "lookback_days": lookback_days,
            "activities_total": len(activities),
            "run_activities": len(run_acts),
            "total_km": round(total_km, 2),
            "total_hours": round(total_hours, 2),
            "total_dplus_m": round(total_dplus, 0),
            "avg_pace_sec_km": avg_pace,
            "avg_pace_label": _fmt_pace(avg_pace),
            "data_sources": ["sport_activities", "garmin_sync"] if activities else [],
        }
        return AthleteBaseline(
            weekly_km=round(total_km / weeks, 2),
            weekly_hours=round(total_hours / weeks, 2),
            weekly_dplus_m=round(total_dplus / weeks, 0),
            weekly_runs=round(len(run_acts) / weeks, 2),
            long_run_km=round(long_run_avg, 2),
            longest_recent_km=round(long_run_km, 2),
            avg_pace_sec_km=avg_pace,
            endurance_index=endurance_index,
            history_weeks=len(by_week),
            evidence=evidence,
        )

    # ------------------------------------------------------------------
    # Plan generation
    # ------------------------------------------------------------------

    async def generate_plan(self, payload: dict[str, Any]) -> SportTrainingPlan:
        athlete = await self.get_or_create_athlete()
        season_year = int(payload.get("season_year") or 2027)
        goals = await self.list_goals(season_year)
        selected_ids = set(payload.get("goal_ids") or [])
        if selected_ids:
            goals = [g for g in goals if g.id in selected_ids]
        # Ensure UTPMA 2027 is included as confirmed A goal if present in existing data
        utpma = [g for g in goals if "utpma" in (g.name or "").lower()]
        if utpma:
            for g in utpma:
                if not g.priority:
                    g.priority = "A"
                if not g.season_year:
                    g.season_year = 2027
                if not g.race_type:
                    g.race_type = "ultra"
        # fallback: if no goals, create a generic season anchor (not fake performance)
        today = date.today()
        season_start = _monday(date(season_year, 1, 5)) if season_year == 2027 else _monday(date(season_year, 1, 1))
        if season_start < _monday(today) - timedelta(days=28):
            season_start = _monday(today)
        main_goal = self._pick_main_goal(goals, season_year)
        season_end = _sunday(main_goal.target_date + timedelta(days=14)) if main_goal and main_goal.target_date else _sunday(date(season_year, 12, 28))
        if season_end <= season_start:
            season_end = season_start + timedelta(days=7 * 12)

        baseline = await self.compute_baseline()
        availability = {
            "hours_min": float(payload.get("availability_hours_min") or 6),
            "hours_max": float(payload.get("availability_hours_max") or 8),
            "run_sessions_per_week": int(payload.get("run_sessions_per_week") or 4),
            "strength_sessions_per_week": int(payload.get("strength_sessions_per_week") or 2),
        }
        focus = payload.get("focus") or ["endurance", "dplus", "muscular_endurance", "downhill", "back_to_back"]
        replace_existing = bool(payload.get("replace_existing"))

        if replace_existing:
            existing = await self._get_active_plan(athlete.id, season_year)
            if existing:
                existing.status = "archived"
                await self.db.flush()

        plan = SportTrainingPlan(
            athlete_id=athlete.id,
            name=payload.get("name") or f"Plan Trail/Ultra {season_year}",
            season_year=season_year,
            status="active",
            start_date=season_start,
            end_date=season_end,
            availability_json=availability,
            focus_json={"priorities": focus, "specialty": "trail_ultra"},
            goal_ids_json=[g.id for g in goals],
            generated_from_json={
                "baseline": baseline.evidence,
                "baseline_level": baseline.level_label,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "params": payload,
            },
        )
        self.db.add(plan)
        await self.db.flush()

        cycles = self._build_cycles(plan, goals, season_start, season_end)
        for c in cycles:
            self.db.add(c)
        await self.db.flush()

        weeks = self._build_weeks(plan, cycles, baseline, availability, goals)
        for w in weeks:
            self.db.add(w)
        await self.db.flush()

        # map week id by start
        weeks_by_start = {w.week_start: w for w in weeks}
        sessions = self._build_sessions(plan, weeks, baseline, availability, goals)
        for s in sessions:
            self.db.add(s)
        await self.db.flush()

        self._log_adaptation(plan, None, None, "plan_generated", "system",
                             "Génération initiale du plan saison à partir des objectifs et de l'historique Garmin.",
                             {}, {"plan_id": plan.id, "weeks": len(weeks), "sessions": len(sessions), "goals": [g.id for g in goals]},
                             {"baseline": baseline.evidence, "availability": availability, "focus": focus})
        await self.db.commit()
        return await self.get_plan_detail(plan.id)

    def _pick_main_goal(self, goals: list[SportGoal], season_year: int) -> SportGoal | None:
        active = [g for g in goals if (g.status or "active") == "active"]
        candidates = active or goals
        prio = {"A": 0, "B": 1, "C": 2}
        candidates = [g for g in candidates if (g.season_year == season_year) or (g.target_date and g.target_date.year == season_year) or g.season_year is None]
        if not candidates:
            return None
        return sorted(candidates, key=lambda g: (prio.get((g.priority or "Z").upper(), 9), g.target_date or date(season_year, 12, 31)))[0]

    def _build_cycles(self, plan: SportTrainingPlan, goals: list[SportGoal], start: date, end: date) -> list[SportTrainingCycle]:
        cycles: list[SportTrainingCycle] = []
        main = self._pick_main_goal(goals, plan.season_year)
        # Simple annual structure: base -> development -> specific/build -> taper/race -> recovery (then repeat around B races)
        cursor = start
        if main and main.target_date:
            race_date = main.target_date
            taper_start = _monday(race_date - timedelta(days=21))
            build_start = _monday(race_date - timedelta(days=56))
            base_end = build_start - timedelta(days=1)
            # base
            if cursor <= base_end:
                cycles.append(SportTrainingCycle(plan_id=plan.id, objective_goal_id=main.id, name="Base endurance / foncier", cycle_type="macro", phase="base", start_date=cursor, end_date=base_end, focus_json={"focus": ["endurance", "dplus", "muscular_endurance"]}))
                cursor = base_end + timedelta(days=1)
            # build/specific
            if cursor <= taper_start - timedelta(days=1):
                cycles.append(SportTrainingCycle(plan_id=plan.id, objective_goal_id=main.id, name="Développement spécifique trail", cycle_type="macro", phase="specific", start_date=cursor, end_date=taper_start - timedelta(days=1), focus_json={"focus": ["dplus", "downhill", "back_to_back", "threshold"]}))
                cursor = taper_start
            # taper
            if cursor <= race_date:
                cycles.append(SportTrainingCycle(plan_id=plan.id, objective_goal_id=main.id, name="Affûtage objectif A", cycle_type="meso", phase="taper", start_date=cursor, end_date=race_date, focus_json={"focus": ["freshness", "race_specific"]}))
                cursor = race_date + timedelta(days=1)
            # post-race recovery
            if cursor <= end:
                rec_end = min(end, _sunday(race_date + timedelta(days=14)))
                cycles.append(SportTrainingCycle(plan_id=plan.id, objective_goal_id=main.id, name="Récupération post-course", cycle_type="meso", phase="recovery", start_date=cursor, end_date=rec_end, focus_json={"focus": ["recovery", "mobility"]}))
                cursor = rec_end + timedelta(days=1)
        # fill remaining
        if cursor <= end:
            cycles.append(SportTrainingCycle(plan_id=plan.id, objective_goal_id=main.id if main else None, name="Développement / maintien", cycle_type="macro", phase="development", start_date=cursor, end_date=end, focus_json={"focus": ["endurance", "dplus", "muscular_endurance"]}))
        if not cycles:
            cycles.append(SportTrainingCycle(plan_id=plan.id, name="Développement général", cycle_type="macro", phase="development", start_date=start, end_date=end, focus_json={"focus": ["endurance"]}))
        return cycles

    def _cycle_for_date(self, cycles: list[SportTrainingCycle], d: date) -> SportTrainingCycle | None:
        for c in cycles:
            if c.start_date <= d <= c.end_date:
                return c
        return cycles[-1] if cycles else None


    def _build_weeks(self, plan: SportTrainingPlan, cycles: list[SportTrainingCycle], baseline: AthleteBaseline, availability: dict[str, Any], goals: list[SportGoal]) -> list[SportTrainingWeek]:
        weeks: list[SportTrainingWeek] = []
        cursor = _monday(plan.start_date)
        end = _monday(plan.end_date)
        base_hours = max(float(availability.get("hours_min") or 6), min(float(availability.get("hours_max") or 8), max(4.0, baseline.weekly_hours or 5.0)))
        base_km = max(25.0, baseline.weekly_km or 30.0)
        base_dplus = max(500.0, baseline.weekly_dplus_m or 600.0)
        week_index = 0
        while cursor <= end:
            cycle = self._cycle_for_date(cycles, cursor)
            phase = (cycle.phase if cycle else "development")
            # 3:1 load pattern, with taper/recovery overrides
            load_factor = [0.85, 0.95, 1.05, 0.70][week_index % 4]
            if phase == "base":
                load_factor = [0.8, 0.9, 1.0, 0.75][week_index % 4]
            elif phase == "specific":
                load_factor = [0.9, 1.0, 1.1, 0.75][week_index % 4]
            elif phase == "taper":
                load_factor = 0.55
            elif phase == "recovery":
                load_factor = 0.5
            # progressive growth capped
            growth = min(1.25, 1.0 + (week_index * 0.01)) if phase in {"base", "development", "specific"} else 1.0
            target_hours = round(min(float(availability.get("hours_max") or 8) * 1.1, base_hours * load_factor * growth), 1)
            target_km = round(base_km * load_factor * growth, 1)
            target_dplus = int(round(base_dplus * load_factor * growth / 50.0) * 50)
            # Race week adjustments for B/C races
            race_goal = self._race_in_week(goals, cursor)
            notes = None
            if race_goal:
                if (race_goal.priority or "").upper() == "A":
                    phase = "taper" if phase != "recovery" else phase
                    target_hours = round(min(target_hours, base_hours * 0.6), 1)
                    target_km = round(min(target_km, base_km * 0.6), 1)
                    target_dplus = int(min(target_dplus, 600))
                    notes = f"Semaine objectif A: {race_goal.name}. Priorité fraîcheur/affûtage."
                else:
                    notes = f"Course {race_goal.priority or 'B/C'}: {race_goal.name}. Ajuster volume autour de la course."
                    target_hours = round(target_hours * 0.85, 1)
                    target_km = round(target_km * 0.85, 1)
            week = SportTrainingWeek(
                plan_id=plan.id,
                cycle_id=cycle.id if cycle else None,
                week_start=cursor,
                week_end=_sunday(cursor),
                phase=phase,
                target_hours=target_hours,
                target_km=target_km,
                target_dplus_m=target_dplus,
                target_sessions_run=int(availability.get("run_sessions_per_week") or 4),
                target_sessions_strength=int(availability.get("strength_sessions_per_week") or 2),
                load_target=round(target_hours * 10 + (target_dplus / 200), 1),
                status="planned",
                locked=False,
                notes=notes,
                summary_json={"week_index": week_index + 1},
            )
            weeks.append(week)
            cursor += timedelta(days=7)
            week_index += 1
        return weeks

    def _race_in_week(self, goals: list[SportGoal], week_start: date) -> SportGoal | None:
        week_end = _sunday(week_start)
        races = [g for g in goals if g.target_date and week_start <= g.target_date <= week_end and (g.status or "active") == "active"]
        if not races:
            return None
        prio = {"A": 0, "B": 1, "C": 2}
        return sorted(races, key=lambda g: prio.get((g.priority or "Z").upper(), 9))[0]

    def _build_sessions(self, plan: SportTrainingPlan, weeks: list[SportTrainingWeek], baseline: AthleteBaseline, availability: dict[str, Any], goals: list[SportGoal]) -> list[SportTrainingSession]:
        sessions: list[SportTrainingSession] = []
        run_count = int(availability.get("run_sessions_per_week") or 4)
        strength_count = int(availability.get("strength_sessions_per_week") or 2)
        for week in weeks:
            race = self._race_in_week(goals, week.week_start)
            sessions.extend(self._week_sessions(plan, week, baseline, run_count, strength_count, race, goals))
        return sessions

    def _week_sessions(self, plan: SportTrainingPlan, week: SportTrainingWeek, baseline: AthleteBaseline, run_count: int, strength_count: int, race: SportGoal | None, goals: list[SportGoal]) -> list[SportTrainingSession]:
        # jours: mar, mer, jeu, sam, dim (runs) + lun/ven (renfo) par défaut
        phase = week.phase
        run_days = [1, 2, 4, 5, 6]  # Tue,Wed,Fri,Sat,Sun
        strength_days = [0, 3]      # Mon,Thu
        if run_count <= 4:
            run_days = [1, 3, 5, 6]
        if run_count == 3:
            run_days = [1, 4, 6]
        run_days = run_days[:max(3, min(5, run_count))]
        strength_days = strength_days[:max(0, min(3, strength_count))]

        # volume targets
        total_km = float(week.target_km or 30)
        total_hours = float(week.target_hours or 6)
        total_dplus = int(week.target_dplus_m or 600)
        long_km = min(max(10.0, baseline.long_run_km * (1.05 if phase in {"base","development","specific"} else 0.8)), total_km * 0.45)
        if phase in {"taper", "recovery"}:
            long_km = min(long_km, max(8.0, total_km * 0.4))
        if race and (race.priority or "").upper() == "A":
            long_km = min(long_km, 16.0)

        # session templates by position
        templates = self._run_templates_for_phase(phase, race)
        # distribute km/d+
        remaining_km = max(0.0, total_km - long_km)
        remaining_dplus = max(0, total_dplus - int(long_km * 18))
        non_long = max(1, len(run_days) - 1)
        per_km = remaining_km / non_long
        per_dplus = int(remaining_dplus / non_long)

        result: list[SportTrainingSession] = []
        long_assigned = False
        run_idx = 0
        for day_offset in run_days:
            planned_date = week.week_start + timedelta(days=day_offset)
            template = templates[min(run_idx, len(templates)-1)]
            is_long = (template["session_type"] == "long_run") or (not long_assigned and day_offset in (5,6) and template["session_type"] in {"long_run","back_to_back"})
            if template["session_type"] == "long_run":
                is_long = True
            if is_long and not long_assigned:
                km = round(long_km, 1)
                dplus = int(round(max(150, total_dplus * 0.45) / 10) * 10)
                dur = int(max(60, km * (baseline.avg_pace_sec_km or 360) / 60 + dplus / 100 * 8))
                long_assigned = True
            else:
                km = round(max(5.0, per_km * template.get("km_factor", 1.0)), 1)
                dplus = int(max(50, per_dplus * template.get("dplus_factor", 1.0)))
                dur = int(max(35, km * (baseline.avg_pace_sec_km or 360) / 60 + dplus / 100 * 6))
            if phase == "taper":
                km = round(km * 0.75, 1); dur = int(dur * 0.75); dplus = int(dplus * 0.6)
            if phase == "recovery":
                km = round(min(km, 8.0), 1); dur = int(min(dur, 55)); dplus = int(min(dplus, 150))
            # ensure race day placeholder
            if race and planned_date == race.target_date:
                session = self._race_session(plan, week, race)
                result.append(session)
                run_idx += 1
                continue
            result.append(SportTrainingSession(
                plan_id=plan.id,
                week_id=week.id,
                planned_date=planned_date,
                sport_type="run",
                session_type=template["session_type"],
                title=template["title"],
                objective=template["objective"],
                duration_min=dur,
                distance_km=km,
                dplus_m=dplus,
                intensity_target=template["intensity"],
                hr_zone_target=template.get("hr_zone"),
                structure_json={"steps": template["steps"], "focus": template.get("focus", [])},
                nutrition_notes=template.get("nutrition"),
                status="planned",
                locked=False,
                actual_metrics_json={},
                coach_notes=template.get("coach_notes"),
            ))
            run_idx += 1

        # strength sessions
        for i, day_offset in enumerate(strength_days):
            planned_date = week.week_start + timedelta(days=day_offset)
            stype = "strength"
            title = "Renfo trail - gainage / jambes" if i == 0 else "Renfo trail - puissance / stabilité"
            objective = "Renforcer la résistance musculaire spécifique trail (montée/descente) et prévenir les blessures." if i == 0 else "Développer puissance et stabilité pour côtes, descentes et enchaînements."
            structure = {
                "steps": [
                    "échauffement 10 min mobilité active",
                    "Bloc principal 25-35 min (squats, fentes, step-up, mollets, gainage)",
                    "Travail excentrique/descente contrôlée 10 min" if i == 0 else "Pliométrie légère / côtes courtes en force 10 min",
                    "Retour au calme 5-10 min"
                ],
                "focus": ["muscular_endurance", "downhill" if i == 0 else "dplus", "core"]
            }
            dur = 45 if phase not in {"taper", "recovery"} else 30
            result.append(SportTrainingSession(
                plan_id=plan.id,
                week_id=week.id,
                planned_date=planned_date,
                sport_type="strength",
                session_type=stype,
                title=title,
                objective=objective,
                duration_min=dur,
                distance_km=None,
                dplus_m=None,
                intensity_target="RPE 5-6 / contrôlé" if phase != "taper" else "RPE 3-4 / très léger",
                hr_zone_target=None,
                structure_json=structure,
                status="planned",
                locked=False,
                actual_metrics_json={},
                coach_notes="Séance non verrouillée : peut être allégée en cas de fatigue musculaire ou proche course.",
            ))

        # ensure at least one recovery/mobility if heavy phase and no explicit easy day? not necessary.
        return sorted(result, key=lambda s: (s.planned_date, 0 if s.sport_type=="run" else 1))

    def _race_session(self, plan: SportTrainingPlan, week: SportTrainingWeek, race: SportGoal) -> SportTrainingSession:
        return SportTrainingSession(
            plan_id=plan.id,
            week_id=week.id,
            planned_date=race.target_date,
            sport_type="run",
            session_type="race_specific",
            title=f"Course objectif {race.priority or ''}: {race.name}".strip(),
            objective="Exécuter la stratégie de course. Gérer allure, nutrition, D+ et descentes. Priorité finition/gestion.",
            duration_min=int((race.target_duration_seconds or 0) / 60) if race.target_duration_seconds else None,
            distance_km=race.distance_km,
            dplus_m=int(race.elevation_gain_m) if race.elevation_gain_m else None,
            intensity_target="Effort course contrôlé (Z2/Z3 majoritaire ultra, selon stratégie)",
            hr_zone_target="Z2-Z3",
            structure_json={"steps": ["échauffement mobilité", "Départ prudent", "Gestion ravitos / allure", "Relance progressive si possible"], "race": {"priority": race.priority, "strategy": (race.metadata_json or {}).get("race_strategy")}},
            nutrition_notes="Tester nutrition/boisson à l'entraînement avant la course.",
            status="planned",
            locked=bool(race.is_locked),
            actual_metrics_json={},
            coach_notes="Course objectif. Les séances autour doivent favoriser la fraîcheur.",
        )


    def _run_templates_for_phase(self, phase: str, race: SportGoal | None) -> list[dict[str, Any]]:
        common_strength = ["endurance", "muscular_endurance"]
        if phase == "taper":
            return [
                {"session_type": "ef", "title": "EF relance", "objective": "Maintenir les sensations sans créer de fatigue.", "intensity": "Z1-Z2 très facile", "hr_zone": "Z1-Z2", "steps": ["15 min très facile", "20-35 min EF relâchée", "10 min retour calme"], "km_factor": 0.7, "dplus_factor": 0.5},
                {"session_type": "race_specific", "title": "Rappels allure course", "objective": "Rappeler l'allure cible et la foulée sans charge.", "intensity": "Z2 + quelques rappels Z3", "hr_zone": "Z2", "steps": ["15 min échauffement", "3x5 min allure course récup 3 min", "10 min retour calme"], "km_factor": 0.8, "dplus_factor": 0.5},
                {"session_type": "ef", "title": "Footing court", "objective": "Garder la fraîcheur.", "intensity": "Z1-Z2", "hr_zone": "Z1-Z2", "steps": ["30-45 min facile"], "km_factor": 0.6, "dplus_factor": 0.4},
                {"session_type": "long_run", "title": "Sortie longue légère", "objective": "Conserver l'endurance sans puiser.", "intensity": "Z2", "hr_zone": "Z2", "steps": ["Sortie continue facile", "Finir frais"], "km_factor": 1.0, "dplus_factor": 0.8, "nutrition": "Hydratation normale."},
            ]
        if phase == "recovery":
            return [
                {"session_type": "recovery", "title": "Récupération active", "objective": "Relancer la circulation, réduire les courbatures.", "intensity": "Z1", "hr_zone": "Z1", "steps": ["20-40 min très facile / marche-course possible"], "km_factor": 0.5, "dplus_factor": 0.2},
                {"session_type": "ef", "title": "EF très facile", "objective": "Reprise progressive.", "intensity": "Z1-Z2", "hr_zone": "Z1-Z2", "steps": ["30-45 min facile"], "km_factor": 0.7, "dplus_factor": 0.4},
                {"session_type": "mobility", "title": "Mobilité / marche active", "objective": "Récupération complète.", "intensity": "Très léger", "hr_zone": "Z1", "steps": ["30-45 min marche ou vélo très facile"], "km_factor": 0.4, "dplus_factor": 0.2},
                {"session_type": "long_run", "title": "Sortie longue très facile", "objective": "Revenir au volume sans stress.", "intensity": "Z1-Z2", "hr_zone": "Z1-Z2", "steps": ["Sortie facile terrain roulant"], "km_factor": 1.0, "dplus_factor": 0.5},
            ]
        if phase == "specific":
            return [
                {"session_type": "ef", "title": "EF endurance fondamentale", "objective": "Développer l'endurance aérobie et la résistance de base.", "intensity": "Z2 (conversation facile)", "hr_zone": "Z2", "steps": ["10 min échauffement", "Bloc EF continu", "5-10 min retour calme"], "km_factor": 0.9, "dplus_factor": 0.8, "focus": common_strength},
                {"session_type": "hills", "title": "Côtes D+ / puissance montée", "objective": "Améliorer la capacité à grimper et supporter le D+.", "intensity": "Z3-Z4 en montées", "hr_zone": "Z3-Z4", "steps": ["15 min échauffement", "6-10x montée 2-4 min / descente récup", "10 min retour calme"], "km_factor": 0.8, "dplus_factor": 1.8, "focus": ["dplus", "muscular_endurance"]},
                {"session_type": "threshold", "title": "Seuil / tempo trail", "objective": "Améliorer la capacité aérobie soutenue.", "intensity": "Z3/Z4 seuil", "hr_zone": "Z3-Z4", "steps": ["15 min échauffement", "2x12 min tempo récup 5 min", "10 min retour calme"], "km_factor": 1.0, "dplus_factor": 0.8, "focus": ["endurance"]},
                {"session_type": "downhill", "title": "Descente / excentrique", "objective": "Préparer les quadriceps aux descentes longues.", "intensity": "Z2 montée / contrôlé en descente", "hr_zone": "Z2-Z3", "steps": ["échauffement", "Boucles avec descente contrôlée 10-20 min", "Retour calme"], "km_factor": 0.8, "dplus_factor": 1.2, "focus": ["downhill", "muscular_endurance"]},
                {"session_type": "long_run", "title": "Sortie longue trail", "objective": "Endurance spécifique, gestion D+ et enchaînement d'efforts.", "intensity": "Z2 majoritaire", "hr_zone": "Z2", "steps": ["Sortie longue terrain vallonné", "Marche active en montées raides si besoin", "Finir relâché"], "km_factor": 1.0, "dplus_factor": 2.0, "focus": ["endurance", "dplus", "back_to_back"], "nutrition": "Tester alimentation/hydratation course."},
            ]
        # base / development
        return [
            {"session_type": "ef", "title": "EF endurance fondamentale", "objective": "Construire l'aérobie et la résistance.", "intensity": "Z2", "hr_zone": "Z2", "steps": ["10 min échauffement", "EF continue 35-60 min", "5 min retour calme"], "km_factor": 0.9, "dplus_factor": 0.7, "focus": common_strength},
            {"session_type": "hills", "title": "Côtes courtes", "objective": "Développer force de montée et D+.", "intensity": "Z3-Z4", "hr_zone": "Z3-Z4", "steps": ["15 min échauffement", "8x30-45s côte / retour récup", "10 min retour calme"], "km_factor": 0.7, "dplus_factor": 1.6, "focus": ["dplus", "muscular_endurance"]},
            {"session_type": "ef", "title": "EF vallonné / technique", "objective": "Volume facile et aisance terrain trail.", "intensity": "Z2", "hr_zone": "Z2", "steps": ["Sortie vallonnée facile", "Focus relâchement descente"], "km_factor": 1.0, "dplus_factor": 1.1, "focus": ["endurance", "downhill"]},
            {"session_type": "long_run", "title": "Sortie longue", "objective": "Endurance fondamentale + résistance musculaire.", "intensity": "Z2", "hr_zone": "Z2", "steps": ["Sortie longue progressive", "Dernier tiers stable"], "km_factor": 1.0, "dplus_factor": 1.7, "focus": ["endurance", "dplus"], "nutrition": "Boire régulièrement; tester ravito si >90 min."},
            {"session_type": "back_to_back", "title": "Enchaînement (back-to-back)", "objective": "Habituer le corps à courir avec fatigue résiduelle.", "intensity": "Z1-Z2", "hr_zone": "Z1-Z2", "steps": ["Sortie facile 45-75 min", "Terrain trail si possible"], "km_factor": 0.8, "dplus_factor": 1.0, "focus": ["back_to_back", "endurance"]},
        ]


    # ------------------------------------------------------------------
    # Retrieval / dashboard
    # ------------------------------------------------------------------

    async def _get_active_plan(self, athlete_id: int, season_year: int | None = None) -> SportTrainingPlan | None:
        stmt = select(SportTrainingPlan).where(SportTrainingPlan.athlete_id == athlete_id, SportTrainingPlan.status == "active")
        if season_year:
            stmt = stmt.where(SportTrainingPlan.season_year == season_year)
        stmt = stmt.order_by(SportTrainingPlan.updated_at.desc())
        return (await self.db.execute(stmt)).scalars().first()

    async def get_plan_detail(self, plan_id: int) -> SportTrainingPlan:
        stmt = (
            select(SportTrainingPlan)
            .where(SportTrainingPlan.id == plan_id)
            .options(
                selectinload(SportTrainingPlan.cycles),
                selectinload(SportTrainingPlan.weeks).selectinload(SportTrainingWeek.sessions),
                selectinload(SportTrainingPlan.adaptations),
            )
        )
        plan = (await self.db.execute(stmt)).scalars().first()
        if not plan:
            raise ValueError("Plan introuvable")
        # keep adaptations limited
        plan.adaptations = list(sorted(plan.adaptations, key=lambda a: a.created_at or datetime.min, reverse=True))[:50]
        return plan

    async def get_active_plan_detail(self, season_year: int = 2027) -> dict[str, Any] | None:
        athlete = await self.get_or_create_athlete()
        plan = await self._get_active_plan(athlete.id, season_year)
        if not plan:
            return None
        plan = await self.get_plan_detail(plan.id)
        return await self.serialize_plan(plan)

    async def serialize_plan(self, plan: SportTrainingPlan) -> dict[str, Any]:
        await self._refresh_actuals(plan)
        baseline = await self.compute_baseline()
        recovery = await self.sport.recovery_context()
        summary = await self._plan_summary(plan, baseline, recovery)
        weeks = []
        for w in sorted(plan.weeks, key=lambda x: x.week_start):
            weeks.append({
                "id": w.id, "plan_id": w.plan_id, "cycle_id": w.cycle_id, "week_start": _iso(w.week_start), "week_end": _iso(w.week_end),
                "phase": w.phase, "target_hours": w.target_hours, "target_km": w.target_km, "target_dplus_m": w.target_dplus_m,
                "target_sessions_run": w.target_sessions_run, "target_sessions_strength": w.target_sessions_strength, "load_target": w.load_target,
                "status": w.status, "locked": bool(w.locked), "notes": w.notes, "summary_json": w.summary_json or {},
                "sessions": [_session_snapshot(s) for s in sorted(w.sessions, key=lambda s: (s.planned_date, 0 if s.sport_type=="run" else 1))],
            })
        return {
            "id": plan.id, "athlete_id": plan.athlete_id, "name": plan.name, "season_year": plan.season_year, "status": plan.status,
            "start_date": _iso(plan.start_date), "end_date": _iso(plan.end_date),
            "availability_json": plan.availability_json or {}, "focus_json": plan.focus_json or {}, "goal_ids_json": plan.goal_ids_json or [],
            "generated_from_json": plan.generated_from_json or {}, "created_at": _iso(plan.created_at), "updated_at": _iso(plan.updated_at),
            "cycles": [{"id": c.id, "plan_id": c.plan_id, "objective_goal_id": c.objective_goal_id, "name": c.name, "cycle_type": c.cycle_type, "phase": c.phase, "start_date": _iso(c.start_date), "end_date": _iso(c.end_date), "focus_json": c.focus_json or {}} for c in sorted(plan.cycles, key=lambda c: c.start_date)],
            "weeks": weeks,
            "adaptations": [{"id": a.id, "plan_id": a.plan_id, "week_id": a.week_id, "session_id": a.session_id, "trigger_type": a.trigger_type, "trigger_source": a.trigger_source, "reason": a.reason, "before_json": a.before_json or {}, "after_json": a.after_json or {}, "data_json": a.data_json or {}, "created_at": _iso(a.created_at)} for a in list(plan.adaptations)[:30]],
            "summary": summary,
        }

    async def _refresh_actuals(self, plan: SportTrainingPlan) -> None:
        """Lie les séances planifiées aux activités Garmin réelles (par date/type) et met à jour les statuts passés."""
        athlete_id = plan.athlete_id
        start = plan.start_date or date.today()
        end = plan.end_date or date.today()
        stmt = select(SportActivity).where(SportActivity.athlete_id == athlete_id, SportActivity.started_at >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc), SportActivity.started_at <= datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc))
        activities = list((await self.db.execute(stmt)).scalars().all())
        by_date: dict[date, list[SportActivity]] = {}
        for a in activities:
            by_date.setdefault(a.started_at.date(), []).append(a)
        today = date.today()
        changed = False
        for week in plan.weeks:
            done_count = 0
            week_km = 0.0
            week_dplus = 0.0
            week_minutes = 0
            for s in sorted(week.sessions, key=lambda x: x.planned_date):
                day_acts = by_date.get(s.planned_date, [])
                match = self._match_activity(s, day_acts)
                if match:
                    s.actual_activity_id = match.id
                    metrics = {
                        "distance_km": _km(match.distance_m),
                        "duration_min": round((match.duration_seconds or 0) / 60),
                        "dplus_m": round(match.elevation_gain_m or 0),
                        "avg_hr": match.avg_heart_rate,
                        "max_hr": match.max_heart_rate,
                        "avg_pace": _fmt_pace(_pace_sec_km(match)),
                        "avg_power_w": match.avg_power_w,
                        "avg_cadence": match.avg_cadence,
                        "sport_type": match.sport_type,
                        "source_type": match.source_type,
                    }
                    s.actual_metrics_json = metrics
                    s.status = "completed" if s.status not in {"canceled"} else s.status
                    done_count += 1
                    week_km += float(metrics.get("distance_km") or 0)
                    week_dplus += float(metrics.get("dplus_m") or 0)
                    week_minutes += int(metrics.get("duration_min") or 0)
                    changed = True
                elif s.planned_date < today and s.status == "planned":
                    s.status = "skipped"
                    changed = True
                elif s.planned_date <= today and s.status == "completed":
                    done_count += 1
                    m = s.actual_metrics_json or {}
                    week_km += float(m.get("distance_km") or 0)
                    week_dplus += float(m.get("dplus_m") or 0)
                    week_minutes += int(m.get("duration_min") or 0)
            week.summary_json = {**(week.summary_json or {}), "actual_km": round(week_km, 2), "actual_dplus_m": round(week_dplus, 0), "actual_minutes": week_minutes, "completed_sessions": done_count, "planned_sessions": len(week.sessions)}
            # week status
            if week.week_end < today:
                week.status = "completed"
            elif week.week_start <= today <= week.week_end:
                week.status = "current"
        if changed:
            await self.db.flush()

    def _match_activity(self, session: SportTrainingSession, day_activities: list[SportActivity]) -> SportActivity | None:
        if not day_activities:
            return None
        runs = [a for a in day_activities if "run" in (a.sport_type or "").lower() or "trail" in (a.sport_type or "").lower() or "walk" in (a.sport_type or "").lower() or "hik" in (a.sport_type or "").lower()]
        strength = [a for a in day_activities if any(k in (a.sport_type or "").lower() for k in ["strength", "fitness", "cardio", "weight", "training"])]
        if session.sport_type == "strength":
            pool = strength or day_activities
        else:
            pool = runs or day_activities
        # pick closest by duration
        target = (session.duration_min or 45) * 60
        return sorted(pool, key=lambda a: abs((a.duration_seconds or 0) - target))[0] if pool else None


    async def _plan_summary(self, plan: SportTrainingPlan, baseline: AthleteBaseline, recovery: dict[str, Any]) -> dict[str, Any]:
        today = date.today()
        all_sessions = [s for w in plan.weeks for s in w.sessions]
        future = [s for s in all_sessions if s.planned_date >= today]
        past = [s for s in all_sessions if s.planned_date < today]
        completed = [s for s in past if s.status == "completed"]
        skipped = [s for s in past if s.status == "skipped"]
        next_session = sorted(future, key=lambda s: s.planned_date)[0] if future else None
        # week current
        current_week = next((w for w in plan.weeks if w.week_start <= today <= w.week_end), None)
        # load last 7 days
        recent_done = [s for s in all_sessions if (today - timedelta(days=7)) <= s.planned_date <= today and s.status == "completed"]
        recent_minutes = sum((s.actual_metrics_json or {}).get("duration_min") or 0 for s in recent_done)
        recent_km = sum(float((s.actual_metrics_json or {}).get("distance_km") or 0) for s in recent_done)
        recent_dplus = sum(float((s.actual_metrics_json or {}).get("dplus_m") or 0) for s in recent_done)
        compliance = round((len(completed) / len(past) * 100), 1) if past else None
        return {
            "today": _iso(today),
            "baseline": {
                "level": baseline.level_label,
                "weekly_km": baseline.weekly_km,
                "weekly_hours": baseline.weekly_hours,
                "weekly_dplus_m": baseline.weekly_dplus_m,
                "long_run_km": baseline.long_run_km,
                "avg_pace": _fmt_pace(baseline.avg_pace_sec_km),
                "history_weeks": baseline.history_weeks,
            },
            "recovery": {
                "available": recovery.get("available"),
                "latest": recovery.get("latest") or {},
                "sleep_available": recovery.get("sleep_available"),
                "hrv_available": recovery.get("hrv_available"),
                "sleep_unavailable_reason": recovery.get("sleep_unavailable_reason"),
                "hrv_unavailable_reason": recovery.get("hrv_unavailable_reason"),
            },
            "progress": {
                "planned_sessions": len(all_sessions),
                "completed_sessions": len(completed),
                "skipped_sessions": len(skipped),
                "future_sessions": len(future),
                "compliance_pct": compliance,
                "recent_7d": {"minutes": recent_minutes, "distance_km": round(recent_km, 2), "dplus_m": round(recent_dplus, 0), "sessions": len(recent_done)},
            },
            "current_week_id": current_week.id if current_week else None,
            "next_session": _session_snapshot(next_session) if next_session else None,
        }

    def _log_adaptation(self, plan: SportTrainingPlan, week: SportTrainingWeek | None, session: SportTrainingSession | None, trigger_type: str, trigger_source: str, reason: str, before: dict[str, Any], after: dict[str, Any], data: dict[str, Any]) -> None:
        self.db.add(SportPlanAdaptation(
            plan_id=plan.id,
            week_id=week.id if week else None,
            session_id=session.id if session else None,
            trigger_type=trigger_type,
            trigger_source=trigger_source,
            reason=reason,
            before_json=before,
            after_json=after,
            data_json=data,
        ))

    # ------------------------------------------------------------------
    # Adaptation engine (deterministic)
    # ------------------------------------------------------------------

    async def adapt_plan(self, plan_id: int, trigger_type: str = "manual", trigger_source: str = "user", reason: str | None = None, window_days: int = 28) -> dict[str, Any]:
        plan = await self.get_plan_detail(plan_id)
        await self._refresh_actuals(plan)
        baseline = await self.compute_baseline()
        recovery = await self.sport.recovery_context()
        today = date.today()
        horizon = today + timedelta(days=window_days)
        decisions: list[dict[str, Any]] = []
        changed = 0

        # Pre-compute signals (Garmin réel + séances complétées)
        planned_load = self._recent_load(plan, today)
        activity_load = await self._recent_activity_load(plan.athlete_id, today)
        recent_load = self._merge_load(planned_load, activity_load)
        fatigue = self._fatigue_signals(recovery, recent_load, baseline)
        race_soon = self._next_priority_race(plan, today)
        post_race = self._recent_race_done(plan, today)
        dplus_deficit = self._dplus_deficit(plan, today)

        # Rule 1: post-race recovery
        if post_race:
            for week in plan.weeks:
                if week.week_start <= today <= week.week_end or (week.week_start > today and week.week_start <= today + timedelta(days=14)):
                    if week.locked:
                        continue
                    before = _week_snapshot(week)
                    if week.phase != "recovery":
                        week.phase = "recovery"
                        week.target_hours = min(float(week.target_hours or 5), max(3.0, baseline.weekly_hours * 0.5))
                        week.target_km = min(float(week.target_km or 30), max(15.0, baseline.weekly_km * 0.5))
                        week.target_dplus_m = int(min(float(week.target_dplus_m or 500), 400))
                        week.notes = (week.notes or "") + " | Récupération post-course appliquée automatiquement."
                        for s in week.sessions:
                            if s.locked or s.planned_date < today or s.status in {"completed", "canceled"}:
                                continue
                            self._soften_session(s, factor=0.6, reason="Récupération post-course")
                        after = _week_snapshot(week)
                        self._log_adaptation(plan, week, None, "post_race_recovery", trigger_source,
                                             f"Course récente détectée ({post_race['name']}). Semaine allégée pour récupération.", before, after,
                                             {"race": post_race, "fatigue": fatigue})
                        decisions.append({"type": "post_race_recovery", "week_start": _iso(week.week_start)})
                        changed += 1

        # Rule 2: approaching A race -> taper
        if race_soon and race_soon.get("days_remaining") is not None and 0 < race_soon["days_remaining"] <= 21 and (race_soon.get("priority") == "A"):
            for week in plan.weeks:
                if week.week_start > today and week.week_start <= race_soon["date_obj"] and not week.locked:
                    before = _week_snapshot(week)
                    if week.phase != "taper":
                        week.phase = "taper"
                        week.target_hours = min(float(week.target_hours or 5), max(3.0, baseline.weekly_hours * 0.6))
                        week.target_km = min(float(week.target_km or 30), max(15.0, baseline.weekly_km * 0.6))
                        week.target_dplus_m = int(min(float(week.target_dplus_m or 500), 600))
                        week.notes = (week.notes or "") + f" | Affûtage automatique avant objectif A ({race_soon['name']})."
                        for s in week.sessions:
                            if s.locked or s.planned_date < today or s.status in {"completed", "canceled"}:
                                continue
                            if s.planned_date >= race_soon["date_obj"]:
                                continue
                            self._soften_session(s, factor=0.7, reason=f"Affûtage avant {race_soon['name']}")
                        after = _week_snapshot(week)
                        self._log_adaptation(plan, week, None, "taper_before_a_race", trigger_source,
                                             f"Objectif A dans {race_soon['days_remaining']} jours ({race_soon['name']}) : bascule en affûtage.", before, after,
                                             {"race": race_soon, "fatigue": fatigue})
                        decisions.append({"type": "taper", "week_start": _iso(week.week_start), "race": race_soon['name']})
                        changed += 1

        # Rule 3: fatigue / recovery (adaptation ciblée, proportionnée)
        if fatigue["level"] in {"high", "medium"}:
            fatigue_horizon = today + timedelta(days=14 if fatigue["level"] == "high" else 10)
            max_changes = 4 if fatigue["level"] == "high" else 2
            fatigue_changes = 0
            # Candidats triés par date proche (on allège d'abord les séances immédiatement suivantes)
            candidates: list[tuple[SportTrainingWeek, SportTrainingSession]] = []
            for week in plan.weeks:
                if week.locked or week.week_start < _monday(today) or week.week_start > fatigue_horizon:
                    continue
                for sess in sorted(week.sessions, key=lambda x: x.planned_date):
                    if sess.locked or sess.planned_date < today or sess.status in {"completed", "canceled"}:
                        continue
                    if sess.status == "adapted" and sess.last_adapted_at and (datetime.now(timezone.utc) - (sess.last_adapted_at if sess.last_adapted_at.tzinfo else sess.last_adapted_at.replace(tzinfo=timezone.utc))).total_seconds() < 6*3600:
                        continue
                    candidates.append((week, sess))

            def _mark_week(week: SportTrainingWeek, before: dict[str, Any]):
                nonlocal changed
                week.status = "adapted"
                week.notes = ((week.notes or "") + " | Adaptation récupération (ciblée).").strip()
                self._log_adaptation(plan, week, None, "week_fatigue_adaptation", trigger_source,
                                     "Adaptation ciblée de la semaine suite aux signaux de fatigue/récupération.", before, _week_snapshot(week), fatigue)
                decisions.append({"type": "fatigue", "week_start": _iso(week.week_start), "level": fatigue["level"]})

            touched_weeks: set[int] = set()
            week_befores: dict[int, dict[str, Any]] = {}
            for week, s in candidates:
                if fatigue_changes >= max_changes:
                    break
                # Priorité: remplacer intensité cardio si fatigue cardio, alléger renfo si fatigue musculaire, réduire sortie longue si high
                did = False
                if s.sport_type == "strength" and fatigue["muscular_fatigue"] and fatigue_changes < max_changes:
                    sb = _session_snapshot(s)
                    s.duration_min = max(25, int((s.duration_min or 45) * 0.75))
                    s.intensity_target = "RPE 3-4 / récupération (adapté fatigue musculaire)"
                    s.coach_notes = ((s.coach_notes or "") + " | Allégé : fatigue musculaire détectée.").strip()
                    s.status = "adapted" if s.status == "planned" else s.status
                    s.last_adapted_at = datetime.now(timezone.utc)
                    self._log_adaptation(plan, week, s, "fatigue_muscular_adaptation", trigger_source,
                                         "Fatigue musculaire/charge excentrique détectée : renfo allégé (adaptation ciblée).", sb, _session_snapshot(s), fatigue)
                    did = True
                elif s.session_type in {"threshold", "hills", "race_specific"} and fatigue["cardio_fatigue"] and fatigue_changes < max_changes:
                    sb = _session_snapshot(s)
                    s.session_type = "ef"
                    s.title = "EF récupération (adapté)"
                    s.objective = "Récupération active après signal de fatigue cardio/HRV."
                    s.intensity_target = "Z1-Z2"
                    s.hr_zone_target = "Z1-Z2"
                    s.duration_min = max(30, int((s.duration_min or 50) * 0.8))
                    s.structure_json = {"steps": ["10 min très facile", "20-35 min Z1-Z2", "5-10 min retour calme"], "focus": ["recovery", "endurance"]}
                    s.coach_notes = ((s.coach_notes or "") + " | Intensité remplacée par EF suite signal fatigue cardio.").strip()
                    s.status = "adapted"
                    s.last_adapted_at = datetime.now(timezone.utc)
                    self._log_adaptation(plan, week, s, "fatigue_cardio_adaptation", trigger_source,
                                         "Fatigue cardio/récupération détectée (readiness/HRV/sommeil/charge) : séance intense remplacée par EF (ciblée).", sb, _session_snapshot(s), fatigue)
                    did = True
                elif s.session_type == "long_run" and fatigue["level"] == "high" and fatigue_changes < max_changes:
                    sb = _session_snapshot(s)
                    s.distance_km = round(float(s.distance_km or 18) * 0.75, 1)
                    s.duration_min = max(45, int((s.duration_min or 90) * 0.75))
                    s.dplus_m = int((s.dplus_m or 300) * 0.7)
                    s.coach_notes = ((s.coach_notes or "") + " | Sortie longue réduite (fatigue élevée).").strip()
                    s.status = "adapted"
                    s.last_adapted_at = datetime.now(timezone.utc)
                    self._log_adaptation(plan, week, s, "fatigue_volume_adaptation", trigger_source,
                                         "Fatigue élevée : volume sortie longue réduit pour assimilation (ciblée).", sb, _session_snapshot(s), fatigue)
                    did = True
                if did:
                    if week.id not in week_befores:
                        week_befores[week.id] = _week_snapshot(week)
                    touched_weeks.add(week.id)
                    fatigue_changes += 1
                    changed += 1
            for week in plan.weeks:
                if week.id in touched_weeks:
                    _mark_week(week, week_befores.get(week.id, _week_snapshot(week)))

        # Rule 4: D+ deficit
        if dplus_deficit["deficit"] and not (fatigue["level"] == "high"):
            for week in plan.weeks:
                if week.locked or week.week_start < _monday(today) or week.week_start > today + timedelta(days=14):
                    continue
                # add/boost one hill session
                candidates = [s for s in week.sessions if not s.locked and s.planned_date >= today and s.sport_type == "run" and s.session_type in {"ef", "back_to_back"} and s.status == "planned"]
                if candidates:
                    s = candidates[0]
                    sb = _session_snapshot(s)
                    s.session_type = "hills"
                    s.title = "Côtes D+ (adapté déficit D+)"
                    s.objective = "Rattraper le déficit de dénivelé pour la préparation trail."
                    s.dplus_m = max(int(s.dplus_m or 200), int(dplus_deficit["target_per_week"] * 0.35))
                    s.intensity_target = "Z3 en montée / récup en descente"
                    s.hr_zone_target = "Z2-Z4"
                    s.structure_json = {"steps": ["15 min échauffement", "6-8x montée 3 min", "Descente récup", "10 min retour calme"], "focus": ["dplus", "muscular_endurance"]}
                    s.coach_notes = (s.coach_notes or "") + " | Remplacée pour déficit D+."
                    s.status = "adapted"
                    s.last_adapted_at = datetime.now(timezone.utc)
                    self._log_adaptation(plan, week, s, "dplus_deficit_adaptation", trigger_source,
                                         f"Déficit D+ détecté (réalisé {dplus_deficit['actual']} m vs cible {dplus_deficit['target']} m sur 14j). Ajout d'une séance côtes.",
                                         sb, _session_snapshot(s), dplus_deficit)
                    decisions.append({"type": "dplus_deficit", "week_start": _iso(week.week_start)})
                    changed += 1
                    break

        # Rule 5: missed sessions (last 7 days) -> redistribute lightly
        missed_recent = [s for w in plan.weeks for s in w.sessions if (today - timedelta(days=7)) <= s.planned_date < today and s.status == "skipped" and s.sport_type == "run"]
        if len(missed_recent) >= 2 and fatigue["level"] != "high":
            # don't overload; just extend one easy session in coming week
            for week in plan.weeks:
                if week.locked or not (week.week_start <= today + timedelta(days=7) and week.week_end >= today):
                    continue
                candidates = [s for s in week.sessions if not s.locked and s.planned_date >= today and s.status == "planned" and s.session_type == "ef"]
                if candidates:
                    s = candidates[0]
                    sb = _session_snapshot(s)
                    s.duration_min = int((s.duration_min or 45) + 10)
                    s.distance_km = round(float(s.distance_km or 7) + 1.5, 1)
                    s.coach_notes = (s.coach_notes or "") + " | Légère extension pour compenser séances manquées (sans surcharge)."
                    s.status = "adapted"
                    s.last_adapted_at = datetime.now(timezone.utc)
                    self._log_adaptation(plan, week, s, "missed_sessions_compensation", trigger_source,
                                         f"{len(missed_recent)} séances course manquées sur 7 jours : extension légère d'une séance EF (sans rattrapage agressif).",
                                         sb, _session_snapshot(s), {"missed_count": len(missed_recent)})
                    decisions.append({"type": "missed_sessions", "count": len(missed_recent)})
                    changed += 1
                    break

        if changed == 0:
            # évite le spam: on ne journalise l'absence de changement que pour les déclenchements manuels
            # ou si aucun événement équivalent récent n'existe.
            recent_same = None
            for a in (plan.adaptations or [])[:10]:
                if a.trigger_type == trigger_type and a.reason and "aucune adaptation nécessaire" in (a.reason or "").lower():
                    recent_same = a
                    break
            if trigger_type == "manual" or recent_same is None:
                self._log_adaptation(plan, None, None, trigger_type, trigger_source,
                                     reason or "Analyse effectuée : aucune adaptation nécessaire sur les séances futures non verrouillées.",
                                     {}, {}, {"fatigue": fatigue, "recent_load": recent_load, "race_soon": {k:v for k,v in (race_soon or {}).items() if k!='date_obj'}, "dplus_deficit": dplus_deficit, "post_race": post_race})
        if changed > 0 or trigger_type == "manual":
            plan.updated_at = datetime.now(timezone.utc)
        await self.db.commit()
        detail = await self.get_plan_detail(plan.id)
        return {"plan": await self.serialize_plan(detail), "changes_count": changed, "decisions": decisions, "fatigue": fatigue, "trigger_type": trigger_type}

    def _soften_session(self, s: SportTrainingSession, factor: float, reason: str) -> None:
        if s.locked or s.status in {"completed", "canceled"}:
            return
        before_status = s.status
        if s.sport_type == "strength":
            s.duration_min = max(20, int((s.duration_min or 40) * factor))
            s.intensity_target = "RPE 3-4 / léger"
        else:
            s.duration_min = max(25, int((s.duration_min or 45) * factor))
            s.distance_km = round(float(s.distance_km or 6) * factor, 1) if s.distance_km else None
            s.dplus_m = int((s.dplus_m or 100) * factor) if s.dplus_m else None
            if s.session_type in {"threshold", "hills", "race_specific"}:
                s.session_type = "ef"
                s.title = "EF adapté (récupération)"
                s.intensity_target = "Z1-Z2"
                s.hr_zone_target = "Z1-Z2"
                s.structure_json = {"steps": ["échauffement 10 min", "EF facile 20-40 min", "Retour calme 5 min"], "focus": ["recovery"]}
        s.status = "adapted" if before_status == "planned" else before_status
        s.coach_notes = ((s.coach_notes or "") + f" | {reason}").strip()
        s.last_adapted_at = datetime.now(timezone.utc)

    async def _recent_activity_load(self, athlete_id: int, today: date) -> dict[str, Any]:
        """Charge réelle Garmin (source de vérité) sur 7/14 jours."""
        start = datetime.combine(today - timedelta(days=14), datetime.min.time(), tzinfo=timezone.utc)
        stmt = select(SportActivity).where(SportActivity.athlete_id == athlete_id, SportActivity.started_at >= start)
        acts = list((await self.db.execute(stmt)).scalars().all())
        def agg(items):
            return {
                "count": len(items),
                "minutes": round(sum((a.duration_seconds or 0) for a in items) / 60),
                "km": round(sum((a.distance_m or 0) for a in items) / 1000.0, 2),
                "dplus_m": round(sum((a.elevation_gain_m or 0) for a in items), 0),
            }
        last7 = [a for a in acts if a.started_at.date() >= today - timedelta(days=7)]
        prev7 = [a for a in acts if today - timedelta(days=14) <= a.started_at.date() < today - timedelta(days=7)]
        return {"last7": agg(last7), "prev7": agg(prev7)}

    def _recent_load(self, plan: SportTrainingPlan, today: date) -> dict[str, Any]:
        sessions = [s for w in plan.weeks for s in w.sessions]
        last7 = [s for s in sessions if (today - timedelta(days=7)) <= s.planned_date <= today and s.status == "completed"]
        prev7 = [s for s in sessions if (today - timedelta(days=14)) <= s.planned_date < (today - timedelta(days=7)) and s.status == "completed"]
        def agg(items):
            return {
                "count": len(items),
                "minutes": sum(int((s.actual_metrics_json or {}).get("duration_min") or 0) for s in items),
                "km": round(sum(float((s.actual_metrics_json or {}).get("distance_km") or 0) for s in items), 2),
                "dplus_m": round(sum(float((s.actual_metrics_json or {}).get("dplus_m") or 0) for s in items), 0),
            }
        return {"last7": agg(last7), "prev7": agg(prev7)}

    def _merge_load(self, planned_load: dict[str, Any], activity_load: dict[str, Any]) -> dict[str, Any]:
        # Prend le max (source de vérité = Garmin réel) pour éviter de sous-estimer la charge.
        out = {}
        for k in ("last7", "prev7"):
            p = planned_load.get(k, {}) or {}
            a = activity_load.get(k, {}) or {}
            out[k] = {m: max(float(p.get(m) or 0), float(a.get(m) or 0)) for m in ("count","minutes","km","dplus_m")}
            out[k]["count"] = int(out[k]["count"])
        out["source"] = "max(planned_completed, garmin_activities)"
        return out

    def _fatigue_signals(self, recovery: dict[str, Any], recent_load: dict[str, Any], baseline: AthleteBaseline) -> dict[str, Any]:
        latest = (recovery.get("latest") or {}) if recovery.get("available") else {}
        readiness = _safe_float(latest.get("readiness_score"))
        hrv = _safe_float(latest.get("hrv_ms"))
        hrv_status = (latest.get("hrv_status") or "").lower()
        sleep_min = _safe_float(latest.get("sleep_total_minutes"))
        stress = _safe_float(latest.get("stress_avg"))
        body_battery = _safe_float(latest.get("body_battery"))
        reasons = []
        score = 0
        cardio = False
        muscular = False
        if readiness is not None:
            if readiness < 30: score += 3; cardio = True; reasons.append(f"readiness très basse ({readiness})")
            elif readiness < 45: score += 2; cardio = True; reasons.append(f"readiness basse ({readiness})")
        if sleep_min is not None:
            if sleep_min < 330: score += 2; cardio = True; reasons.append(f"sommeil court ({round(sleep_min/60,1)}h)")
            elif sleep_min < 420: score += 1; reasons.append(f"sommeil limite ({round(sleep_min/60,1)}h)")
        # HRV: prudence - une valeur basse isolée ne suffit pas; on pondérer avec statut/tendance.
        hrv_low = hrv is not None and hrv < 25
        hrv_unbalanced = hrv_status in {"low", "unbalanced"}
        if hrv_low and hrv_unbalanced:
            score += 2; cardio = True; reasons.append(f"HRV basse ({hrv} ms) et statut {hrv_status}")
        elif hrv_low and (readiness is not None and readiness < 50 or sleep_min is not None and sleep_min < 420):
            score += 2; cardio = True; reasons.append(f"HRV basse ({hrv} ms) confirmée par autres signaux")
        elif hrv_low:
            score += 1; reasons.append(f"HRV basse isolée ({hrv} ms) - surveillance (pas de réduction forte seule)")
        elif hrv_unbalanced:
            score += 1; cardio = True; reasons.append(f"statut HRV {hrv_status}")
        if stress is not None and stress > 55:
            score += 1; reasons.append(f"stress élevé ({stress})")
        if body_battery is not None and body_battery < 25:
            score += 1; reasons.append(f"body battery basse ({body_battery})")
        last7 = recent_load.get("last7", {})
        prev7 = recent_load.get("prev7", {})
        if (last7.get("dplus_m") or 0) > max(800, (baseline.weekly_dplus_m or 600) * 1.5):
            score += 2; muscular = True; reasons.append(f"charge D+ élevée sur 7j ({last7.get('dplus_m')} m)")
        if (last7.get("minutes") or 0) > max(600, (baseline.weekly_hours or 6) * 60 * 1.4):
            score += 1; muscular = True; reasons.append(f"volume élevé sur 7j ({last7.get('minutes')} min)")
        if (last7.get("km") or 0) > max(60, (baseline.weekly_km or 40) * 1.4):
            score += 1; muscular = True; reasons.append(f"kilométrage élevé sur 7j ({last7.get('km')} km)")
        # Hausse brutale vs semaine précédente
        if (prev7.get("minutes") or 0) > 0 and (last7.get("minutes") or 0) > (prev7.get("minutes") or 0) * 1.3:
            score += 1; muscular = True; reasons.append("progression de charge >30% vs semaine précédente")
        level = "high" if score >= 4 else "medium" if score >= 2 else "low"
        return {
            "level": level,
            "score": score,
            "cardio_fatigue": cardio,
            "muscular_fatigue": muscular,
            "reasons": reasons or ["Aucun signal de fatigue majeur sur les données disponibles."],
            "signals": {"readiness": readiness, "sleep_minutes": sleep_min, "hrv_ms": hrv, "hrv_status": hrv_status, "stress_avg": stress, "body_battery": body_battery},
            "missing_data": [k for k,v in {"readiness": readiness, "sleep": sleep_min, "hrv": hrv, "stress": stress, "body_battery": body_battery}.items() if v is None],
        }

    def _next_priority_race(self, plan: SportTrainingPlan, today: date) -> dict[str, Any] | None:
        # look into goals linked to plan
        # not loaded here; use generated_from? easier query not available; store minimal in summary by scanning sessions
        for w in plan.weeks:
            for s in w.sessions:
                if s.session_type == "race_specific" and s.planned_date >= today:
                    meta = (s.structure_json or {}).get("race") or {}
                    return {"name": s.title, "date": _iso(s.planned_date), "date_obj": s.planned_date, "days_remaining": (s.planned_date - today).days, "priority": meta.get("priority")}
        return None

    def _recent_race_done(self, plan: SportTrainingPlan, today: date) -> dict[str, Any] | None:
        for w in plan.weeks:
            for s in w.sessions:
                if s.session_type == "race_specific" and (today - timedelta(days=10)) <= s.planned_date <= today and s.status in {"completed", "planned"}:
                    # if planned but date passed and marked completed/skipped etc handled elsewhere
                    if s.planned_date < today or s.status == "completed":
                        return {"name": s.title, "date": _iso(s.planned_date)}
        return None

    def _dplus_deficit(self, plan: SportTrainingPlan, today: date) -> dict[str, Any]:
        start = today - timedelta(days=14)
        planned = 0
        actual = 0
        for w in plan.weeks:
            for s in w.sessions:
                if start <= s.planned_date <= today and s.sport_type == "run":
                    planned += int(s.dplus_m or 0)
                    actual += int((s.actual_metrics_json or {}).get("dplus_m") or 0)
        deficit = planned > 0 and actual < planned * 0.6
        return {"deficit": deficit, "actual": actual, "target": planned, "target_per_week": round(planned / 2) if planned else 600}


    # ------------------------------------------------------------------
    # Mutations / hooks
    # ------------------------------------------------------------------

    async def set_session_lock(self, session_id: int, locked: bool) -> SportTrainingSession:
        athlete = await self.get_or_create_athlete()
        stmt = select(SportTrainingSession).join(SportTrainingPlan).where(SportTrainingSession.id == session_id, SportTrainingPlan.athlete_id == athlete.id).options(selectinload(SportTrainingSession.week), selectinload(SportTrainingSession.plan))
        session = (await self.db.execute(stmt)).scalars().first()
        if not session:
            raise ValueError("Séance introuvable")
        before = _session_snapshot(session)
        session.locked = bool(locked)
        session.updated_at = datetime.now(timezone.utc)
        self._log_adaptation(session.plan, session.week, session, "session_lock_changed", "user",
                             f"Séance {'verrouillée' if locked else 'déverrouillée'} manuellement.", before, _session_snapshot(session), {})
        await self.db.commit()
        return session

    async def set_week_lock(self, week_id: int, locked: bool) -> SportTrainingWeek:
        athlete = await self.get_or_create_athlete()
        stmt = select(SportTrainingWeek).join(SportTrainingPlan).where(SportTrainingWeek.id == week_id, SportTrainingPlan.athlete_id == athlete.id).options(selectinload(SportTrainingWeek.plan), selectinload(SportTrainingWeek.sessions))
        week = (await self.db.execute(stmt)).scalars().first()
        if not week:
            raise ValueError("Semaine introuvable")
        before = _week_snapshot(week)
        week.locked = bool(locked)
        for s in week.sessions:
            if s.status not in {"completed"}:
                s.locked = bool(locked)
        week.updated_at = datetime.now(timezone.utc)
        self._log_adaptation(week.plan, week, None, "week_lock_changed", "user",
                             f"Semaine {'verrouillée' if locked else 'déverrouillée'} manuellement.", before, _week_snapshot(week), {"sessions_impacted": len(week.sessions)})
        await self.db.commit()
        return week

    async def adapt_after_garmin_sync(self, imported_count: int = 0) -> dict[str, Any] | None:
        athlete = await self.get_or_create_athlete()
        plan = await self._get_active_plan(athlete.id)
        if not plan:
            return None
        reason = f"Synchronisation Garmin: {imported_count} activité(s) importée(s). Analyse et adaptation des séances futures."
        return await self.adapt_plan(plan.id, trigger_type="garmin_sync", trigger_source="garmin", reason=reason, window_days=28)

    async def adapt_after_goal_change(self, goal_id: int, change: str) -> dict[str, Any] | None:
        athlete = await self.get_or_create_athlete()
        plan = await self._get_active_plan(athlete.id)
        if not plan:
            return None
        return await self.adapt_plan(plan.id, trigger_type="goal_change", trigger_source="user", reason=f"Objectif modifié ({change}) : réévaluation du plan.", window_days=45)

    async def record_activity_analysis_feedback(self, activity_id: int) -> dict[str, Any] | None:
        """Analyse une activité vs plan et retourne un feedback structuré (sans inventer de données)."""
        athlete = await self.get_or_create_athlete()
        activity = await self.db.get(SportActivity, activity_id)
        if not activity or activity.athlete_id != athlete.id:
            return None
        plan = await self._get_active_plan(athlete.id)
        planned_session = None
        if plan:
            detail = await self.get_plan_detail(plan.id)
            for w in detail.weeks:
                for s in w.sessions:
                    if s.actual_activity_id == activity_id or (s.planned_date == activity.started_at.date() and s.sport_type == "run"):
                        planned_session = s
                        break
                if planned_session:
                    break
        actual = {
            "distance_km": _km(activity.distance_m),
            "duration_min": round((activity.duration_seconds or 0) / 60),
            "dplus_m": round(activity.elevation_gain_m or 0),
            "avg_hr": activity.avg_heart_rate,
            "max_hr": activity.max_heart_rate,
            "avg_pace": _fmt_pace(_pace_sec_km(activity)),
            "avg_cadence": activity.avg_cadence,
            "avg_power_w": activity.avg_power_w,
            "sport_type": activity.sport_type,
        }
        gaps = []
        if planned_session:
            if planned_session.distance_km and actual["distance_km"] is not None:
                delta = round(actual["distance_km"] - planned_session.distance_km, 2)
                gaps.append({"metric": "distance_km", "planned": planned_session.distance_km, "actual": actual["distance_km"], "delta": delta})
            if planned_session.dplus_m and actual["dplus_m"] is not None:
                delta = round(actual["dplus_m"] - planned_session.dplus_m, 1)
                gaps.append({"metric": "dplus_m", "planned": planned_session.dplus_m, "actual": actual["dplus_m"], "delta": delta})
            if planned_session.duration_min and actual["duration_min"] is not None:
                delta = round(actual["duration_min"] - planned_session.duration_min, 1)
                gaps.append({"metric": "duration_min", "planned": planned_session.duration_min, "actual": actual["duration_min"], "delta": delta})
        missing = [k for k, v in actual.items() if v is None]
        return {
            "activity_id": activity_id,
            "planned_session": _session_snapshot(planned_session) if planned_session else None,
            "actual": actual,
            "gaps": gaps,
            "missing_data": missing,
            "message": "Analyse basée sur les données Garmin disponibles. Les métriques absentes ne sont pas inventées." if missing else "Analyse basée sur les données Garmin disponibles.",
        }
