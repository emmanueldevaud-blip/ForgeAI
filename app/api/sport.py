import asyncio
import logging
import time
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from xml.etree.ElementTree import ParseError

from app.api.deps import get_db, require_module_enabled, require_permission
from app.db.session import get_db_context
from app.models.sport import (
    SportAthlete,
    SportGoal,
    Roadbook,
    Checkpoint,
    Segment,
    NutritionProduct,
    NutritionSegment,
    RaceStrategy,
    ParametresCourse,
)
from app.models.user import User
from app.schemas.sport import (
    RaceStrategyUpdate,
    StrategySelectRequest,
    StrategyRecalculateRequest,
    StrategyCompareResponse,
    CheckpointUpdate,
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
    RoadbookResponse,
    RoadbookCreate,
    RoadbookDetailResponse,
    RoadbookUpdate,
    CheckpointCreate,
    CheckpointResponse,
    SegmentCreate,
    SegmentResponse,
    SegmentUpdate,
    NutritionProductCreate,
    NutritionProductUpdate,
    NutritionProductResponse,
    NutritionSegmentCreate,
    NutritionSegmentResponse,
    NutritionSegmentUpdate,
    RaceStrategyCreate,
    RaceStrategyResponse,
)
from app.services.garmin import GarminServiceError, SportGarminConnectService
from app.services.notifications.config_store import generate_and_save, save_vapid, vapid_status
from app.services.sport import SportService
from app.services.sport_planning import SportPlanningService
from app.services.strategy_service import StrategyService
from app.services.strategy_engine import get_default_scenario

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

async def get_strategy_service(
    current_user: User = Depends(require_permission("sport.access")),
    db: AsyncSession = Depends(get_db),
) -> StrategyService:
    athlete_res = await db.execute(select(SportAthlete).where(SportAthlete.user_id == current_user.id))
    athlete = athlete_res.scalar_one_or_none()
    if athlete is None:
        athlete = SportAthlete(user_id=current_user.id)
        db.add(athlete)
        await db.flush()
    return StrategyService(db, athlete)

async def get_strategy_write_service(
    current_user: User = Depends(require_permission("sport.activities.write")),
    db: AsyncSession = Depends(get_db),
) -> StrategyService:
    athlete_res = await db.execute(select(SportAthlete).where(SportAthlete.user_id == current_user.id))
    athlete = athlete_res.scalar_one_or_none()
    if athlete is None:
        athlete = SportAthlete(user_id=current_user.id)
        db.add(athlete)
        await db.flush()
    return StrategyService(db, athlete)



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


@router.put("/athlete/pace-defaults")
async def update_athlete_pace_defaults(
    payload: dict,
    service: StrategyService = Depends(get_strategy_service),
):
    athlete = service.athlete
    meta = dict(athlete.metadata_json or {})
    allowed = {"lt3", "b3_6", "b6_10", "b10_15", "b15_plus"}
    def _clean(raw):
        if not isinstance(raw, dict):
            return None
        out = {}
        for k, v in raw.items():
            if str(k) in allowed and v is not None:
                try:
                    fv = float(v)
                except Exception:
                    continue
                if fv > 0:
                    out[str(k)] = fv
        return out or None
    up = _clean(payload.get("coeffs_min_per_km"))
    down = _clean(payload.get("coeffs_desc_min_per_km"))
    if up:
        meta["default_slope_coeffs_up"] = up
    if down:
        meta["default_slope_coeffs_desc"] = down
    athlete.metadata_json = meta
    await service.db.flush()
    await service.db.commit()
    return {"ok": True, "default_slope_coeffs_up": meta.get("default_slope_coeffs_up"), "default_slope_coeffs_desc": meta.get("default_slope_coeffs_desc")}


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


@router.get("/nutrition-products", response_model=list[NutritionProductResponse])
async def list_nutrition_products(service: SportService = Depends(get_sport_goal_read_service)):
    return await service.list_nutrition_products()


@router.post("/nutrition-products", response_model=NutritionProductResponse, status_code=201)
async def create_nutrition_product(data: NutritionProductCreate, service: SportService = Depends(get_sport_goal_write_service)):
    return await service.create_nutrition_product(data)


