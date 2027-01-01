import json
import logging
import os
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.orm import load_only, selectinload

from app.services.elevation import fetch_elevations
from app.models.sport import (SportActivity, SportActivityAnalysis, SportAgentExecution, SportAnalysis, SportAthlete,
                               SportAthleteObservation, SportGarminConnection, SportGoal, SportHealthDaily,
                               SportRecommendation, SportTrackPoint, SportTrainingCycle, SportTrainingPlan, Roadbook, RaceStrategy, Segment, NutritionProduct)
from app.models.user import User
from app.schemas.sport import (SportActivityCreate, SportGoalCreate, SportGoalUpdate, SportNormalizedActivity,
                                SportHeartRateConfig, SportObservationCreate)
from app.services.sport_normalizer import SportNormalizer
from app.services.sport_analysis import SportAnalysisEngine
from app.services.sport_ai import get_sport_ai_provider

logger = logging.getLogger(__name__)


def _to_number(raw: Any) -> float | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str):
        try:
            return float(raw)
        except ValueError:
            return None
    return None


def _dig(value: Any, *paths: str) -> Any:
    """Retourne la première valeur atteignable parmi des chemins de clés ('a.b.c')."""
    if not isinstance(value, dict):
        return None
    for path in paths:
        node: Any = value
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                node = None
                break
            node = node[part]
        if node is not None:
            return node
    return None


def _num(value: Any, *paths: str) -> float | None:
    return _to_number(_dig(value, *paths))


def _scalar(value: Any) -> Any:
    if isinstance(value, bool) or isinstance(value, (int, float, str)) or value is None:
        return value
    if isinstance(value, dict):
        for key in ("value", "status", "text", "label", "overall"):
            if key in value:
                return _scalar(value[key])
    return None


