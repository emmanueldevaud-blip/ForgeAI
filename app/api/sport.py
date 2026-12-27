import asyncio
import logging
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from xml.etree.ElementTree import ParseError

from app.api.deps import get_db, require_module_enabled, require_permission
from app.db.session import get_db_context
from app.models.sport import SportAthlete
from app.models.user import User
from app.schemas.sport import (
    SportActivityCreate,
    SportActivityListResponse,
    SportActivityResponse,
    SportDashboardResponse,
    SportNotificationConfigResponse,
    SportNotificationConfigUpdate,
    SportGoalCreate,
    SportGoalResponse,
    SportGoalUpdate,
    SportHealthResponse,
    GarminConnectRequest,
    GarminConnectionResponse,
    GarminSyncResponse,
    SportObservationCreate,
    SportObservationResponse,
    SportAthleteProfileResponse,
    SportHeartRateConfig,
    SportPlanGenerateRequest,
    SportPlanAdaptRequest,
    SportSessionLockRequest,
    SportWeekLockRequest,
)
from app.services.garmin import GarminServiceError, SportGarminConnectService
from app.services.notifications.config_store import generate_and_save, save_vapid, vapid_status
from app.services.sport import SportService
from app.services.sport_planning import SportPlanningService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/sport",
    tags=["sport"],
    dependencies=[Depends(require_module_enabled("sport"))],
)


async def get_sport_service(
    current_user: User = Depends(require_permission("sport.access")),
    db: AsyncSession = Depends(get_db),
) -> SportService:
    return SportService(db, current_user)


async def get_sport_activity_read_service(
    current_user: User = Depends(require_permission("sport.activities.read")),
    db: AsyncSession = Depends(get_db),
) -> SportService:
    return SportService(db, current_user)


async def get_sport_activity_write_service(
    current_user: User = Depends(require_permission("sport.activities.write")),
    db: AsyncSession = Depends(get_db),
) -> SportService:
    return SportService(db, current_user)


async def get_sport_goal_read_service(
    current_user: User = Depends(require_permission("sport.goals.read")),
    db: AsyncSession = Depends(get_db),
) -> SportService:
    return SportService(db, current_user)


async def get_sport_goal_write_service(
    current_user: User = Depends(require_permission("sport.goals.write")),
    db: AsyncSession = Depends(get_db),
) -> SportService:
    return SportService(db, current_user)

async def get_sport_planning_service(
    current_user: User = Depends(require_permission("sport.access")),
    db: AsyncSession = Depends(get_db),
) -> SportPlanningService:
    return SportPlanningService(db, current_user)

async def get_sport_planning_write_service(
    current_user: User = Depends(require_permission("sport.activities.write")),
    db: AsyncSession = Depends(get_db),
) -> SportPlanningService:
    return SportPlanningService(db, current_user)



async def get_sport_athlete(service: SportService = Depends(get_sport_service)):
    return await service.get_or_create_athlete()


# Une seule generation IA a la fois par activite: evite les rafales de
# relances quand l'utilisateur (ou le polling) reclique pendant la generation.
_AI_ANALYSIS_RUNNING: set[int] = set()

async def _run_plan_adaptation_after_sync(user_id: int, imported_count: int) -> None:
    try:
        async with get_db_context() as db:
            user = await db.get(User, user_id)
            if not user:
                return
            planning = SportPlanningService(db, user)
            await planning.adapt_after_garmin_sync(imported_count)
    except Exception:
        logger.exception("Unable to run Sport plan adaptation after Garmin sync for user %s", user_id)



async def _run_activity_ai_analysis(activity_id: int, user_id: int) -> None:
    if activity_id in _AI_ANALYSIS_RUNNING:
        return
    _AI_ANALYSIS_RUNNING.add(activity_id)
    try:
        for attempt in range(2):
            try:
                async with get_db_context() as db:
                    user = await db.get(User, user_id)
                    if user and await SportService(db, user).generate_activity_ai_analysis(activity_id):
                        return
            except Exception:
                logger.exception("Unable to run background Sport AI analysis for activity %s", activity_id)
            if attempt == 0:
                await asyncio.sleep(0.5)
    finally:
        _AI_ANALYSIS_RUNNING.discard(activity_id)