@router.patch("/nutrition-products/{product_id}", response_model=NutritionProductResponse)
async def update_nutrition_product(product_id: int, data: NutritionProductUpdate, service: SportService = Depends(get_sport_goal_write_service)):
    obj = await service.update_nutrition_product(product_id, data)
    if not obj:
        raise HTTPException(status_code=404, detail="Produit nutrition introuvable")
    return obj


@router.delete("/nutrition-products/{product_id}")
async def delete_nutrition_product(product_id: int, service: SportService = Depends(get_sport_goal_write_service)):
    ok = await service.delete_nutrition_product(product_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Produit nutrition introuvable")
    return {"deleted": True}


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


# ---------------------------------------------------------------------------
# --- Roadbook / Race planning endpoints (ForgeAI Sport 2027)
# ---------------------------------------------------------------------------

@router.post("/roadbooks", response_model=RoadbookResponse, status_code=201)
async def create_roadbook(
    data: RoadbookCreate,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    """Créer un dossier de course à partir d'un objectif existant."""
    athlete = await planning.get_or_create_athlete()
    # Vérifier que l'objectif existe et appartient à l'athlète
    goal = await planning.db.get(SportGoal, data.goal_id)
    if not goal or goal.athlete_id != athlete.id:
        raise HTTPException(status_code=404, detail="Objectif non trouvé")
    # Vérifier s'il en existe déjà un
    existing = await planning.db.execute(
        select(Roadbook).where(Roadbook.goal_id == data.goal_id)
    )
    if existing.scalar():
        raise HTTPException(status_code=400, detail="Un roadbook existe déjà pour cet objectif")
    roadbook = Roadbook(
        athlete_id=athlete.id,
        goal_id=goal.id,
        nom_course=getattr(data, "nom_course", None) or getattr(data, "name", None) or goal.name,
        distance_totale_km=data.distance_totale_km if data.distance_totale_km is not None else goal.distance_km,
        dplus_totaux_m=data.dplus_totaux_m if data.dplus_totaux_m is not None else goal.elevation_gain_m,
        dminus_totaux_m=data.dminus_totaux_m if data.dminus_totaux_m is not None else goal.elevation_loss_m,
        date_heure_depart=data.date_heure_depart,
        objectif_chrono=data.objectif_chrono,
        strategie_principale=data.strategie_principale,
        strategie_secondaire=data.strategie_secondaire,
    )
    planning.db.add(roadbook)
    await planning.db.flush()
    # Recalculer segments, nutrition, stratégies si des checkpoints fournis
    if getattr(data, 'checkpoints', None):
        from app.models.sport import Checkpoint, Segment, NutritionProduct, NutritionSegment, RaceStrategy
        # Ordre des checkpoints par km
        checkpoints_sorted = sorted(data.checkpoints, key=lambda c: c.km_cumule or 0)
        for idx, cp_data in enumerate(checkpoints_sorted):
            cp = Checkpoint(
                roadbook_id=roadbook.id,
                nom=cp_data.nom,
                km_cumule=cp_data.km_cumule,
                km_depuis_precedent=cp_data.km_depuis_precedent,
                dplus_depuis_precedent=cp_data.dplus_depuis_precedent,
                dminus_depuis_precedent=cp_data.dminus_depuis_precedent,
                has_ravitaillement=cp_data.has_ravitaillement,
                assistance_personnelle_autorisee=cp_data.assistance_personnelle_autorisee,
                recuperer_sac_possible=cp_data.recuperer_sac_possible,
                temps_arret_prevu_min=cp_data.temps_arret_prevu_min,
                ord_idx=idx,
            )
            planning.db.add(cp)
        # Créer segments entre checkpoints consécutifs
        for i in range(len(checkpoints_sorted) - 1):
            cp_amont = checkpoints_sorted[i]
            cp_aval = checkpoints_sorted[i + 1]
            # Calculer pente moyenne, allure, temps (simplifié pour l'instant)
            segment = Segment(
                roadbook_id=roadbook.id,
                checkpoint_amont_id=cp.id if i == 0 else checkpoints_sorted[i - 1].id,
                checkpoint_aval_id=cp.id,
                pente_moyenne_positive=0.0,  # À calculer plus tard
                pente_moyenne_negative=0.0,
                allure_estimee_min_per_km=0.0,
                duree_cours_min=0.0,
                temps_arret_min=0.0,
                duree_totale_min=0.0,
                km_cumules=cp_aval.km_cumule or 0.0,
                dplus_cumules=cp_aval.dplus_depuis_precedent or 0.0,
                dminus_cumules=cp_aval.dminus_depuis_precedent or 0.0,
            )
            planning.db.add(segment)
        # Stratégies par défaut
    # Strat?gies modernes: ne pas recr?er les anciennes strat?gies legacy ici.
    # Le recalcul (/recalculate) r?g?n?re les 3 sc?narios prudent/?quilibr?/ambitieux.
    await planning.db.commit()
    await planning.db.refresh(roadbook)
    return roadbook


@router.get("/roadbooks", response_model=list[RoadbookResponse])
async def list_roadbooks(
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    """Lister tous les roadbooks de l'athlète."""
    athlete = await planning.get_or_create_athlete()
    result = await planning.db.execute(
        select(Roadbook).where(Roadbook.athlete_id == athlete.id).order_by(Roadbook.created_at.desc())
    )
    return result.scalars().all()


@router.get("/roadbooks/{roadbook_id}", response_model=RoadbookDetailResponse)
async def get_roadbook(
    roadbook_id: int,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    """Obtenir un roadbook complet avec ses segments, nutrition et stratégies."""
    athlete = await planning.get_or_create_athlete()
    roadbook = await planning.db.get(Roadbook, roadbook_id)
    if not roadbook or roadbook.athlete_id != athlete.id:
        raise HTTPException(status_code=404, detail="Roadbook non trouvé")
    # Charger les relations
    await planning.db.refresh(roadbook, ["checkpoints", "segments", "strategies", "goal"])
    # nutrition_segments: no direct relationship on Roadbook (nutrition_segments table has no roadbook_id column)
    from sqlalchemy.orm import selectinload
    nut_res = await planning.db.execute(
        select(NutritionSegment)
        .join(Segment, Segment.id == NutritionSegment.segment_id)
        .where(Segment.roadbook_id == roadbook.id)
        .options(selectinload(NutritionSegment.segment))
        .order_by(NutritionSegment.id)
    )
    roadbook.__dict__["nutrition_segments"] = list(nut_res.scalars().all())
    return roadbook

@router.get("/roadbooks/{roadbook_id}/analysis/activity/{activity_id}")
async def analyze_roadbook_activity(
    roadbook_id: int,
    activity_id: int,
    service: StrategyService = Depends(get_strategy_service),
):
    try:
        return await service.analyze_activity_segments(roadbook_id, activity_id)
    except PermissionError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.patch("/roadbooks/{roadbook_id}")
async def update_roadbook(
    roadbook_id: int,
    data: RoadbookUpdate,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    """Mettre à jour un roadbook."""
    athlete = await planning.get_or_create_athlete()
    roadbook = await planning.db.get(Roadbook, roadbook_id)
    if not roadbook or roadbook.athlete_id != athlete.id:
        raise HTTPException(status_code=404, detail="Roadbook non trouvé")
    if data.nom_course is not None:
        roadbook.nom_course = data.nom_course
    if data.strategie_principale is not None:
        roadbook.strategie_principale = data.strategie_principale
    if data.strategie_secondaire is not None:
        roadbook.strategie_secondaire = data.strategie_secondaire
    if data.objectif_chrono is not None:
        roadbook.objectif_chrono = data.objectif_chrono
    if data.start_location is not None:
        roadbook.start_location = data.start_location
    if data.finish_location is not None:
        roadbook.finish_location = data.finish_location
    if data.start_lat is not None:
        roadbook.start_lat = data.start_lat
    if data.start_lon is not None:
        roadbook.start_lon = data.start_lon
    if 'end_lat' in data.model_fields_set:
        roadbook.end_lat = data.end_lat
    if 'end_lon' in data.model_fields_set:
        roadbook.end_lon = data.end_lon
    if 'start_elevation_m' in data.model_fields_set:
        roadbook.start_elevation_m = data.start_elevation_m
    if 'end_elevation_m' in data.model_fields_set:
        roadbook.end_elevation_m = data.end_elevation_m
    if data.date_heure_depart is not None:
        roadbook.date_heure_depart = data.date_heure_depart
    if data.distance_totale_km is not None:
        roadbook.distance_totale_km = data.distance_totale_km
    if data.dplus_totaux_m is not None:
        roadbook.dplus_totaux_m = data.dplus_totaux_m
    if data.dminus_totaux_m is not None:
        roadbook.dminus_totaux_m = data.dminus_totaux_m
    await planning.db.commit()
    await planning.db.refresh(roadbook)
    return roadbook


@router.delete("/roadbooks/{roadbook_id}", status_code=204)
async def delete_roadbook(
    roadbook_id: int,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    """Supprimer un roadbook."""
    athlete = await planning.get_or_create_athlete()
    roadbook = await planning.db.get(Roadbook, roadbook_id)
    if not roadbook or roadbook.athlete_id != athlete.id:
        raise HTTPException(status_code=404, detail="Roadbook non trouvé")
    await planning.db.delete(roadbook)
    await planning.db.commit()
    return None


# ---------------------------------------------------------------------------
# --- Checkpoints endpoints
# ---------------------------------------------------------------------------

@router.post("/roadbooks/{roadbook_id}/checkpoints", response_model=list[CheckpointResponse], status_code=201)
async def create_checkpoints(
    roadbook_id: int,
    checkpoints: list[CheckpointCreate] | CheckpointCreate,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    """Créer/modifier les points de passage d'un roadbook."""
    athlete = await planning.get_or_create_athlete()
    roadbook = await planning.db.get(Roadbook, roadbook_id)
    if not roadbook or roadbook.athlete_id != athlete.id:
        raise HTTPException(status_code=404, detail="Roadbook non trouvé")
    if isinstance(checkpoints, CheckpointCreate):
        checkpoints = [checkpoints]
        existing = (await planning.db.execute(
            select(Checkpoint).where(Checkpoint.roadbook_id == roadbook_id)
        )).scalars().all()
        next_ord = max([c.ord_idx or 0 for c in existing], default=-1) + 1
        for i, cp_data in enumerate(checkpoints):
            cp = Checkpoint(
                roadbook_id=roadbook.id,
                nom=cp_data.nom,
                km_cumule=cp_data.km_cumule,
                km_depuis_precedent=cp_data.km_depuis_precedent,
                dplus_depuis_precedent=cp_data.dplus_depuis_precedent,
                dminus_depuis_precedent=cp_data.dminus_depuis_precedent,
                has_ravitaillement=cp_data.has_ravitaillement,
                assistance_personnelle_autorisee=cp_data.assistance_personnelle_autorisee,
                recuperer_sac_possible=cp_data.recuperer_sac_possible,
                temps_arret_prevu_min=cp_data.temps_arret_prevu_min,
                stop_duration_min=cp_data.stop_duration_min,
                barrier_time_min_from_start=cp_data.barrier_time_min_from_start,
                notes=cp_data.notes,
                ord_idx=cp_data.ord_idx if cp_data.ord_idx is not None else next_ord + i,
            )
            planning.db.add(cp)
        await planning.db.flush()
        all_cps = (await planning.db.execute(
            select(Checkpoint).where(Checkpoint.roadbook_id == roadbook_id).order_by(Checkpoint.ord_idx)
        )).scalars().all()
        return [CheckpointResponse.model_validate(c) for c in all_cps]
    # Supprimer les checkpoints existants (mode remplacement liste)
    # Supprimer nutrition/segments liés d'abord pour éviter les orphelins/stale state
    seg_ids = select(Segment.id).where(Segment.roadbook_id == roadbook_id)
    await planning.db.execute(delete(NutritionSegment).where(NutritionSegment.segment_id.in_(seg_ids)))
    await planning.db.execute(delete(Segment).where(Segment.roadbook_id == roadbook_id))
    await planning.db.execute(delete(Checkpoint).where(Checkpoint.roadbook_id == roadbook_id))
    # Recr?er dans l'ordre
    for idx, cp_data in enumerate(sorted(checkpoints, key=lambda c: c.ord_idx or 0)):
        cp = Checkpoint(
            roadbook_id=roadbook.id,
            nom=cp_data.nom,
            km_cumule=cp_data.km_cumule,
            km_depuis_precedent=cp_data.km_depuis_precedent,
            dplus_depuis_precedent=cp_data.dplus_depuis_precedent,
            dminus_depuis_precedent=cp_data.dminus_depuis_precedent,
            has_ravitaillement=cp_data.has_ravitaillement,
            assistance_personnelle_autorisee=cp_data.assistance_personnelle_autorisee,
            recuperer_sac_possible=cp_data.recuperer_sac_possible,
            temps_arret_prevu_min=cp_data.temps_arret_prevu_min,
            stop_duration_min=getattr(cp_data, 'stop_duration_min', None),
            barrier_time_min_from_start=getattr(cp_data, 'barrier_time_min_from_start', None),
            notes=getattr(cp_data, 'notes', None),
            ord_idx=idx,
        )
        planning.db.add(cp)
    await planning.db.flush()
    # Invalider les r?sultats de strat?gie existants (les IDs sont conserv?s)
    existing_strats = (await planning.db.execute(
        select(RaceStrategy).where(RaceStrategy.roadbook_id == roadbook_id)
    )).scalars().all()
    for st in existing_strats:
        st.computed_at = None
        st.duree_cible_min = None
        st.temps_arret_total_min = None
        st.result_summary_json = (st.result_summary_json or {}) | {"stale": True, "reason": "checkpoints_replaced"}
    roadbook.temps_cours_total_min = None
    roadbook.temps_arret_total_min = None
    roadbook.heure_arrivee_estimee = None
    await planning.db.commit()
    result = await planning.db.execute(
        select(Checkpoint).where(Checkpoint.roadbook_id == roadbook_id).order_by(Checkpoint.ord_idx)
    )
    return result.scalars().all()


@router.get("/roadbooks/{roadbook_id}/checkpoints", response_model=list[CheckpointResponse])
async def list_checkpoints(
    roadbook_id: int,
    planning: SportPlanningService = Depends(get_sport_planning_write_service),
):
    """Lister les checkpoints d'un roadbook."""
    athlete = await planning.get_or_create_athlete()
    roadbook = await planning.db.get(Roadbook, roadbook_id)
    if not roadbook or roadbook.athlete_id != athlete.id:
        raise HTTPException(status_code=404, detail="Roadbook non trouvé")
    result = await planning.db.execute(
        select(Checkpoint).where(Checkpoint.roadbook_id == roadbook_id).order_by(Checkpoint.ord_idx)
    )
    return result.scalars().all()


# Schemas importées plus bas - on ajoute les schémas ici
from pydantic import BaseModel, Field
from typing import List, Optional


# ... (schemas will be defined inline or imported)



@router.patch("/roadbooks/{roadbook_id}/checkpoints/{checkpoint_id}", response_model=CheckpointResponse)
async def update_checkpoint(
    roadbook_id: int,
    checkpoint_id: int,
    data: CheckpointUpdate,
    service: StrategyService = Depends(get_strategy_write_service),
):
    roadbook = await service.get_owned_roadbook(roadbook_id)
    cp = await service.db.get(Checkpoint, checkpoint_id)
    if not cp or cp.roadbook_id != roadbook.id:
        raise HTTPException(status_code=404, detail="Checkpoint non trouve")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(cp, k, v)
    await service.invalidate_strategies(roadbook_id, reason="checkpoint_updated")
    await service.db.commit()
    await service.db.refresh(cp)
    return cp


@router.delete("/roadbooks/{roadbook_id}/checkpoints/{checkpoint_id}", status_code=204)
async def delete_checkpoint(
    roadbook_id: int,
    checkpoint_id: int,
    service: StrategyService = Depends(get_strategy_write_service),
):
    roadbook = await service.get_owned_roadbook(roadbook_id)
    cp = await service.db.get(Checkpoint, checkpoint_id)
    if not cp or cp.roadbook_id != roadbook.id:
        raise HTTPException(status_code=404, detail="Checkpoint non trouve")
    segs = (await service.db.execute(
        select(Segment).where(
            Segment.roadbook_id == roadbook_id,
            ((Segment.checkpoint_amont_id == checkpoint_id) | (Segment.checkpoint_aval_id == checkpoint_id))
        )
    )).scalars().all()
    for seg in segs:
        await service.db.execute(delete(NutritionSegment).where(NutritionSegment.segment_id == seg.id))
        await service.db.delete(seg)
    await service.db.delete(cp)
    await service.invalidate_strategies(roadbook_id, reason="checkpoint_deleted")
    await service.db.commit()
    return None


@router.get("/roadbooks/{roadbook_id}/segments", response_model=list[SegmentResponse])
async def list_segments(
    roadbook_id: int,
    service: StrategyService = Depends(get_strategy_service),
):
    await service.get_owned_roadbook(roadbook_id)
    return await service.load_segments(roadbook_id)


@router.patch("/roadbooks/{roadbook_id}/segments/{segment_id}", response_model=SegmentResponse)
async def update_segment(
    roadbook_id: int,
    segment_id: int,
    data: SegmentUpdate,
    service: StrategyService = Depends(get_strategy_write_service),
):
    try:
        return await service.update_segment(roadbook_id, segment_id, data.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/roadbooks/{roadbook_id}/nutrition", response_model=list[NutritionSegmentResponse])
async def list_nutrition_segments(
    roadbook_id: int,
    service: StrategyService = Depends(get_strategy_service),
):
    await service.get_owned_roadbook(roadbook_id)
    return await service.load_nutrition_segments(roadbook_id)


@router.post("/roadbooks/{roadbook_id}/nutrition", response_model=NutritionSegmentResponse, status_code=201)
async def create_nutrition_segment(
    roadbook_id: int,
    data: NutritionSegmentCreate,
    service: StrategyService = Depends(get_strategy_write_service),
):
    try:
        return await service.upsert_nutrition_segment(roadbook_id, data.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/roadbooks/{roadbook_id}/nutrition/{nutrition_id}", response_model=NutritionSegmentResponse)
async def update_nutrition_segment(
    roadbook_id: int,
    nutrition_id: int,
    data: NutritionSegmentUpdate,
    service: StrategyService = Depends(get_strategy_write_service),
):
    try:
        return await service.upsert_nutrition_segment(roadbook_id, data.model_dump(exclude_unset=True), nutrition_id=nutrition_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/roadbooks/{roadbook_id}/strategies", response_model=list[RaceStrategyResponse])
async def list_strategies(
    roadbook_id: int,
    service: StrategyService = Depends(get_strategy_service),
):
    await service.get_owned_roadbook(roadbook_id)
    await service.ensure_default_strategies(await service.get_owned_roadbook(roadbook_id))
    return await service.load_strategies(roadbook_id)


@router.post("/roadbooks/{roadbook_id}/strategies", response_model=RaceStrategyResponse, status_code=201)
async def create_strategy(
    roadbook_id: int,
    data: RaceStrategyCreate,
    service: StrategyService = Depends(get_strategy_write_service),
):
    roadbook = await service.get_owned_roadbook(roadbook_id)
    payload = data.model_dump()
    stype = payload.get("scenario_type") or "custom"
    if stype in ("prudent", "equilibre", "ambitieux"):
        defaults = get_default_scenario(stype)
        for k in ["pace_multiplier","fatigue_base_pct_per_hour","fatigue_dplus_pct_per_1000m","night_slowdown_pct","walk_grade_up_pct_threshold","walk_speed_kmh","stop_multiplier"]:
            if payload.get(k) is None:
                payload[k] = getattr(defaults, k)
    strat = RaceStrategy(roadbook_id=roadbook.id, **{k:v for k,v in payload.items() if hasattr(RaceStrategy, k)})
    service.db.add(strat)
    if strat.is_selected:
        existing = await service.load_strategies(roadbook_id)
        for s in existing:
            s.is_selected = False
    await service.db.flush()
    await service.db.commit()
    await service.db.refresh(strat)
    return strat


@router.patch("/roadbooks/{roadbook_id}/strategies/{strategy_id}", response_model=RaceStrategyResponse)
async def update_strategy(
    roadbook_id: int,
    strategy_id: int,
    data: RaceStrategyUpdate,
    service: StrategyService = Depends(get_strategy_write_service),
):
    roadbook = await service.get_owned_roadbook(roadbook_id)
    strat = await service.db.get(RaceStrategy, strategy_id)
    if not strat or strat.roadbook_id != roadbook.id:
        raise HTTPException(status_code=404, detail="Strategie non trouvee")
    updates = data.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(strat, k, v)
    if updates.get("is_selected"):
        others = await service.load_strategies(roadbook_id)
        for s in others:
            if s.id != strat.id:
                s.is_selected = False
    await service.db.flush()
    await service.db.commit()
    await service.db.refresh(strat)
    return strat


@router.post("/roadbooks/{roadbook_id}/strategies/{strategy_id}/select", response_model=RaceStrategyResponse)
async def select_strategy_endpoint(
    roadbook_id: int,
    strategy_id: int,
    scenario_type: str | None = None,
    service: StrategyService = Depends(get_strategy_write_service),
):
    roadbook = await service.get_owned_roadbook(roadbook_id)
    strat = (await service.db.execute(
        select(RaceStrategy).where(RaceStrategy.id == strategy_id, RaceStrategy.roadbook_id == roadbook.id)
    )).scalar_one_or_none()
    target_type = scenario_type
    if not strat:
        # fallback: prefer explicit scenario_type, else try to resolve from existing strategies
        if not target_type:
            strats = await service.load_strategies(roadbook_id)
            found = next((s for s in strats if s.is_selected), None) or (strats[0] if strats else None)
            target_type = found.scenario_type if found else None
    else:
        target_type = strat.scenario_type
    if not target_type:
        # last resort: ensure defaults then pick requested or equilibre
        await service.ensure_default_strategies(roadbook)
        await service.db.commit()
        strats = await service.load_strategies(roadbook_id)
        found = next((s for s in strats if s.scenario_type == 'equilibre'), None) or (strats[0] if strats else None)
        if not found:
            raise HTTPException(status_code=404, detail="Strategie non trouvee")
        target_type = found.scenario_type
    selected = await service.select_scenario(roadbook_id, target_type)
    return selected


@router.post("/roadbooks/{roadbook_id}/recalculate", response_model=StrategyCompareResponse)
async def recalculate_roadbook_strategy(
    roadbook_id: int,
    data: StrategyRecalculateRequest = Body(default_factory=StrategyRecalculateRequest),
    service: StrategyService = Depends(get_strategy_write_service),
):
    try:
        t0 = time.perf_counter()
        result = await service.recalculate(roadbook_id, persist=data.persist)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        result["perf"] = {"recalculate_ms": elapsed_ms, "persist": bool(data.persist)}
        if data.persist:
            try:
                roadbook = await service.get_owned_roadbook(roadbook_id)
                checkpoints = await service.load_checkpoints(roadbook_id)
                strategies = await service.load_strategies(roadbook_id)
                fp = service._projection_fingerprint(roadbook, checkpoints, strategies)
                from app.services.strategy_service import _COMPARE_CACHE, _COMPARE_CACHE_MAX
                _COMPARE_CACHE[(roadbook_id, fp)] = result
                if len(_COMPARE_CACHE) > _COMPARE_CACHE_MAX:
                    for k in list(_COMPARE_CACHE.keys())[: len(_COMPARE_CACHE) - _COMPARE_CACHE_MAX]:
                        _COMPARE_CACHE.pop(k, None)
                result["projection_fingerprint"] = fp
                result["projection_status"] = "up_to_date"
            except Exception:
                logger.debug("Unable to prime strategy compare cache after recalc", exc_info=True)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return result


@router.post("/roadbooks/{roadbook_id}/strategies/compare", response_model=StrategyCompareResponse)
async def compare_roadbook_strategies(
    roadbook_id: int,
    recompute: bool = Query(False, description="Force recalculation instead of using cached/persisted projection"),
    service: StrategyService = Depends(get_strategy_service),
):
    try:
        t0 = time.perf_counter()
        result = await service.compare(roadbook_id, persist=False, recompute=recompute)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        # coherence is always computed from current DB state (never stale cache)
        result["coherence"] = service.validate_coherence(await service.get_owned_roadbook(roadbook_id), await service.load_checkpoints(roadbook_id), None)
        perf = result.get("perf") if isinstance(result.get("perf"), dict) else {}
        perf.update({"compare_ms": elapsed_ms, "recompute": bool(recompute), "cache_status": result.get("projection_status")})
        result["perf"] = perf
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        logger.exception("Strategy compare failed")
        raise HTTPException(status_code=500, detail=f"strategy compare failed: {e}")
    return result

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