def _avg(values: list[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    return sum(present) / len(present) if present else None


def _minutes(seconds: float | None) -> int | None:
    return round(seconds / 60) if seconds else None

class SportService:
    def __init__(self, db: AsyncSession, current_user: User):
        self.db = db
        self.current_user = current_user

    async def get_or_create_athlete(self) -> SportAthlete:
        result = await self.db.execute(select(SportAthlete).where(SportAthlete.user_id == self.current_user.id))
        athlete = result.scalar_one_or_none()
        if athlete:
            return athlete
        athlete = SportAthlete(
            user_id=self.current_user.id,
            display_name=f"{self.current_user.first_name or ''} {self.current_user.last_name or ''}".strip() or self.current_user.username,
        )
        self.db.add(athlete)
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            result = await self.db.execute(select(SportAthlete).where(SportAthlete.user_id == self.current_user.id))
            athlete = result.scalar_one()
        return athlete

    async def create_activity(self, data: SportActivityCreate) -> dict:
        athlete = await self.get_or_create_athlete()
        normalized = SportNormalizer.from_mapping(data.model_dump(), source_type="manual")
        return await self._persist_normalized(athlete, normalized)

    async def import_activity(self, file: UploadFile) -> dict:
        content = await file.read()
        normalized = SportNormalizer.from_file(file.filename or "activity", content)
        upload_dir = os.getenv("UPLOAD_DIR", "/app/uploads/sport")
        os.makedirs(upload_dir, exist_ok=True)
        safe_name = f"{uuid4().hex}_{Path(file.filename or 'activity').name}"
        source_path = os.path.join(upload_dir, safe_name)
        with open(source_path, "wb") as handle:
            handle.write(content)
        normalized.source_file_path = source_path
        athlete = await self.get_or_create_athlete()
        return await self._persist_normalized(athlete, normalized)

    async def _persist_normalized(self, athlete: SportAthlete, normalized: SportNormalizedActivity) -> dict:
        activity = SportActivity(
            athlete_id=athlete.id,
            **normalized.model_dump(exclude={"track_points"}),
        )
        self.db.add(activity)
        await self.db.flush()
        for point in normalized.track_points:
            recorded_at = point.get("recorded_at")
            if isinstance(recorded_at, str):
                recorded_at = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
            self.db.add(SportTrackPoint(activity_id=activity.id, recorded_at=recorded_at, **{
                key: value for key, value in point.items() if key != "recorded_at"
            }))
        await self.db.commit()
        await self._calculate_and_store_activity_analysis(activity.id)
        return await self.get_activity(activity.id)

    async def _calculate_and_store_activity_analysis(self, activity_id: int) -> None:
        try:
            analysis = await self._calculate_activity_analysis(activity_id)
            if not analysis:
                return
            stored = await self.db.scalar(select(SportActivityAnalysis).where(SportActivityAnalysis.activity_id == activity_id))
            if stored:
                stored.analysis_json = analysis
                stored.status = "calculated"
            else:
                self.db.add(SportActivityAnalysis(activity_id=activity_id, analysis_json=analysis, status="calculated"))
            await self.db.commit()
        except Exception:
            await self.db.rollback()

    async def build_activity_ai_context(self, activity_id: int, deterministic: dict | None = None) -> dict | None:
        """Contexte IA complet d'une activité (débrief ponctuel + analyse automatique).

        Regroupe analyse déterministe, historique, objectifs, récupération,
        détail Garmin minute par minute et santé récente.
        """
        if deterministic is None:
            deterministic = await self._calculate_activity_analysis(activity_id)
        if deterministic is None:
            return None
        athlete = await self.get_or_create_athlete()
        activity = await self.db.scalar(select(SportActivity).where(
            SportActivity.id == activity_id, SportActivity.athlete_id == athlete.id,
        ))
        if activity is None:
            return None
        reference_day = activity.started_at.date()
        result = await self.db.execute(select(SportActivity).where(
            SportActivity.athlete_id == athlete.id,
            SportActivity.started_at >= datetime.combine(reference_day - timedelta(days=179), datetime.min.time()),
            SportActivity.started_at <= datetime.combine(reference_day, datetime.max.time()),
        ).order_by(SportActivity.started_at.desc()))
        activities = list(result.scalars().all())
        zones = (athlete.metadata_json or {}).get("heart_rate_zones")
        weekly = SportAnalysisEngine.analyze_period(activities, reference_day - timedelta(days=27), reference_day, reference_day - timedelta(days=55), zones)
        goals_result = await self.db.execute(select(SportGoal).where(SportGoal.athlete_id == athlete.id))
        goals = list(goals_result.scalars().all())
        context = SportAnalysisEngine.build_context(
            {"display_name": athlete.display_name, "profile": SportAnalysisEngine.athlete_profile(activities, goals),
             "heart_rate": zones}, activities[:3], weekly, None, goals,
            recovery=await self.recovery_context(reference_day),
        )
        context["current_activity"] = deterministic
        detail = SportAnalysisEngine.activity_detail(activity, curve_points=20)
        if detail:
            context["current_activity"]["detail"] = detail
        context["health"] = await self.health_context(7, reference=reference_day)
        return context

    async def generate_activity_ai_analysis(self, activity_id: int) -> bool:
        """Generate the optional AI summary without affecting activity persistence."""
        try:
            deterministic = await self._calculate_activity_analysis(activity_id)
            if deterministic is None:
                return False
            await self._calculate_and_store_activity_analysis(activity_id)
            stored = await self.db.scalar(select(SportActivityAnalysis).where(SportActivityAnalysis.activity_id == activity_id))
            if stored is None:
                return False
            stored.ai_attempts = (stored.ai_attempts or 0) + 1
            stored.ai_status = "pending"
            stored.ai_error = None
            await self.db.commit()

            context = await self.build_activity_ai_context(activity_id, deterministic)
            if context is None:
                return False
            answer = await get_sport_ai_provider().answer(
                "Raconte-moi cette sortie comme si on la débriefait ensemble après la douche : "
                "ce que les chiffres racontent, ce qui a bien fonctionné, ce qui peut progresser, "
                "puis un conseil concret pour la suite. Appuie-toi sur toutes les données détaillées "
                "quand elles éclairent le propos : courbe minute par minute, segments kilométriques, "
                "cadence, puissance, dénivelé, FC. Ton naturel de coach complice : phrases courtes, "
                "vocabulaire simple, tutoiement, humour léger et décalé présent naturellement "
                "(~1 touche, 0 si fatigue, 2 si long), jamais forcé. Vocabulaire trail/endurance "
                "occasionnel bienvenu (D+, cailloux, sentiers, ravitaillement, mental, bâtons). "
                "Compare avec l'historique : tendances > donnée isolée. Pas de félicitations vides : "
                "félicite sur la base des données. Séance difficile = humour doux, explicatif, jamais "
                "culpabilisant. Fatigue = humour réduit, priorité récup. Structure libre mais claire : "
                "ce que je vois / ce que ça signifie / mon avis / petite touche coach. "
                "Termine sur un conseil applicable et une note motivante.",
                context,
            )
            stored.ai_analysis_json = {"answer": answer.get("answer"), "provider": answer.get("provider"), "sources": answer.get("sources", [])}
            stored.ai_status = "available" if answer.get("available") else "unavailable"
            stored.ai_generated_at = datetime.now(timezone.utc)
            stored.ai_error = None
            await self.db.commit()
            return True
        except Exception as exc:
            await self.db.rollback()
            logger.exception("Sport AI analysis failed for activity %s", activity_id)
            stored = await self.db.scalar(select(SportActivityAnalysis).where(SportActivityAnalysis.activity_id == activity_id))
            if stored:
                stored.ai_status = "failed"
                stored.ai_error = str(exc)[:1000]
                try:
                    await self.db.commit()
                except Exception:
                    await self.db.rollback()
            return False

    async def _calculate_activity_analysis(self, activity_id: int) -> dict | None:
        athlete = await self.get_or_create_athlete()
        result = await self.db.execute(
            select(SportActivity).options(selectinload(SportActivity.track_points)).where(
                SportActivity.id == activity_id,
                SportActivity.athlete_id == athlete.id,
            )
        )
        activity = result.scalar_one_or_none()
        if not activity:
            return None
        similar_result = await self.db.execute(
            select(SportActivity).where(
                SportActivity.athlete_id == athlete.id,
                SportActivity.id != activity_id,
                SportActivity.sport_type == activity.sport_type,
            ).order_by(SportActivity.started_at.desc()).limit(20)
        )
        zones = (athlete.metadata_json or {}).get("heart_rate_zones")
        return SportAnalysisEngine.analyze_activity(activity, similar_result.scalars().all(), zones)

    async def list_activities(self, page: int, page_size: int) -> dict:
        athlete = await self.get_or_create_athlete()
        columns = [
            SportActivity.id, SportActivity.sport_type, SportActivity.activity_name, SportActivity.started_at,
            SportActivity.duration_seconds, SportActivity.distance_m, SportActivity.elevation_gain_m,
            SportActivity.elevation_loss_m, SportActivity.avg_speed_m_s, SportActivity.avg_pace_sec_km,
            SportActivity.avg_heart_rate, SportActivity.max_heart_rate, SportActivity.avg_cadence,
            SportActivity.avg_power_w, SportActivity.calories, SportActivity.temperature_c,
            SportActivity.source_type, SportActivity.source_file_name, SportActivity.external_id,
        ]
        query = select(SportActivity).options(load_only(*columns)).where(SportActivity.athlete_id == athlete.id).order_by(SportActivity.started_at.desc())
        total = (await self.db.execute(select(func.count(SportActivity.id)).where(SportActivity.athlete_id == athlete.id))).scalar() or 0
        result = await self.db.execute(query.offset((page - 1) * page_size).limit(page_size))
        items = [item for item in result.scalars().all()]
        return {"items": items, "total": total, "page": page, "page_size": page_size, "total_pages": max(1, -(-total // page_size))}

    async def get_activity(self, activity_id: int) -> Optional[dict]:
        athlete = await self.get_or_create_athlete()
        result = await self.db.execute(
            select(SportActivity).where(SportActivity.id == activity_id, SportActivity.athlete_id == athlete.id)
        )
        return result.scalar_one_or_none()

    async def dashboard(self, period_days: int = 28) -> dict:
        athlete = await self.get_or_create_athlete()
        period_days = period_days if period_days in {7, 28, 90, 365} else 28
        today = datetime.now(timezone.utc).date()
        period_start = today - timedelta(days=period_days - 1)
        previous_start = period_start - timedelta(days=period_days)
        calendar_start = today - timedelta(days=83)
        query_start = min(period_start, previous_start, calendar_start)
        columns = (
            SportActivity.id, SportActivity.sport_type, SportActivity.activity_name, SportActivity.started_at,
            SportActivity.duration_seconds, SportActivity.distance_m, SportActivity.elevation_gain_m,
            SportActivity.elevation_loss_m, SportActivity.avg_speed_m_s, SportActivity.avg_pace_sec_km,
            SportActivity.avg_heart_rate, SportActivity.max_heart_rate, SportActivity.avg_cadence,
            SportActivity.avg_power_w, SportActivity.calories, SportActivity.temperature_c,
            SportActivity.source_type, SportActivity.source_file_name, SportActivity.external_id,
        )
        result = await self.db.execute(
            select(SportActivity).options(load_only(*columns)).where(
                SportActivity.athlete_id == athlete.id,
                SportActivity.started_at >= datetime.combine(query_start, datetime.min.time()),
            ).order_by(SportActivity.started_at.desc())
        )
        activities = list(result.scalars().all())
        current = [item for item in activities if period_start <= item.started_at.date() <= today]
        previous = [item for item in activities if previous_start <= item.started_at.date() < period_start]
        # Le schema du dashboard expose aussi les roadbooks liés à chaque
        # objectif; charger les relations via list_goals évite un lazy load
        # synchrone lors de la validation de réponse FastAPI/SQLAlchemy async.
        goals = await self.list_goals()
        athlete_zones = (athlete.metadata_json or {}).get("heart_rate_zones")
        current_summary = self._summary(current)
        previous_summary = self._summary(previous)
        summary = {
            **current_summary,
            "previous": previous_summary,
        }
        return {
            "period_days": period_days,
            "period_start": period_start,
            "period_end": today,
            "summary": summary,
            "trends": self._trends(current_summary, previous_summary),
            "daily": self._daily(current, period_start, today),
            "weekly": self._weekly(activities, today),
            "sports": self._sports(current),
            "calendar": self._calendar(activities, calendar_start, today),
            "heart_rate": self._heart_rate(current),
            "elevation": self._elevation(activities, today),
            "latest_activity": activities[0] if activities else None,
            "recent_activities": activities[:6],
            "goals": goals,
            "goal_analysis": SportAnalysisEngine.analyze_goals(goals, activities, today),
            "ai": {"available": True, "provider": "local", "llm": False},
            "analysis": SportAnalysisEngine.analyze_period(
                activities,
                period_start,
                today,
                previous_start,
                athlete_zones,
            ),
        }

    async def health(self, period_days: int = 28, *, reference: date | None = None) -> dict:
        """Séries de santé quotidiennes (Garmin) sur la période demandée."""
        athlete = await self.get_or_create_athlete()
        period_days = period_days if period_days in {7, 14, 28, 90} else 28
        today = reference or datetime.now(timezone.utc).date()
        start = today - timedelta(days=period_days - 1)
        result = await self.db.execute(
            select(SportHealthDaily).where(
                SportHealthDaily.athlete_id == athlete.id,
                SportHealthDaily.day >= start,
                SportHealthDaily.day <= today,
            )
        )
        rows = sorted(result.scalars().all(), key=lambda row: row.day)

        series: dict[str, list[dict[str, Any]]] = {
            "heart_rate": [], "sleep": [], "hrv": [], "stress": [], "body_battery": [],
            "steps": [], "spo2": [], "respiration": [], "readiness": [],
        }

        def push(key: str, item: dict[str, Any]) -> None:
            if any(value is not None for name, value in item.items() if name != "date"):
                series[key].append(item)

        for row in rows:
            data = row.health_json or {}
            day = row.day.isoformat()

            heart_rates = data.get("heart_rates")
            resting_hr = data.get("resting_hr")
            resting = _num(resting_hr, "restingHR", "resting_hr", "rhr") or _num(heart_rates, "restingHeartRate", "restingHR", "resting_hr")
            if resting is None:
                summaries = _dig(resting_hr, "metricSummaries")
                if isinstance(summaries, list):
                    for entry in summaries:
                        candidate = _num(entry, "value")
                        if candidate is not None:
                            resting = candidate
                            break
            push("heart_rate", {
                "date": day,
                "resting": resting,
                "avg": _num(heart_rates, "avgHR", "averageHR", "avgHeartRate"),
                "max": _num(heart_rates, "maxHR", "max_hr", "maxHeartRate"),
            })

            sleep = data.get("sleep")
            if sleep:
                dto = _dig(sleep, "dailySleepDTO")
                total = _num(sleep, "sleepTimeSeconds", "totalSleepSeconds") or _num(dto, "sleepTimeSeconds", "totalSleepSeconds")
                score = (
                    _num(sleep, "sleepScore", "overallScore", "score.value", "sleepScores.value", "sleepScores.overall.value")
                    or _num(dto, "sleepScore", "score", "sleepScores.overall.value")
                )
                push("sleep", {
                    "date": day,
                    "total_minutes": round(total / 60) if total else None,
                    "score": score,
                    "deep_minutes": _minutes(_num(sleep, "deepSleepSeconds") or _num(dto, "deepSleepSeconds")),
                    "light_minutes": _minutes(_num(sleep, "lightSleepSeconds") or _num(dto, "lightSleepSeconds")),
                    "rem_minutes": _minutes(_num(sleep, "remSleepSeconds") or _num(dto, "remSleepSeconds")),
                    "awake_minutes": _minutes(_num(sleep, "awakeTimeSeconds", "awakeSleepSeconds") or _num(dto, "awakeTimeSeconds", "awakeSleepSeconds")),
                })

            hrv = data.get("hrv")
            if hrv:
                push("hrv", {
                    "date": day,
                    "value": _num(hrv, "hrv", "hrvValue", "avgHrv", "avg", "averageHRV", "hrvSummary.lastNightAvg", "hrvSummary.weeklyAvg"),
                    "status": _scalar(_dig(hrv, "status", "hrvStatus", "weeklyStatus", "hrvSummary.status")),
                })

            stress = data.get("stress")
            if stress:
                push("stress", {
                    "date": day,
                    "avg": _num(stress, "avgStressLevel", "averageStressLevel", "avgStress", "stressLevel"),
                    "max": _num(stress, "maxStressLevel", "maximumStressLevel", "maxStress"),
                })

            body_battery = data.get("body_battery")
            if body_battery:
                source = body_battery
                if isinstance(body_battery, list):
                    source = body_battery[0] if body_battery else {}
                values = source.get("bodyBatteryValuesArray") if isinstance(source, dict) else None
                numbers = []
                for entry in values if isinstance(values, list) else []:
                    raw = entry[1] if isinstance(entry, (list, tuple)) and len(entry) > 1 else entry
                    number = _to_number(raw)
                    if number is not None:
                        numbers.append(number)
                push("body_battery", {
                    "date": day,
                    "min": min(numbers) if numbers else _num(source, "bodyBattery", "value", "score"),
                    "max": max(numbers) if numbers else None,
                    "last": numbers[-1] if numbers else _num(source, "bodyBattery", "value", "score"),
                })

            daily_steps = data.get("daily_steps")
            if isinstance(daily_steps, list):
                daily_steps = daily_steps[0] if daily_steps else None
            daily_summary = data.get("daily_summary")
            push("steps", {
                "date": day,
                "steps": _num(daily_steps, "steps", "stepValue", "totalSteps") or _num(daily_summary, "steps", "stepValue", "totalSteps"),
                "calories": _num(daily_summary, "calories", "totalCalories", "activeKilocalories"),
                "moderate_minutes": _num(daily_summary, "moderateActivityMinutes"),
                "vigorous_minutes": _num(daily_summary, "vigorousActivityMinutes"),
            })

            spo2 = data.get("spo2")
            if spo2:
                push("spo2", {"date": day, "value": _num(spo2, "averageSpO2", "avgSpO2", "spo2Average", "averageSpo2", "spo2", "value")})

            respiration = data.get("respiration")
            if respiration:
                push("respiration", {"date": day, "value": _num(respiration, "avgWakingRespirationValue", "averageRespirationValue", "avgRespirationValue", "respirationValue", "avg", "value")})

            readiness = data.get("readiness")
            if isinstance(readiness, list):
                entries = [item for item in readiness if isinstance(item, dict)]
                matching = [item for item in entries if str(item.get("calendarDate") or "")[:10] == day]
                readiness = (matching or entries)[-1] if (matching or entries) else None
            if readiness:
                push("readiness", {
                    "date": day,
                    "score": _num(readiness, "score", "trainingReadinessScore", "readinessScore", "value"),
                    "status": _scalar(_dig(readiness, "status", "trainingStatus", "level")),
                })

        summary = {
            "days_with_data": len(rows),
            "resting_hr_avg": _avg([item.get("resting") for item in series["heart_rate"]]),
            "sleep_total_avg_minutes": _avg([item.get("total_minutes") for item in series["sleep"]]),
            "sleep_score_avg": _avg([item.get("score") for item in series["sleep"]]),
            "hrv_avg": _avg([item.get("value") for item in series["hrv"]]),
            "stress_avg": _avg([item.get("avg") for item in series["stress"]]),
            "body_battery_last": series["body_battery"][-1].get("last") if series["body_battery"] else None,
            "body_battery_day": series["body_battery"][-1].get("date") if series["body_battery"] else None,
            "steps_avg": _avg([item.get("steps") for item in series["steps"]]),
            "spo2_avg": _avg([item.get("value") for item in series["spo2"]]),
            "respiration_avg": _avg([item.get("value") for item in series["respiration"]]),
            "readiness_last": series["readiness"][-1].get("score") if series["readiness"] else None,
            "readiness_day": series["readiness"][-1].get("date") if series["readiness"] else None,
        }
        return {
            "period_days": period_days,
            "period_start": start,
            "period_end": today,
            "days_available": len(rows),
            "summary": summary,
            "series": series,
        }

    async def recovery_context(self, reference: date | None = None) -> dict:
        """Données de récupération (readiness, sommeil, HRV, stress) pour l'IA."""
        data = await self.health(7, reference=reference)
        if not data["days_available"]:
            return {"available": False, "reason": "Aucune donnée de récupération disponible"}
        series = data["series"]
        summary = data["summary"]

        def latest_item(key: str) -> dict | None:
            items = series.get(key) or []
            return items[-1] if items else None

        def latest(key: str, field: str) -> Any:
            item = latest_item(key)
            return item.get(field) if item else None

        def latest_day(key: str) -> str | None:
            item = latest_item(key)
            return item.get("date") if item else None

        # Garmin n'expose le Body Battery du jour courant qu'après sa clôture :
        # on signale séparément la valeur du jour pour éviter à l'IA de
        # présenter la fin de journée de la veille comme l'état du réveil.
        body_battery_items = series.get("body_battery") or []
        today_iso = data["period_end"].isoformat()
        body_battery_today = next(
            (item for item in reversed(body_battery_items) if item.get("date") == today_iso), None
        )

        # Garmin date le sommeil par le jour de réveil. Seules les valeurs du
        # jour de référence décrivent la nuit écoulée : sans ce contrôle,
        # l'IA recevrait le sommeil du jour précédent (non daté) et le
        # présenterait comme la dernière nuit. Si la nuit n'est pas encore
        # synchronisée, on l'annonce explicitement au lieu de retomber dessus.
        sleep_items = series.get("sleep") or []
        sleep_today = next(
            (item for item in reversed(sleep_items) if item.get("date") == today_iso), None
        )

        # Même règle pour le HRV : Garmin le publie par matinée (jour de
        # réveil). Sans contrôle, l'IA présenterait le HRV du jour précédent
        # comme celui de la nuit écoulée.
        hrv_items = series.get("hrv") or []
        hrv_today = next(
            (item for item in reversed(hrv_items) if item.get("date") == today_iso), None
        )

        return {
            "available": True,
            "days_with_data": data["days_available"],
            "reference_day": data["period_end"].isoformat(),
            "body_battery_today": body_battery_today.get("last") if body_battery_today else None,
            "sleep_available": sleep_today is not None,
            "sleep_day": sleep_today.get("date") if sleep_today else None,
            "sleep_unavailable_reason": (
                None
                if sleep_today is not None
                else f"Sommeil de la nuit écoulée (jour {today_iso}) non synchronisé dans Garmin Connect."
            ),
            "hrv_available": hrv_today is not None,
            "hrv_day": hrv_today.get("date") if hrv_today else None,
            "hrv_today": hrv_today.get("value") if hrv_today else None,
            "hrv_today_status": hrv_today.get("status") if hrv_today else None,
            "hrv_unavailable_reason": (
                None
                if hrv_today is not None
                else f"HRV de la nuit écoulée (jour {today_iso}) non synchronisé dans Garmin Connect."
            ),
            "latest": {
                "readiness_score": latest("readiness", "score"),
                "readiness_status": latest("readiness", "status"),
                "readiness_day": latest_day("readiness"),
                "sleep_score": sleep_today.get("score") if sleep_today else None,
                "sleep_total_minutes": sleep_today.get("total_minutes") if sleep_today else None,
                "hrv_ms": latest("hrv", "value"),
                "hrv_status": latest("hrv", "status"),
                "hrv_day": latest_day("hrv"),
                "resting_hr": latest("heart_rate", "resting"),
                "resting_hr_day": latest_day("heart_rate"),
                "stress_avg": latest("stress", "avg"),
                "stress_day": latest_day("stress"),
                "body_battery": latest("body_battery", "last"),
                "body_battery_day": body_battery_items[-1].get("date") if body_battery_items else None,
                "spo2": latest("spo2", "value"),
                "spo2_day": latest_day("spo2"),
            },
            "period_averages": {
                "sleep_score": summary.get("sleep_score_avg"),
                "sleep_total_minutes": summary.get("sleep_total_avg_minutes"),
                "hrv": summary.get("hrv_avg"),
                "resting_hr": summary.get("resting_hr_avg"),
                "stress": summary.get("stress_avg"),
                "steps": summary.get("steps_avg"),
            },
        }

    _HEALTH_CONTEXT_FIELDS: tuple[tuple[str, str, str, str], ...] = (
        ("heart_rate", "rhr", "resting", "fc_repos"),
        ("heart_rate", "avg", "avg", "fc_moy"),
        ("heart_rate", "hmax", "max", "fc_max"),
        ("sleep", "tmin", "total_minutes", "sommeil_min"),
        ("sleep", "ssc", "score", "score_sommeil"),
        ("sleep", "deep", "deep_minutes", "sommeil_profond_min"),
        ("sleep", "lt", "light_minutes", "sommeil_leger_min"),
        ("sleep", "rem", "rem_minutes", "rem_min"),
        ("sleep", "awk", "awake_minutes", "eveil_min"),
        ("hrv", "hrv", "value", "hrv_ms"),
        ("hrv", "hst", "status", "hrv_statut"),
        ("stress", "sta", "avg", "stress_moy"),
        ("stress", "stm", "max", "stress_max"),
        ("body_battery", "bbn", "min", "body_battery_min"),
        ("body_battery", "bbx", "max", "body_battery_max"),
        ("body_battery", "bbl", "last", "body_battery_fin"),
        ("steps", "stp", "steps", "pas"),
        ("steps", "kcal", "calories", "kcal"),
        ("steps", "mod", "moderate_minutes", "moderate_min"),
        ("steps", "vig", "vigorous_minutes", "vigoureux_min"),
        ("spo2", "o2", "value", "spo2"),
        ("respiration", "rsp", "value", "respiration"),
        ("readiness", "rds", "score", "readiness"),
        ("readiness", "rst", "status", "readiness_statut"),
    )

    async def health_context(self, period_days: int = 90, *, reference: date | None = None) -> dict:
        """Santé quotidienne en format tabulaire compact destiné au prompt IA.

        L'AI Gateway (tier gratuit) refuse les entrées au-delà d'une limite de
        tokens : le format brut de health() fait ~5 000 tokens, cette version
        compacte (~2 500 tokens) conserve toutes les séries et tous les jours.
        Les colonnes sans aucune valeur sont retirées.
        """
        data = await self.health(period_days, reference=reference)
        by_day: dict[str, dict[str, Any]] = {}
        for key, code, field, _ in self._HEALTH_CONTEXT_FIELDS:
            for item in data["series"].get(key) or []:
                value = item.get(field)
                if value is None:
                    continue
                if isinstance(value, float) and value.is_integer():
                    value = int(value)
                by_day.setdefault(item["date"], {})[code] = value
        used = [
            code for code in dict.fromkeys(code for _, code, _, _ in self._HEALTH_CONTEXT_FIELDS)
            if any(code in entry for entry in by_day.values())
        ]
        labels = {code: label for _, code, _, label in self._HEALTH_CONTEXT_FIELDS if code in used}
        summary = {
            key: (round(value, 1) if isinstance(value, float) else value)
            for key, value in data["summary"].items()
        }
        return {
            "period_days": data["period_days"],
            "period_end": data["period_end"].isoformat(),
            "days_with_data": data["days_available"],
            "columns": ["day", *used],
            "legend": "day=jour(MM-DD); " + "; ".join(f"{code}={label}" for code, label in labels.items()),
            "rows": [
                [day[5:]] + [by_day[day].get(code) for code in used]
                for day in sorted(by_day)
            ],
            "summary": summary,
        }

    async def analyze_period(self, period_days: int = 28) -> dict:
        athlete = await self.get_or_create_athlete()
        period_days = period_days if period_days in {7, 28, 90, 365} else 28
        today = datetime.now(timezone.utc).date()
        start = today - timedelta(days=period_days - 1)
        query_start = start - timedelta(days=period_days)
        result = await self.db.execute(
            select(SportActivity).where(
                SportActivity.athlete_id == athlete.id,
                SportActivity.started_at >= datetime.combine(query_start, datetime.min.time()),
            ).order_by(SportActivity.started_at.desc())
        )
        return SportAnalysisEngine.analyze_period(
            list(result.scalars().all()), start, today, query_start,
            (athlete.metadata_json or {}).get("heart_rate_zones"),
        )

    async def analyze_activity(self, activity_id: int) -> dict:
        analysis = await self._calculate_activity_analysis(activity_id)
        if analysis is None:
            return {}
        await self._calculate_and_store_activity_analysis(activity_id)
        stored = await self.db.scalar(select(SportActivityAnalysis).where(SportActivityAnalysis.activity_id == activity_id))
        if stored:
            analysis["ai_analysis"] = {
                "status": stored.ai_status,
                "result": stored.ai_analysis_json,
                "generated_at": stored.ai_generated_at,
                "attempts": stored.ai_attempts,
                "error": stored.ai_error,
            }
        return analysis

    async def analyze_week(self) -> dict:
        today = datetime.now(timezone.utc).date()
        start = today - timedelta(days=today.weekday())
        return await self._analyze_range(start, today, 7)

    async def analyze_month(self) -> dict:
        today = datetime.now(timezone.utc).date()
        start = today - timedelta(days=29)
        return await self._analyze_range(start, today, 30)

    async def analyze_day(self, day: date | None = None) -> dict:
        athlete = await self.get_or_create_athlete()
        target = day or datetime.now(timezone.utc).date()
        previous = target - timedelta(days=1)
        result = await self.db.execute(select(SportActivity).where(
            SportActivity.athlete_id == athlete.id,
            SportActivity.started_at >= datetime.combine(previous, datetime.min.time()),
        ))
        return SportAnalysisEngine.analyze_period(
            list(result.scalars().all()), target, target, previous,
            (athlete.metadata_json or {}).get("heart_rate_zones"),
        )

    async def analyze_goals(self) -> list[dict]:
        athlete = await self.get_or_create_athlete()
        activities_result = await self.db.execute(select(SportActivity).where(SportActivity.athlete_id == athlete.id))
        goals_result = await self.db.execute(select(SportGoal).where(SportGoal.athlete_id == athlete.id))
        return SportAnalysisEngine.analyze_goals(
            goals_result.scalars().all(), activities_result.scalars().all(), datetime.now(timezone.utc).date(),
        )

    async def athlete_profile(self) -> dict:
        athlete = await self.get_or_create_athlete()
        result = await self.db.execute(
            select(SportActivity).where(SportActivity.athlete_id == athlete.id).order_by(SportActivity.started_at.asc())
        )
        goals_result = await self.db.execute(select(SportGoal).where(SportGoal.athlete_id == athlete.id))
        goals = [{"name": goal.name, "goal_type": goal.goal_type, "target_value": goal.target_value,
                  "unit": goal.unit, "target_date": goal.target_date} for goal in goals_result.scalars().all()]
        metadata = athlete.metadata_json or {}
        return {
            "athlete_id": athlete.id,
            "display_name": athlete.display_name,
            "heart_rate": metadata.get("heart_rate_zones"),
            "profile": SportAnalysisEngine.athlete_profile(result.scalars().all(), goals),
        }

    async def update_heart_rate_config(self, config: SportHeartRateConfig) -> dict:
        athlete = await self.get_or_create_athlete()
        values = config.model_dump(exclude_none=True)
        if values.get("custom_zones") and values["custom_zones"] != sorted(values["custom_zones"]):
            raise ValueError("Les limites des zones cardiaques doivent être croissantes")
        metadata = dict(athlete.metadata_json or {})
        if values:
            metadata["heart_rate_zones"] = values
        else:
            metadata.pop("heart_rate_zones", None)
        athlete.metadata_json = metadata
        await self.db.commit()
        return await self.athlete_profile()

    async def _analyze_range(self, start: date, end: date, period_days: int) -> dict:
        athlete = await self.get_or_create_athlete()
        previous_start = start - timedelta(days=period_days)
        result = await self.db.execute(select(SportActivity).where(
            SportActivity.athlete_id == athlete.id,
            SportActivity.started_at >= datetime.combine(previous_start, datetime.min.time()),
        ))
        return SportAnalysisEngine.analyze_period(
            list(result.scalars().all()), start, end, previous_start,
            (athlete.metadata_json or {}).get("heart_rate_zones"),
        )

    async def build_coach_context(
        self,
        athlete,
        question: str | None = None,
        *,
        focus_goal_id: int | None = None,
        focus_roadbook_id: int | None = None,
        focus_activity_id: int | None = None,
    ) -> dict:
        """Contexte compact du coach IA (prompts soumis à la limite d'entrée de l'AI Gateway).

        Le contexte part dans un prompt unique : il ne contient que des résumés
        (périodes, tendances, récupération, santé récente, recommandations,
        alertes). Les détails (activités anciennes, analyses complètes, santé
        jour par jour) restent en base et sont récupérés par les outils de
        l'Agent Sport (get_recent_activities, get_training_history,
        list_previous_analyses, get_health_data).
        """
        today = datetime.now(timezone.utc).date()
        scope = self._coach_scope(question, today)
        history_start = scope["start"]
        result = await self.db.execute(
            select(SportActivity).where(
                SportActivity.athlete_id == athlete.id,
                SportActivity.started_at >= datetime.combine(history_start, datetime.min.time()),
                SportActivity.started_at <= datetime.combine(scope["end"], datetime.max.time()),
            ).order_by(SportActivity.started_at.desc())
        )
        activities = list(result.scalars().all())
        if scope["sport"]:
            activities = [item for item in activities if scope["sport"] in (item.sport_type or "").lower()]
        start = max(today - timedelta(days=27), history_start)
        zones = (athlete.metadata_json or {}).get("heart_rate_zones")
        weekly = SportAnalysisEngine.analyze_period(activities, start, today, today - timedelta(days=55), zones)
        monthly = SportAnalysisEngine.analyze_period(activities, today - timedelta(days=89), today, today - timedelta(days=179), zones)
        goals_result = await self.db.execute(select(SportGoal).where(SportGoal.athlete_id == athlete.id))
        goals = [{"name": goal.name, "goal_type": goal.goal_type, "target_value": goal.target_value, "unit": goal.unit, "target_date": goal.target_date} for goal in goals_result.scalars().all()]
        profile = SportAnalysisEngine.athlete_profile(activities, goals)
        profile["goal_analysis"] = SportAnalysisEngine.analyze_goals(goals, activities, today)

        # Analyses récentes (matin, soir, activité) : titres + résumés seuls.
        # Le corps complet (plus de 10 000 tokens pour 15 analyses) reste en
        # base et est relu par l'outil list_previous_analyses.
        analyses_result = await self.db.execute(
            select(SportAnalysis).where(
                SportAnalysis.athlete_id == athlete.id,
                SportAnalysis.generated_at >= datetime.combine(today - timedelta(days=30), datetime.min.time()),
            ).order_by(SportAnalysis.generated_at.desc()).limit(5)
        )
        recent_analyses = [
            {
                "type": a.analysis_type,
                "day": a.analysis_day.isoformat() if a.analysis_day else None,
                "title": a.title,
                "summary": (a.summary or "")[:140],
                "activity_id": a.activity_id,
                "generated_at": a.generated_at.isoformat() if a.generated_at else None,
            }
            for a in analyses_result.scalars().all()
        ]

        context = SportAnalysisEngine.build_context(
            {"display_name": athlete.display_name, "profile": profile, "heart_rate": (athlete.metadata_json or {}).get("heart_rate_zones")},
            activities[:5], weekly, monthly, goals,
            recovery=await self.recovery_context(),
        )
        # Budget du prompt unique (limite d'entrée Groq 7 000 tokens) : on
        # ne garde que l'essentiel ; le détail reste en base et accessible
        # par les outils de l'Agent Sport.
        recent_keys = (
            "activity_count", "distance_m", "duration_seconds", "elevation_gain_m",
            "avg_pace_sec_km", "avg_heart_rate", "sports",
        )
        context["recent_activities"] = [
            {key: item.get(key) for key in recent_keys} for item in context["recent_activities"]
        ]
        for period_key in ("weekly_summary", "monthly_summary"):
            period = context.get(period_key)
            if isinstance(period, dict):
                drop = ("previous", "findings", "observations")
                for key in drop:
                    period.pop(key, None)
        if isinstance(context.get("monthly_summary"), dict):
            context["monthly_summary"].pop("comparison", None)
        for goal in ((profile or {}).get("goal_analysis") or []):
            if isinstance(goal.get("recent_28_days"), dict):
                goal["recent_28_days"] = {key: goal["recent_28_days"].get(key) for key in recent_keys}
        context["recent_analyses"] = recent_analyses
        # Tendances 7 et 30 jours : synthèse + évolution vs période précédente.
        context["period_trends"] = self._period_trends(activities, today)
        # Catalogue compact pour permettre au dialogue libre de répondre aux
        # comparaisons concrètes sans transmettre les traces GPS complètes.
        context["activity_catalog"] = [self._coach_activity_brief(item) for item in self._coach_activity_selection(activities, question, scope)]
        context["weekly_history"] = self._coach_weekly_history(activities, today, scope["start"])
        context["history_scope"] = {
            "start": scope["start"].isoformat(),
            "end": scope["end"].isoformat(),
            "sport": scope["sport"],
            "activity_count": len(activities),
            "question_driven": bool(question),
        }
        context["recommendations"] = await self._coach_recommendations(athlete)
        health = await self.health_context(90)
        rows = health.get("rows") or []
        if len(rows) > 7:
            health["rows"] = rows[-7:]
            health["rows_note"] = "7 derniers jours détaillés ; historique complet via l'outil get_health_data"
        context["health"] = health
        garmin = (await self.db.execute(
            select(SportGarminConnection).where(SportGarminConnection.athlete_id == athlete.id)
        )).scalars().first()
        context["alerts"] = self._coach_alerts(context["recovery"], goals, garmin, today)
        context["garmin_sync"] = {
            "connected": bool(garmin and garmin.status == "connected"),
            "status": garmin.status if garmin else "not_configured",
            "last_sync_at": garmin.last_sync_at.isoformat() if garmin and garmin.last_sync_at else None,
            "last_sync_status": garmin.last_sync_status if garmin else None,
            "last_error": garmin.last_error if garmin else None,
            "history_window_days": (scope["end"] - scope["start"]).days + 1,
            "note": "Les activités détaillées et l'historique complet restent consultables en base.",
        }
        if focus_goal_id or focus_roadbook_id or focus_activity_id:
            race_focus = await self._build_race_focus_context(
                athlete,
                goal_id=focus_goal_id,
                roadbook_id=focus_roadbook_id,
                activity_id=focus_activity_id,
            )
            if race_focus:
                context["race_focus"] = race_focus
        return context

    async def _build_race_focus_context(self, athlete, *, goal_id: int | None = None, roadbook_id: int | None = None, activity_id: int | None = None) -> dict | None:
        """Contexte compact focalise sur une course/strategie/analyse (pour chat coach)."""
        try:
            from app.models.sport import RaceStrategy, Roadbook, RoadbookCheckpoint, SportGoal
            from app.services.strategy_service import StrategyService

            goal = None
            roadbook = None
            if roadbook_id:
                roadbook = (await self.db.execute(select(Roadbook).where(Roadbook.id == roadbook_id, Roadbook.athlete_id == athlete.id))).scalar_one_or_none()
                if roadbook and not goal_id:
                    goal_id = roadbook.sport_goal_id
            if goal_id:
                goal = (await self.db.execute(select(SportGoal).where(SportGoal.id == goal_id, SportGoal.athlete_id == athlete.id))).scalar_one_or_none()
            if not roadbook and goal:
                roadbook = (await self.db.execute(
                    select(Roadbook).where(Roadbook.athlete_id == athlete.id, Roadbook.sport_goal_id == goal.id).order_by(Roadbook.updated_at.desc(), Roadbook.id.desc())
                )).scalars().first()
            if not goal and not roadbook:
                return None

            focus: dict[str, Any] = {}
            if goal:
                focus["goal"] = {
                    "id": goal.id,
                    "name": goal.name,
                    "goal_type": goal.goal_type,
                    "target_value": goal.target_value,
                    "unit": goal.unit,
                    "target_date": goal.target_date.isoformat() if goal.target_date else None,
                    "status": getattr(goal, "status", None),
                    "priority": getattr(goal, "priority", None),
                }
            if roadbook:
                focus["roadbook"] = {
                    "id": roadbook.id,
                    "name": roadbook.name,
                    "distance_km": roadbook.distance_km,
                    "dplus_m": roadbook.dplus_m,
                    "dminus_m": roadbook.dminus_m,
                    "date_heure_depart": roadbook.date_heure_depart.isoformat() if roadbook.date_heure_depart else None,
                    "route_type": roadbook.route_type,
                }
                strat = (await self.db.execute(
                    select(RaceStrategy).where(RaceStrategy.roadbook_id == roadbook.id, RaceStrategy.is_selected == True).order_by(RaceStrategy.id.desc())  # noqa: E712
                )).scalars().first()
                if not strat:
                    strat = (await self.db.execute(
                        select(RaceStrategy).where(RaceStrategy.roadbook_id == roadbook.id).order_by(RaceStrategy.id.desc())
                    )).scalars().first()
                if strat:
                    p = strat.parameters_json if isinstance(strat.parameters_json, dict) else {}
                    focus["selected_strategy"] = {
                        "scenario_type": strat.scenario_type,
                        "allure_base_min_per_km": strat.allure_base_min_per_km,
                        "total_time_min_estimated": strat.total_time_min_estimated,
                        "distance_km": strat.distance_km,
                        "dplus_m": strat.dplus_m,
                        "dminus_m": strat.dminus_m,
                        "coeffs_up": p.get("coeffs_min_per_km"),
                        "coeffs_down": p.get("coeffs_desc_min_per_km"),
                        "night_window": p.get("night_window"),
                        "nutrition_targets": {
                            "water_ml_per_h": p.get("target_water_ml_per_h"),
                            "carbs_g_per_h": p.get("target_carbs_g_per_h"),
                            "sodium_mg_per_h": p.get("target_sodium_mg_per_h"),
                        },
                    }
                cps = (await self.db.execute(
                    select(RoadbookCheckpoint).where(RoadbookCheckpoint.roadbook_id == roadbook.id).order_by(RoadbookCheckpoint.ordre.asc(), RoadbookCheckpoint.km_cumule.asc())
                )).scalars().all()
                focus["checkpoints_count"] = len(cps)
                focus["ravitos"] = [
                    {"name": c.nom, "km": c.km_cumule, "planned_stop_min": c.temps_arret_prevu_min}
                    for c in cps if c.has_ravitaillement
                ][:12]

            if roadbook and activity_id:
                try:
                    svc = StrategyService(self.db, athlete)
                    analysis = await svc.build_post_race_analysis(roadbook.id, activity_id)
                    comp = analysis.get("comparison") or {}
                    real = analysis.get("real_activity") or {}
                    plan = analysis.get("planned_strategy") or {}
                    seg_rows = analysis.get("segment_rows") or []
                    gaps = []
                    for r in seg_rows:
                        real_pace = r.get("real_moving_pace_min_per_km") if r.get("real_moving_pace_min_per_km") is not None else r.get("real_pace_min_per_km")
                        planned_pace = r.get("planned_pace_min_per_km")
                        if real_pace is None or planned_pace is None:
                            continue
                        pace_delta = real_pace - planned_pace
                        time_delta = (r.get("real_segment_time_min") - r.get("planned_segment_time_min")) if (r.get("real_segment_time_min") is not None and r.get("planned_segment_time_min") is not None) else None
                        gaps.append({
                            "name": r.get("checkpoint_name"),
                            "km": r.get("km_cumule"),
                            "distance_km": r.get("distance_km"),
                            "grade_up_pct": r.get("grade_up_pct"),
                            "planned_pace": planned_pace,
                            "real_pace_moving": real_pace,
                            "pace_delta_min_per_km": pace_delta,
                            "time_delta_min": time_delta,
                            "planned_stop_min": r.get("planned_stop_min"),
                            "real_stop_est_min": r.get("real_stop_min"),
                        })
                    gaps = sorted(gaps, key=lambda x: abs(x.get("pace_delta_min_per_km") or 0), reverse=True)[:8]
                    slope_gaps = []
                    for bucket, label in [("lt3", "<3%"), ("b3_6", "3-6%"), ("b6_10", "6-10%"), ("b10_15", "10-15%"), ("b15_plus", ">15%")]:
                        b = (analysis.get("by_slope") or {}).get(bucket) or {}
                        for side, side_label in [("up", "montee"), ("desc", "descente")]:
                            s = b.get(side) or {}
                            pp = s.get("planned_pace_min_per_km"); rp = s.get("real_pace_min_per_km")
                            if pp is None or rp is None:
                                continue
                            slope_gaps.append({"slope": label, "side": side_label, "planned_pace": pp, "real_pace": rp, "delta": rp - pp, "distance_km": s.get("distance_km")})
                    focus["analysis"] = {
                        "activity_id": activity_id,
                        "official_time_min": (real.get("duration_seconds") / 60.0) if real.get("duration_seconds") else None,
                        "official_distance_km": (real.get("distance_m") / 1000.0) if real.get("distance_m") else None,
                        "official_dplus_m": real.get("elevation_gain_m"),
                        "planned_total_min": plan.get("total_time_min_estimated"),
                        "delta_total_min": ((real.get("duration_seconds") / 60.0) - plan.get("total_time_min_estimated")) if (real.get("duration_seconds") and plan.get("total_time_min_estimated")) else None,
                        "planned_avg_pace_min_per_km": (plan.get("total_time_min_estimated") / (plan.get("distance_km") or 1)) if plan.get("total_time_min_estimated") and plan.get("distance_km") else None,
                        "real_avg_pace_min_per_km": ((real.get("duration_seconds") / 60.0) / (real.get("distance_m") / 1000.0)) if real.get("duration_seconds") and real.get("distance_m") else None,
                        "real_moving_pace_min_per_km": (((real.get("duration_seconds") / 60.0) - (comp.get("total_real_stop_min") or 0)) / (real.get("distance_m") / 1000.0)) if real.get("duration_seconds") and real.get("distance_m") else None,
                        "planned_stop_min": comp.get("total_planned_stop_min"),
                        "real_stop_est_min": comp.get("total_real_stop_min"),
                        "stops_note": comp.get("stops_note"),
                        "top_segment_gaps": gaps,
                        "slope_gaps": slope_gaps,
                    }
                except Exception:
                    logger.warning("[COACH] race_focus analysis indisponible", exc_info=True)
            return focus
        except Exception:
            logger.warning("[COACH] race_focus indisponible", exc_info=True)
            return None

    @staticmethod
    def _coach_scope(question: str | None, today: date) -> dict[str, Any]:
        text = (question or "").lower()
        start = today - timedelta(days=120)
        if any(token in text for token in ("historique", "depuis toujours", "toutes mes", "toute ma")):
            start = today - timedelta(days=3650)
        month_match = re.search(r"(\d+)\s*mois", text)
        if month_match:
            start = today - timedelta(days=int(month_match.group(1)) * 31)
        date_values = [date.fromisoformat(value) for value in re.findall(r"\b(20\d{2}-\d{2}-\d{2})\b", text)]
        if len(date_values) >= 2:
            start, end = min(date_values), max(date_values)
        else:
            end = today
        sport = None
        for token in ("trail", "running", "course", "vélo", "velo", "cycling", "natation", "swimming"):
            if token in text:
                sport = {"course": "running", "vélo": "cycling", "velo": "cycling", "swimming": "swim"}.get(token, token)
                break
        return {"start": start, "end": end, "sport": sport}

    @staticmethod
    def _coach_activity_selection(activities: list[SportActivity], question: str | None, scope: dict[str, Any]) -> list[SportActivity]:
        if not activities:
            return []
        text = (question or "").lower()
        selected: dict[int, SportActivity] = {}
        # Les demandes datées reçoivent toutes les activités du jour ciblé.
        for item in activities:
            if any(value in text for value in (item.started_at.date().isoformat(), str(item.id))):
                selected[item.id] = item
        for item in activities[:12]:
            selected[item.id] = item
        for item in sorted(activities, key=lambda row: row.distance_m or 0, reverse=True)[:3]:
            selected[item.id] = item
        for item in sorted(activities, key=lambda row: row.elevation_gain_m or 0, reverse=True)[:3]:
            selected[item.id] = item
        return sorted(selected.values(), key=lambda row: row.started_at, reverse=True)[:18]

    @staticmethod
    def _coach_activity_brief(activity: SportActivity) -> dict[str, Any]:
        """Format stable et borné utilisé par les questions de comparaison."""
        return {
            "id": activity.id,
            "date": activity.started_at.date().isoformat(),
            "sport": activity.sport_type,
            "name": activity.activity_name,
            "duration_seconds": activity.duration_seconds,
            "distance_m": activity.distance_m,
            "elevation_gain_m": activity.elevation_gain_m,
            "avg_speed_m_s": activity.avg_speed_m_s,
            "avg_pace_sec_km": activity.avg_pace_sec_km,
            "avg_heart_rate": activity.avg_heart_rate,
            "max_heart_rate": activity.max_heart_rate,
            "avg_power_w": activity.avg_power_w,
        }

    @classmethod
    def _coach_weekly_history(cls, activities: list[SportActivity], today: date, history_start: date | None = None) -> list[dict[str, Any]]:
        """Résumés hebdomadaires compacts, avec comparaison exploitable par l'IA."""
        history: list[dict[str, Any]] = []
        weeks = min(8, max(6, ((today - (history_start or today - timedelta(days=120))).days // 7) + 1))
        week_keys = (
            "activity_count", "distance_m", "duration_seconds", "elevation_gain_m",
            "avg_pace_sec_km", "avg_heart_rate", "days_trained", "sports",
        )
        for offset in range(0, weeks):
            end = today - timedelta(days=offset * 7)
            start = end - timedelta(days=6)
            items = [item for item in activities if start <= item.started_at.date() <= end]
            summary = SportAnalysisEngine.summarize(items)
            history.append({"start": start.isoformat(), "end": end.isoformat(), "summary": {key: summary.get(key) for key in week_keys}})
        return history

    @staticmethod
    def _period_trends(activities: list[SportActivity], today: date) -> dict[str, Any]:
        """Synthèse + évolution (%) pour les fenêtres glissantes de 7 et 30 jours."""
        trends: dict[str, Any] = {}
        trend_keys = (
            "activity_count", "distance_m", "duration_seconds", "elevation_gain_m",
            "avg_pace_sec_km", "avg_heart_rate", "sports",
        )
        for days in (7, 30):
            current_start = today - timedelta(days=days - 1)
            previous_start = today - timedelta(days=days * 2 - 1)
            current = SportAnalysisEngine.summarize(
                item for item in activities if current_start <= item.started_at.date() <= today
            )
            previous = SportAnalysisEngine.summarize(
                item for item in activities if previous_start <= item.started_at.date() < current_start
            )
            trends[f"d{days}"] = {
                "summary": {key: current.get(key) for key in trend_keys},
                "change_percent_vs_previous": {
                    key: SportAnalysisEngine.percent_change(current.get(key), previous.get(key))
                    for key in ("distance_m", "duration_seconds", "elevation_gain_m", "activity_count", "avg_pace_sec_km", "avg_heart_rate")
                },
            }
        return trends

    async def _coach_recommendations(self, athlete) -> dict:
        """Recommandations encore actives + les plus récentes (texte tronqué)."""
        active = (await self.db.execute(
            select(SportRecommendation).where(
                SportRecommendation.athlete_id == athlete.id,
                SportRecommendation.status.in_(("pending", "accepted")),
            ).order_by(SportRecommendation.created_at.desc()).limit(6)
        )).scalars().all()
        recent = (await self.db.execute(
            select(SportRecommendation).where(SportRecommendation.athlete_id == athlete.id)
            .order_by(SportRecommendation.created_at.desc()).limit(5)
        )).scalars().all()

        def brief(row: SportRecommendation) -> dict[str, Any]:
            return {
                "id": row.id,
                "status": row.status,
                "category": row.category,
                "recommendation": (row.recommendation or "")[:140],
                "valid_until": row.valid_until.date().isoformat() if row.valid_until else None,
                "objective_id": row.objective_id,
            }

        return {"active": [brief(row) for row in active], "recent": [brief(row) for row in recent]}

    @staticmethod
    def _coach_alerts(recovery: dict, goals: list[dict], garmin, today: date) -> list[dict[str, Any]]:
        """Alertes importantes dérivées des données existantes (mêmes seuils que les événements d'anomalie)."""
        alerts: list[dict[str, Any]] = []
        latest = (recovery or {}).get("latest") or {}
        readiness = latest.get("readiness_score")
        if isinstance(readiness, (int, float)) and readiness < 20:
            alerts.append({
                "type": "readiness_critique",
                "severity": "critical",
                "message": f"Readiness à {readiness:.0f} : récupération très basse.",
            })
        if latest.get("sleep_total_minutes") == 0:
            alerts.append({
                "type": "sommeil_nul",
                "severity": "critical",
                "message": "Aucun sommeil enregistré la nuit dernière.",
            })
        for goal in goals:
            target_date = goal.get("target_date")
            if isinstance(target_date, date) and target_date < today:
                alerts.append({
                    "type": "objectif_echu",
                    "severity": "warning",
                    "message": f"Objectif « {goal.get('name')} » échu le {target_date.isoformat()}.",
                })
        if garmin is not None:
            last_sync = garmin.last_sync_at
            if last_sync is not None and last_sync.tzinfo is None:
                last_sync = last_sync.replace(tzinfo=timezone.utc)
            if garmin.status != "connected":
                alerts.append({
                    "type": "garmin_deconnecte",
                    "severity": "critical",
                    "message": "Connexion Garmin non connectée : données potentiellement obsolètes.",
                })
            elif last_sync is None or (datetime.now(timezone.utc) - last_sync) > timedelta(days=2):
                alerts.append({
                    "type": "garmin_non_synchronise",
                    "severity": "warning",
                    "message": "Aucune synchronisation Garmin depuis plus de 48 h.",
                })
        return alerts[:5]

    async def create_observation(self, data: SportObservationCreate) -> SportAthleteObservation:
        athlete = await self.get_or_create_athlete()
        if data.activity_id:
            activity = await self.db.scalar(select(SportActivity).where(
                SportActivity.id == data.activity_id, SportActivity.athlete_id == athlete.id,
            ))
            if activity is None:
                raise ValueError("Activité Sport introuvable")
        observation = SportAthleteObservation(
            athlete_id=athlete.id, activity_id=data.activity_id, kind=data.kind,
            content=data.content, status="confirmed", sources_json={"source": "user"},
            confirmed_at=datetime.now(timezone.utc),
        )
        self.db.add(observation)
        await self.db.commit()
        await self.db.refresh(observation)
        return observation

    async def list_observations(self) -> list[SportAthleteObservation]:
        athlete = await self.get_or_create_athlete()
        result = await self.db.execute(select(SportAthleteObservation).where(
            SportAthleteObservation.athlete_id == athlete.id,
        ).order_by(SportAthleteObservation.created_at.desc()).limit(100))
        return list(result.scalars().all())

    @staticmethod
    def _summary(activities: list[SportActivity]) -> dict:
        def average(field: str) -> float | None:
            values = [getattr(item, field) for item in activities if getattr(item, field) is not None]
            return sum(values) / len(values) if values else None

        distance = [item.distance_m for item in activities if item.distance_m is not None]
        elevation = [item.elevation_gain_m for item in activities if item.elevation_gain_m is not None]
        return {
            "activity_count": len(activities),
            "distance_m": sum(distance) if distance else None,
            "duration_seconds": sum(item.duration_seconds or 0 for item in activities) if activities else None,
            "elevation_gain_m": sum(elevation) if elevation else None,
            "avg_speed_m_s": average("avg_speed_m_s"),
            "avg_pace_sec_km": average("avg_pace_sec_km"),
            "avg_heart_rate": average("avg_heart_rate"),
        }

    @staticmethod
    def _change(current: float | None, previous: float | None) -> float | None:
        if current is None or previous in (None, 0):
            return None
        return round((current - previous) / previous * 100, 1)

    def _trends(self, current: dict, previous: dict) -> list[dict]:
        values = (
            ("distance_m", "Distance", "m"),
            ("elevation_gain_m", "Dénivelé positif", "m"),
            ("duration_seconds", "Temps d’entraînement", "s"),
            ("activity_count", "Activités", "count"),
            ("avg_pace_sec_km", "Allure moyenne", "pace"),
            ("avg_heart_rate", "FC moyenne", "bpm"),
        )
        return [
            {"key": key, "label": label, "value": current.get(key), "unit": unit,
             "change_percent": self._change(current.get(key), previous.get(key))}
            for key, label, unit in values if current.get(key) is not None
        ]

    @staticmethod
    def _daily(activities: list[SportActivity], start: date, end: date) -> list[dict]:
        grouped = defaultdict(list)
        for item in activities:
            grouped[item.started_at.date()].append(item)
        return [
            {"date": day, **SportService._summary(grouped[day])}
            for offset in range((end - start).days + 1)
            for day in [start + timedelta(days=offset)]
        ]

    @staticmethod
    def _weekly(activities: list[SportActivity], end: date) -> list[dict]:
        start = end - timedelta(days=41)
        grouped = defaultdict(list)
        for item in activities:
            day = item.started_at.date()
            if start <= day <= end:
                week_start = day - timedelta(days=day.weekday())
                grouped[week_start].append(item)
        first_week = start - timedelta(days=start.weekday())
        last_week = end - timedelta(days=end.weekday())
        result = []
        cursor = first_week
        while cursor <= last_week:
            result.append({"start": cursor, "end": cursor + timedelta(days=6), **SportService._summary(grouped[cursor])})
            cursor += timedelta(days=7)
        return result

    @staticmethod
    def _sports(activities: list[SportActivity]) -> list[dict]:
        grouped = defaultdict(list)
        for item in activities:
            grouped[item.sport_type or "other"].append(item)
        result = []
        for sport_type, items in grouped.items():
            summary = SportService._summary(items)
            result.append({"sport_type": sport_type, **summary})
        return sorted(result, key=lambda item: item["activity_count"], reverse=True)

    @staticmethod
    def _calendar(activities: list[SportActivity], start: date, end: date) -> list[dict]:
        grouped = defaultdict(list)
        for item in activities:
            grouped[item.started_at.date()].append(item)
        return [
            {"date": day, "activity_count": len(grouped[day]),
             "duration_seconds": sum(item.duration_seconds or 0 for item in grouped[day]),
             "distance_m": sum(item.distance_m or 0 for item in grouped[day]) or None}
            for offset in range((end - start).days + 1)
            for day in [start + timedelta(days=offset)]
        ]

    @staticmethod
    def _heart_rate(activities: list[SportActivity]) -> dict | None:
        with_hr = [item for item in activities if item.avg_heart_rate is not None]
        if not with_hr:
            return None
        weekly = defaultdict(list)
        for item in with_hr:
            week_start = item.started_at.date() - timedelta(days=item.started_at.date().weekday())
            weekly[week_start].append(item.avg_heart_rate)
        return {
            "avg_bpm": sum(item.avg_heart_rate for item in with_hr) / len(with_hr),
            "max_bpm": max((item.max_heart_rate for item in with_hr if item.max_heart_rate is not None), default=None),
            "weekly": [{"start": start, "avg_bpm": sum(values) / len(values)} for start, values in sorted(weekly.items())],
            "zones": [],
        }

    @staticmethod
    def _elevation(activities: list[SportActivity], end: date) -> dict:
        recent = [item for item in activities if item.started_at.date() >= end - timedelta(days=27)]
        month = sum(item.elevation_gain_m or 0 for item in recent) if any(item.elevation_gain_m is not None for item in recent) else None
        weeks = SportService._weekly(activities, end)
        values = [item["elevation_gain_m"] for item in weeks if item["elevation_gain_m"] is not None]
        return {"month_m": month, "weekly_average_m": sum(values) / len(values) if values else None,
                "weekly": [{"start": item["start"], "elevation_gain_m": item["elevation_gain_m"]} for item in weeks]}

    async def list_goals(self) -> list[SportGoal]:
        athlete = await self.get_or_create_athlete()
        result = await self.db.execute(
            select(SportGoal)
            .where(SportGoal.athlete_id == athlete.id)
            .options(selectinload(SportGoal.roadbooks).selectinload(Roadbook.strategies))
            .order_by(SportGoal.target_date.asc(), SportGoal.id.asc())
        )
        goals = list(result.scalars().all())
        for goal in goals:
            for rb in (goal.roadbooks or []):
                strategies = list(rb.strategies or [])
                selected = next((s for s in strategies if s.is_selected), None)
                # Enrich ORM object for Pydantic from_attributes (do not replace relationship collection).
                setattr(rb, "selected_strategy_name", (selected.nom if selected else None))
                setattr(rb, "strategies_count", len(strategies))
        return goals

    async def _apply_goal_elevation_and_sync_roadbook(self, goal: SportGoal) -> list[Roadbook]:
        # Compute start/end elevation from lat/lon and sync coords/elevation to linked roadbook.
        points: list[tuple[float, float]] = []
        idx_start = idx_end = None
        if goal.start_lat is not None and goal.start_lon is not None:
            idx_start = len(points); points.append((float(goal.start_lat), float(goal.start_lon)))
        if goal.end_lat is not None and goal.end_lon is not None:
            idx_end = len(points); points.append((float(goal.end_lat), float(goal.end_lon)))
        elif goal.start_lat is not None and goal.start_lon is not None:
            # arrival same as start unless different arrival coords are provided
            goal.end_lat = None
            goal.end_lon = None
            goal.end_elevation_m = None

        if points:
            elevs = await fetch_elevations(points)
            if idx_start is not None and elevs[idx_start] is not None:
                goal.start_elevation_m = elevs[idx_start]
            if idx_end is not None and elevs[idx_end] is not None:
                goal.end_elevation_m = elevs[idx_end]
        # Loop / same arrival as start: mirror start elevation when no distinct arrival coords
        if goal.end_lat is None and goal.end_lon is None and goal.start_elevation_m is not None:
            goal.end_elevation_m = goal.start_elevation_m

        # Sync to linked roadbooks (usually one main roadbook)
        res = await self.db.execute(select(Roadbook).where(Roadbook.goal_id == goal.id).order_by(Roadbook.id.asc()))
        roadbooks = list(res.scalars().all())
        for rb in roadbooks:
            rb.start_lat = goal.start_lat
            rb.start_lon = goal.start_lon
            rb.end_lat = goal.end_lat
            rb.end_lon = goal.end_lon
            rb.start_elevation_m = goal.start_elevation_m
            rb.end_elevation_m = goal.end_elevation_m
            # propagate to first/last segment altitudes when available
            seg_res = await self.db.execute(select(Segment).where(Segment.roadbook_id == rb.id).order_by(Segment.ord_idx.asc(), Segment.id.asc()))
            segs = list(seg_res.scalars().all())
            if segs:
                if goal.start_elevation_m is not None:
                    segs[0].altitude_start_m = goal.start_elevation_m
                if goal.end_elevation_m is not None:
                    segs[-1].altitude_end_m = goal.end_elevation_m
                elif goal.start_elevation_m is not None and goal.end_lat is None and goal.end_lon is None:
                    # loop/course ends at start
                    segs[-1].altitude_end_m = goal.start_elevation_m
        return roadbooks

    async def create_goal(self, data: SportGoalCreate) -> SportGoal:
        athlete = await self.get_or_create_athlete()
        goal = SportGoal(athlete_id=athlete.id, **data.model_dump())
        self.db.add(goal)
        await self.db.flush()
        roadbooks = await self._apply_goal_elevation_and_sync_roadbook(goal)
        await self.db.commit()
        await self.db.refresh(goal)
        set_committed_value(goal, 'roadbooks', roadbooks)
        return goal

    async def update_goal(self, goal_id: int, data: SportGoalUpdate) -> SportGoal | None:
        athlete = await self.get_or_create_athlete()
        goal = await self.db.get(SportGoal, goal_id)
        if not goal or goal.athlete_id != athlete.id:
            return None
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(goal, key, value)
        await self.db.flush()
        roadbooks = await self._apply_goal_elevation_and_sync_roadbook(goal)
        await self.db.commit()
        await self.db.refresh(goal)
        set_committed_value(goal, 'roadbooks', roadbooks)
        return goal

    async def list_nutrition_products(self) -> list[NutritionProduct]:
        athlete = await self.get_or_create_athlete()
        res = await self.db.execute(
            select(NutritionProduct).where(NutritionProduct.athlete_id == athlete.id).order_by(NutritionProduct.type_produit.asc(), NutritionProduct.nom.asc())
        )
        return list(res.scalars().all())

    async def create_nutrition_product(self, data) -> NutritionProduct:
        athlete = await self.get_or_create_athlete()
        obj = NutritionProduct(athlete_id=athlete.id, **data.model_dump())
        self.db.add(obj)
        await self.db.commit()
        await self.db.refresh(obj)
        return obj

    async def update_nutrition_product(self, product_id: int, data) -> NutritionProduct | None:
        athlete = await self.get_or_create_athlete()
        obj = await self.db.get(NutritionProduct, product_id)
        if not obj or obj.athlete_id != athlete.id:
            return None
        for k, v in data.model_dump(exclude_unset=True).items():
            setattr(obj, k, v)
        await self.db.commit()
        await self.db.refresh(obj)
        return obj

    async def delete_nutrition_product(self, product_id: int) -> bool:
        athlete = await self.get_or_create_athlete()
        obj = await self.db.get(NutritionProduct, product_id)
        if not obj or obj.athlete_id != athlete.id:
            return False
        await self.db.delete(obj)
        await self.db.commit()
        return True

    async def delete_goal(self, goal_id: int) -> dict[str, Any] | None:
        """Supprime un objectif appartenant à l'athlète courant.

        Les références enfants (cycles de plan, journal d'agent,
        recommandations) sont mises à NULL explicitement — les clés
        étrangères ondelete=SET NULL ne sont pas actives sur SQLite — et
        goal_ids_json des plans est purgé ; le plan lui-même reste en place.
        """
        athlete = await self.get_or_create_athlete()
        goal = await self.db.get(SportGoal, goal_id)
        if not goal or goal.athlete_id != athlete.id:
            return None
        deleted = {"id": goal.id, "name": goal.name}
        await self.db.delete(goal)
        # Purge explicite des références : les clés étrangères ondelete=SET NULL
        # ne sont pas actives sur SQLite (tests) et il ne faut pas dépendre du
        # moteur. Les cycles basculent en NULL, le journal de l'agent et les
        # recommandations aussi, et goal_ids_json des plans est nettoyé.
        await self.db.execute(
            update(SportTrainingCycle)
            .where(SportTrainingCycle.objective_goal_id == goal_id)
            .values(objective_goal_id=None)
        )
        await self.db.execute(
            update(SportAgentExecution)
            .where(SportAgentExecution.objective_id == goal_id)
            .values(objective_id=None)
        )
        await self.db.execute(
            update(SportRecommendation)
            .where(SportRecommendation.objective_id == goal_id)
            .values(objective_id=None)
        )
        plans_result = await self.db.execute(
            select(SportTrainingPlan).where(SportTrainingPlan.athlete_id == athlete.id)
        )
        for plan in plans_result.scalars().all():
            ids = plan.goal_ids_json or []
            if goal_id in ids:
                plan.goal_ids_json = [i for i in ids if i != goal_id]
        await self.db.commit()
        return deleted

    async def check_and_update_goal_status(self) -> list[SportGoal]:
        """Check all active goals and mark as achieved if target is reached."""
        athlete = await self.get_or_create_athlete()
        goals = await self.list_goals()
        active_goals = [g for g in goals if g.status == "active"]
        if not active_goals:
            return []
        
        # Get all activities for the athlete
        activities_result = await self.db.execute(
            select(SportActivity).where(SportActivity.athlete_id == athlete.id)
        )
        all_activities = list(activities_result.scalars().all())
        
        updated_goals = []
        for goal in active_goals:
            if await self._check_goal_achieved(goal, all_activities):
                goal.status = "achieved"
                updated_goals.append(goal)
        
        if updated_goals:
            await self.db.commit()
            for g in updated_goals:
                await self.db.refresh(g)
        return updated_goals

    async def _check_goal_achieved(self, goal: SportGoal, activities: list[SportActivity]) -> bool:
        """Check if a goal is achieved based on activities."""
        metadata = goal.metadata_json or {}
        target_value = goal.target_value
        unit = goal.unit
        goal_type = goal.goal_type
        metadata_dict = goal.metadata_json or {}
        
        if target_value is None:
            return False
        
        # Filter activities by sport if specified
        sport = metadata.get("sport_type") or metadata.get("sport")
        compatible = [a for a in activities if not sport or a.sport_type == sport]
        
        if not compatible:
            return False
        
        # Calculate total progress based on goal type and unit
        if unit in {"km", "kilometre", "kilometers"} and goal_type in {"distance", "distance_total"}:
            # Sum distance in km
            total_m = sum(a.distance_m or 0 for a in compatible)
            total_km = total_m / 1000
            return total_km >= (goal.target_value or 0)
        elif unit in {"m", "meters", "metres"} and goal_type in {"distance", "distance_total"}:
            total_m = sum(a.distance_m or 0 for a in compatible)
            return total_m >= (goal.target_value or 0)
        elif unit in {"m", "meters", "metres"} and goal_type == "elevation":
            total_elev = sum(a.elevation_gain_m or 0 for a in compatible)
            return total_elev >= (goal.target_value or 0)
        elif unit in {"h", "hours", "hours_total"} or unit in {"min", "minutes"}:
            total_sec = sum(a.duration_seconds or 0 for a in compatible)
            if unit in {"min", "minutes"}:
                total = total_sec / 60
            else:
                total = total_sec / 3600
            return total >= (goal.target_value or 0)
        elif goal_type == "activity_count":
            return len(compatible) >= (goal.target_value or 0)
        
        # Default: check if target_date has passed and goal is still active
        if goal.target_date and goal.target_date < date.today():
            return True
        
        return False