@router.get("/dashboard", response_model=SportDashboardResponse)
async def sport_dashboard(
    period: int = Query(28, description="Période en jours: 7, 28, 90 ou 365"),
    service: SportService = Depends(get_sport_service),
):
    return await service.dashboard(period)


@router.get("/health", response_model=SportHealthResponse)
async def sport_health(
    period: int = Query(28, description="Période en jours: 7, 14, 28 ou 90"),
    service: SportService = Depends(get_sport_service),
):
    return await service.health(period)


@router.get("/activities", response_model=SportActivityListResponse)
async def list_sport_activities(
    page: int = 1,
    page_size: int = 20,
    service: SportService = Depends(get_sport_activity_read_service),
):
    return await service.list_activities(page, min(page_size, 100))


@router.get("/analysis/period")
async def sport_period_analysis(
    period: int = Query(28),
    service: SportService = Depends(get_sport_service),
):
    return await service.analyze_period(period)


@router.get("/analysis/week")
async def sport_week_analysis(service: SportService = Depends(get_sport_service)):
    return await service.analyze_week()


@router.get("/analysis/day")
async def sport_day_analysis(
    day: date | None = Query(None),
    service: SportService = Depends(get_sport_service),
):
    return await service.analyze_day(day)


@router.get("/analysis/goals")
async def sport_goals_analysis(service: SportService = Depends(get_sport_service)):
    return await service.analyze_goals()


@router.get("/analysis/month")
async def sport_month_analysis(service: SportService = Depends(get_sport_service)):
    return await service.analyze_month()


@router.get("/athlete/profile", response_model=SportAthleteProfileResponse)
async def sport_athlete_profile(service: SportService = Depends(get_sport_service)):
    return await service.athlete_profile()


@router.put("/athlete/heart-rate", response_model=SportAthleteProfileResponse)
async def sport_athlete_heart_rate(
    data: SportHeartRateConfig,
    service: SportService = Depends(get_sport_service),
):
    try:
        return await service.update_heart_rate_config(data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/analysis/activities/{activity_id}")
async def sport_activity_analysis(
    activity_id: int,
    background_tasks: BackgroundTasks,
    service: SportService = Depends(get_sport_service),
):
    analysis = await service.analyze_activity(activity_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Activité non trouvée")
    ai = analysis.get("ai_analysis") or {}
    if ai.get("status") != "available":
        # Le clic sur "Analyser" déclenche réellement la génération IA.
        background_tasks.add_task(_run_activity_ai_analysis, activity_id, service.current_user.id)
    return analysis


@router.get("/observations", response_model=list[SportObservationResponse])
async def list_sport_observations(service: SportService = Depends(get_sport_service)):
    return [{"id": item.id, "activity_id": item.activity_id, "kind": item.kind, "content": item.content,
             "status": item.status, "sources": item.sources_json, "created_at": item.created_at,
             "confirmed_at": item.confirmed_at} for item in await service.list_observations()]


@router.post("/observations", response_model=SportObservationResponse, status_code=201)
async def create_sport_observation(
    data: SportObservationCreate,
    service: SportService = Depends(get_sport_service),
):
    try:
        item = await service.create_observation(data)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": item.id, "activity_id": item.activity_id, "kind": item.kind, "content": item.content,
            "status": item.status, "sources": item.sources_json, "created_at": item.created_at,
            "confirmed_at": item.confirmed_at}


@router.post("/activities", response_model=SportActivityResponse, status_code=201)
async def create_sport_activity(
    data: SportActivityCreate,
    background_tasks: BackgroundTasks,
    service: SportService = Depends(get_sport_activity_write_service),
):
    activity = await service.create_activity(data)
    background_tasks.add_task(_run_activity_ai_analysis, activity.id, service.current_user.id)
    return activity


@router.post("/activities/import", response_model=SportActivityResponse, status_code=201)
async def import_sport_activity(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    service: SportService = Depends(get_sport_activity_write_service),
):
    try:
        activity = await service.import_activity(file)
        background_tasks.add_task(_run_activity_ai_analysis, activity.id, service.current_user.id)
        return activity
    except (ValueError, ParseError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/goals", response_model=list[SportGoalResponse])
async def list_sport_goals(service: SportService = Depends(get_sport_goal_read_service)):
    return await service.list_goals()


@router.post("/goals", response_model=SportGoalResponse, status_code=201)
async def create_sport_goal(
    data: SportGoalCreate,
    background_tasks: BackgroundTasks,
    service: SportService = Depends(get_sport_goal_write_service),
):
    goal = await service.create_goal(data)
    # Événement « objectif créé » : réveille l'Agent Sport (si activé).
    from app.services.sport_agent.events import schedule_agent_event

    background_tasks.add_task(
        schedule_agent_event,
        service.current_user.id,
        goal.athlete_id,
        "objective_created",
        {"goal_id": goal.id, "goal_type": goal.goal_type},
    )
    return goal


@router.patch("/goals/{goal_id}", response_model=SportGoalResponse)
async def update_sport_goal(
    goal_id: int,
    data: SportGoalUpdate,
    background_tasks: BackgroundTasks,
    service: SportService = Depends(get_sport_goal_write_service),
):
    goal = await service.update_goal(goal_id, data)
    if not goal:
        raise HTTPException(status_code=404, detail="Objectif non trouvé")
    # événement "objectif mis à jour" : réveille l'Agent Sport (si actif).
    from app.services.sport_agent.events import schedule_agent_event

    background_tasks.add_task(
        schedule_agent_event,
        service.current_user.id,
        goal.athlete_id,
        "objective_updated",
        {"goal_id": goal.id, "goal_type": goal.goal_type, "status": goal.status},
    )
    # Adaptation plan (si plan actif) - changement objectif/date/priorité
    try:
        planning = SportPlanningService(service.db, service.current_user)
        await planning.adapt_after_goal_change(goal.id, f"{goal.name} ({goal.priority or 'sans priorité'})")
    except Exception:
        logger.exception("Sport plan adaptation after goal update failed for goal %s", goal_id)
    return goal


@router.delete("/goals/{goal_id}")
async def delete_sport_goal(
    goal_id: int,
    service: SportService = Depends(get_sport_goal_write_service),
):
    deleted = await service.delete_goal(goal_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Objectif non trouvé")
    # Les références enfants (cycles, journal d'agent) basculent en NULL via
    # ondelete=SET NULL ; le plan reste en place et sera réévalué à la
    # prochaine génération ou adaptation.
    return {"deleted": True, "goal_id": deleted["id"], "name": deleted["name"]}


@router.get("/goals/season")
async def sport_season_goals(
    year: int = Query(2027, ge=2020, le=2100),
    planning: SportPlanningService = Depends(get_sport_planning_service),
):
    return await planning.season_summary(year)


@router.get("/training-plan")
async def get_training_plan(
    season_year: int = Query(2027, ge=2020, le=2100),
    planning: SportPlanningService = Depends(get_sport_planning_service),
):
    plan = await planning.get_active_plan_detail(season_year)
    return plan or {"plan": None}


@router.post("/training-plan/generate")
async def generate_training_plan(
    data: SportPlanGenerateRequest,
    background_tasks: BackgroundTasks,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    try:
        plan = await planning.generate_plan(data.model_dump())
    except Exception as exc:
        logger.exception("Sport training plan generation failed")
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await planning.serialize_plan(plan)


@router.post("/training-plan/{plan_id}/adapt")
async def adapt_training_plan(
    plan_id: int,
    data: SportPlanAdaptRequest,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    try:
        return await planning.adapt_plan(plan_id, trigger_type=data.trigger_type, trigger_source="user", reason=data.reason, window_days=data.window_days)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/training-plan/sessions/{session_id}/lock")
async def lock_training_session(
    session_id: int,
    data: SportSessionLockRequest,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    try:
        session = await planning.set_session_lock(session_id, data.locked)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": session.id, "locked": session.locked}


@router.patch("/training-plan/weeks/{week_id}/lock")
async def lock_training_week(
    week_id: int,
    data: SportWeekLockRequest,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    try:
        week = await planning.set_week_lock(week_id, data.locked)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"id": week.id, "locked": week.locked}


def _garmin_response(connection) -> GarminConnectionResponse:
    if not connection:
        return GarminConnectionResponse(connected=False)
    return GarminConnectionResponse(
        connected=connection.status == "connected",
        status=connection.status,
        garmin_email=connection.garmin_email,
        last_sync_at=connection.last_sync_at,
        last_sync_status=connection.last_sync_status,
        last_error=connection.last_error,
        initial_sync_days=connection.initial_sync_days,
    )


@router.get("/garmin", response_model=GarminConnectionResponse)
async def get_garmin_connection(
    service: SportService = Depends(get_sport_service),
):
    from app.services.garmin import SportGarminConnectService
    athlete = await service.get_or_create_athlete()
    return _garmin_response(await SportGarminConnectService(service.db).get_connection(athlete))


@router.post("/garmin/connect", response_model=GarminConnectionResponse)
async def connect_garmin(
    data: GarminConnectRequest,
    service: SportService = Depends(get_sport_activity_write_service),
):
    athlete = await service.get_or_create_athlete()
    garmin = SportGarminConnectService(service.db)
    try:
        result = await garmin.connect(athlete, data.email, data.password, data.mfa_code, data.initial_sync_days)
    except GarminServiceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result["status"] == "mfa_required":
        raise HTTPException(status_code=409, detail=result["message"])
    return _garmin_response(await garmin.get_connection(athlete))


@router.post("/garmin/sync", response_model=GarminSyncResponse)
async def sync_garmin(
    background_tasks: BackgroundTasks,
    full_history: bool = Query(False, description="Récupère tout l'historique Garmin disponible"),
    service: SportService = Depends(get_sport_activity_write_service),
):
    athlete = await service.get_or_create_athlete()
    try:
        result = await SportGarminConnectService(service.db).sync_for_athlete(athlete, full_history)
    except GarminServiceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if result.get("status") == "success":
        # Événements post-synchronisation (garmin_sync, récupération, séance) :
        # évalués dans une tâche de fond, avec une session propre.
        from app.services.sport_agent.events import schedule_post_sync_events

        background_tasks.add_task(
            schedule_post_sync_events,
            service.current_user.id,
            athlete.id,
            int(result.get("imported_count") or 0),
        )
        if int(result.get("imported_count") or 0) > 0:
            from app.services.sport_publications import schedule_publication_notifications

            background_tasks.add_task(
                schedule_publication_notifications,
                service.current_user.id,
                athlete.id,
            )
        # Adaptation du plan d'entraînement (séances futures non verrouillées)
        background_tasks.add_task(
            _run_plan_adaptation_after_sync,
            service.current_user.id,
            int(result.get("imported_count") or 0),
        )
    return result


@router.delete("/garmin", response_model=dict)
async def disconnect_garmin(
    service: SportService = Depends(get_sport_activity_write_service),
):
    athlete = await service.get_or_create_athlete()
    deleted = await SportGarminConnectService(service.db).disconnect(athlete)
    return {"message": "Garmin déconnecté" if deleted else "Aucune connexion Garmin"}


# --------------------------------------------------------------------------- #
# Notifications telephone (Web Push / VAPID) — configuration depuis Sport
# --------------------------------------------------------------------------- #


@router.get("/notifications/config", response_model=SportNotificationConfigResponse)
async def get_sport_notification_config(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("sport.activities.write")),
):
    """État des clés VAPID (clé publique + sujet ; jamais la clé privée)."""
    return await vapid_status(db)


@router.post("/notifications/config/generate", response_model=SportNotificationConfigResponse)
async def generate_sport_vapid_keys(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("sport.activities.write")),
):
    """Génère une paire de clés VAPID, la stocke en base et l'applique à chaud.

    Le sujet (contact de l'émetteur) est pré-rempli avec l'email de l'utilisateur
    s'il n'est pas déjà défini.
    """
    return await generate_and_save(db, default_subject=f"mailto:{current_user.email}")


@router.put("/notifications/config", response_model=SportNotificationConfigResponse)
async def update_sport_notification_config(
    data: SportNotificationConfigUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("sport.activities.write")),
):
    """Configure une clé privée existante et/ou le sujet VAPID."""
    try:
        return await save_vapid(db, private_key=data.private_key, subject=data.subject)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
