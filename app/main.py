import os
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi import middleware as slowapi_middleware
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.routing import Match

from app.api import auth, audit, buildings, dashboard, development, domotique, equipment, housing, it_asset, maintenance, modules, admin, volunteer, sport, administrative, agenda, notifications, photos, ai, intendance, sport_publications, community_manager, meta_analytics
from app.core.config import get_settings
from app.core.limiter import limiter
from app.db.session import close_db, init_db
from app.modules import register_all_modules
from app.services.ai_gateway.config_store import apply_from_db as apply_ai_settings_from_db
from app.services.dashboard import register_dashboard_widgets
from app.services.domotique.engine import domotique_loop
from app.services.surveillance_capture import capture_manager
from app.services.domotique.seed import seed_domotique
from app.services.notifications.config_store import apply_vapid_from_db
from app.services.photo.service import PhotoServiceError
from app.services.rbac import seed_default_rbac

settings = get_settings()
garmin_sync_task = None
ad_sync_task = None
sport_analysis_task = None
domotique_task = None
photo_job_task = None
meta_sync_task = None
cm_publish_task = None

# Register modules immediately at import time to ensure they are available
# regardless of lifespan/startup handler execution
import sys
sys.stderr.write(">>> REGISTERING MODULES AT IMPORT TIME <<<\n")
sys.stderr.flush()
register_all_modules()
sys.stderr.write(">>> MODULES REGISTERED <<<\n")
sys.stderr.flush()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global garmin_sync_task, ad_sync_task, domotique_task, sport_analysis_task, photo_job_task, meta_sync_task, surveillance_motion_task, monitoring_task, cm_publish_task
    await init_db()
    # register_all_modules() called at import time above
    register_dashboard_widgets()
    from app.db.session import get_db_context
    async with get_db_context() as db:
        await seed_default_rbac(db)
        await _sync_module_statuses(db)
        await apply_ai_settings_from_db(db)
        await apply_vapid_from_db(db)
        await seed_domotique(db)
    garmin_sync_task = asyncio.create_task(_garmin_sync_loop())
    ad_sync_task = asyncio.create_task(_ad_sync_loop())
    sport_analysis_task = asyncio.create_task(_sport_analysis_loop())
    meta_sync_task = asyncio.create_task(_meta_sync_loop())
    domotique_task = asyncio.create_task(domotique_loop())
    surveillance_motion_task = asyncio.create_task(_surveillance_motion_loop())
    if settings.PHOTO_ENABLED:
        photo_job_task = asyncio.create_task(_photo_job_loop())
    cm_publish_task = asyncio.create_task(_cm_publish_loop())
    monitoring_task = asyncio.create_task(_monitoring_loop())
    yield
    if photo_job_task:
        photo_job_task.cancel()
        try:
            await photo_job_task
        except asyncio.CancelledError:
            pass
    if cm_publish_task:
        cm_publish_task.cancel()
        try:
            await cm_publish_task
        except asyncio.CancelledError:
            pass
    if domotique_task:
        domotique_task.cancel()
        try:
            await domotique_task
        except asyncio.CancelledError:
            pass
    if sport_analysis_task:
        sport_analysis_task.cancel()
        try:
            await sport_analysis_task
        except asyncio.CancelledError:
            pass
    if meta_sync_task:
        meta_sync_task.cancel()
        try:
            await meta_sync_task
        except asyncio.CancelledError:
            pass
    if ad_sync_task:
        ad_sync_task.cancel()
        try:
            await ad_sync_task
        except asyncio.CancelledError:
            pass
    if garmin_sync_task:
        garmin_sync_task.cancel()
        try:
            await garmin_sync_task
        except asyncio.CancelledError:
            pass
    if monitoring_task:
        monitoring_task.cancel()
        try:
            await monitoring_task
        except asyncio.CancelledError:
            pass
    if surveillance_motion_task:
        surveillance_motion_task.cancel()
        try:
            await surveillance_motion_task
        except asyncio.CancelledError:
            pass
    await capture_manager.shutdown()
    await close_db()


async def _garmin_sync_loop() -> None:
    from app.db.session import get_db
    from app.services.garmin import SportGarminConnectService

    while True:
        try:
            async for db in get_db():
                await SportGarminConnectService(db).sync_all_connections()
                break
        except asyncio.CancelledError:
            raise
        except Exception:
            # Garmin outages must not affect application startup or other modules.
            pass
        await asyncio.sleep(900)


async def _cm_publish_loop() -> None:
    """A04: publie automatiquement les publications validées dont l'horaire est échu."""
    from datetime import datetime, timezone

    from sqlalchemy import select

    from app.db.session import get_db
    from app.models.sport import SportPublication
    from app.models.user import User

    while True:
        try:
            async for db in get_db():
                now = datetime.utcnow()
                res = await db.execute(
                    select(SportPublication)
                    .where(
                        SportPublication.status.in_(["validated", "scheduled"]),
                        SportPublication.scheduled_at.is_not(None),
                        SportPublication.scheduled_at <= now,
                        SportPublication.shared_at.is_(None),
                    )
                    .order_by(SportPublication.scheduled_at.asc())
                    .limit(10)
                )
                due = list(res.scalars().all())
                for pub in due:
                    try:
                        # claim atomique: ne traiter que si toujours validated
                        fresh = await db.get(SportPublication, pub.id)
                        if not fresh or fresh.status not in ("validated", "scheduled") or fresh.shared_at is not None:
                            continue
                        user = await db.get(User, fresh.created_by_id)
                        if user is None:
                            continue
                        # marquer publishing pour éviter double prise
                        fresh.status = "publishing"
                        fresh.error_message = None
                        await db.commit()

                        from app.services.photo.jobs import enqueue_job
                        from app.models.photo import PhotoJob
                        # idempotent: reuse active job if any
                        existing_q = await db.execute(
                            select(PhotoJob).where(
                                PhotoJob.type == "community_publish",
                                PhotoJob.status.in_(["pending", "running"]),
                            )
                        )
                        existing = None
                        for j in existing_q.scalars():
                            if (j.payload_json or {}).get("publication_id") == fresh.id:
                                existing = j
                                break
                        if existing is None:
                            targets = fresh.publish_targets or []
                            enabled = [t.get("platform") for t in targets if isinstance(t, dict) and t.get("enabled", True) and t.get("platform")]
                            target = "both"
                            if enabled == ["instagram"]:
                                target = "instagram"
                            elif enabled == ["facebook"]:
                                target = "facebook"
                            await enqueue_job(
                                db,
                                type="community_publish",
                                photo_id=None,
                                payload={
                                    "publication_id": fresh.id,
                                    "user_id": user.id,
                                    "target": target,
                                    "data": {"caption_override": fresh.content or ""},
                                },
                            )
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        try:
                            await db.rollback()
                        except Exception:
                            pass
                        # remettre en validated pour retry au prochain tour (borné par l'heure/erreur)
                        try:
                            fresh = await db.get(SportPublication, pub.id)
                            if fresh and fresh.status == "publishing":
                                fresh.status = "validated"
                                fresh.error_message = "Échec planification A04 (retry automatique)"
                                await db.commit()
                        except Exception:
                            try:
                                await db.rollback()
                            except Exception:
                                pass
                break
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(60)


async def _ad_sync_loop() -> None:
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from app.db.session import get_db
    from app.models.ad_integration import ADConfig
    from app.services.ad import DatabaseADService

    # Synchro automatique chaque nuit a 03:00 (Europe/Paris).
    tz = ZoneInfo("Europe/Paris")
    while True:
        try:
            now = datetime.now(tz)
            next_run = now.replace(hour=3, minute=0, second=0, microsecond=0)
            if next_run <= now:
                next_run += timedelta(days=1)
            await asyncio.sleep((next_run - now).total_seconds())

            async for db in get_db():
                configs = (
                    await db.execute(
                        select(ADConfig)
                        .options(selectinload(ADConfig.group_mappings))
                        .where(ADConfig.is_active.is_(True))
                    )
                ).scalars().all()
                for config in configs:
                    try:
                        print(f"[AD-SYNC] Synchro automatique nocturne — config {config.id} ({config.name})")
                        await DatabaseADService(db).sync_users(config)
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        print(f"[AD-SYNC] Synchro automatique en echec (config {config.id}): {exc}")
                break
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Une erreur de la boucle ne doit pas tuer l'application.
            print(f"[AD-SYNC] Boucle de synchro automatique: {exc}")


async def _sport_analysis_loop() -> None:
    from app.db.session import get_db
    from app.services.sport_analysis_service import run_sport_analysis_cycle

    # Analyses sportives automatiques (matin / soir / activité).
    # L'idempotence en base permet de relancer le cycle fréquemment.
    while True:
        try:
            async for db in get_db():
                await run_sport_analysis_cycle(db)
                break
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Une analyse en echec ne doit jamais tuer l'application.
            print(f"[SPORT-ANALYSIS] Cycle en echec: {exc}")
        await asyncio.sleep(60)


async def _meta_sync_loop() -> None:
    """Synchro automatique Meta Analytics (toutes les 4h, besteffort)."""
    from app.services.meta_analytics.scheduler import meta_sync_loop

    while True:
        try:
            await meta_sync_loop()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[META-SYNC] Boucle en echec: {exc}")
        await asyncio.sleep(4 * 60 * 60)


async def _photo_job_loop() -> None:
    """Consomme la file des tâches photos (ingest, analyse IA, ...).

    V3 : après chaque tour, le scan périodique du stockage (si
    ``PHOTO_NAS_SCAN_ENABLED``) est mis en file s'il est dû — jamais
    exécuté ici en synchrone."""
    from app.db.session import get_db
    from app.services.photo.jobs import process_photo_jobs, reset_running_jobs
    from app.services.photo.scan import maybe_schedule_scan

    # Un 'running' en base au lancement vient d'un processus mort : remis en
    # file avant la première consommation (seule reprise des scan_import).
    try:
        async for db in get_db():
            await reset_running_jobs(db)
            break
    except Exception as exc:  # noqa: BLE001 - le reset ne doit pas bloquer la boucle
        print(f"[PHOTO-JOBS] Reset jobs orphelins impossible: {exc}")

    while True:
        try:
            async for db in get_db():
                await process_photo_jobs(db)
                await maybe_schedule_scan(db)
                break
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Une erreur de job ne doit jamais tuer l'application.
            print(f"[PHOTO-JOBS] Boucle en échec: {exc}")
        await asyncio.sleep(settings.PHOTO_JOB_POLL_SECONDS)


async def _monitoring_loop() -> None:
    """Boucle de supervision périodique des assets IT."""
    from app.db.session import get_db
    from app.services.it_asset import AssetMonitoringService

    while True:
        try:
            async for db in get_db():
                await AssetMonitoringService(db).check_all_assets()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Erreur de surveillance ne doit pas tuer l'application.
            print(f"[MONITORING] Boucle en échec: {exc}")
        try:
            # Actualisation peu fréquente des interfaces web déjà détectées
            # (uniquement les URL périmées, lot borné) — voir IT_WEB_DETECT_*.
            async for db in get_db():
                await AssetMonitoringService(db).refresh_due_management_urls()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Un échec de l'actualisation web ne doit pas tuer la boucle.
            print(f"[MONITORING] Refresh interfaces web en échec: {exc}")
        await asyncio.sleep(300)  # Tous les 5 minutes



async def _surveillance_motion_loop() -> None:
    """Boucle de détection mouvement surveillance toutes les 5 s."""
    from sqlalchemy import select

    from app.db.session import get_db
    from app.models.domotique import SurveillanceCamera
    from app.services.surveillance import detect_motion_and_notify

    while True:
        try:
            async for db in get_db():
                cameras = (
                    await db.execute(
                        select(SurveillanceCamera).where(SurveillanceCamera.enabled == True)
                    )
                ).scalars().all()
                for cam in cameras:
                    if cam.detection_enabled:
                        try:
                            await detect_motion_and_notify(db, cam)
                        except Exception as exc:
                            print(f"[SURVEILLE] Erreur détection caméra {cam.name}: {exc}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[SURVEILLE] Boucle en échec: {exc}")
        await asyncio.sleep(5)
 
async def _sync_module_statuses(db):
    from sqlalchemy import select
    from app.models.module import Module as ModuleModel
    from app.modules import module_registry

    result = await db.execute(select(ModuleModel))
    db_modules = {m.code: m for m in result.scalars().all()}
    for code, reg_module in module_registry._modules.items():
        db_mod = db_modules.get(code)
        if db_mod:
            db_mod.name = reg_module.info.name
            db_mod.description = reg_module.info.description
            reg_module.info.status = db_mod.status
        else:
            new_mod = ModuleModel(
                code=code,
                name=reg_module.info.name,
                description=reg_module.info.description,
                icon=reg_module.info.icon,
                order=reg_module.info.order,
                status=reg_module.info.status,
                version=reg_module.info.version,
                route_path=reg_module.info.route_path,
                component_path=reg_module.info.component_path,
                required_permissions=reg_module.info.required_permissions,
                is_core=reg_module.info.is_core,
            )
            db.add(new_mod)
    await db.commit()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
)

# Fallback: ensure modules are registered even if lifespan doesn't run
@app.on_event("startup")
async def _ensure_modules_registered():
    from app.modules import register_all_modules, module_registry
    if not module_registry._modules:
        register_all_modules()

# Les assets du frontend ne sont pas de l'API et ne doivent pas consommer le
# quota global (10 requêtes / 60 s par défaut). Les StaticFiles n'ont pas
# d'attribut ``endpoint`` : sans exemption explicite, _find_route_handler
# retombe sur spa_catchall et chaque JS/CSS chargé au démarrage compte dans le
# quota, ce qui renvoie des 429 et rend la page inutilisable.
_STATIC_RATE_LIMIT_PATHS = ("/", "/favicon.ico", "/manifest.webmanifest", "/sw.js")
_STATIC_RATE_LIMIT_PREFIXES = (
    "/js/",
    "/css/",
    "/images/",
    "/icons/",
    "/vendor/",
    "/music/",
)
# Le polling du statut de publication est un GET léger appelé en rafale (2 jobs
# x 10 tentatives espacées de 1,2 s). Avec le quota global 10/60 s, la 11e
# requête renvoyait 429 et l'UI concluait à tort « Publication impossible »
# alors que le job avait réussi. Seul ce GET est exempté : POST /publish et
# /auth restent limités.
_PUBLISH_POLL_RATE_LIMIT_PREFIX = "/community-manager/studio/publish-job/"

# slowapi 0.1.10 ne sait pas résoudre les routeurs inclus « lazy » de FastAPI
# 0.141 (objets _IncludedRouter sans attribut endpoint) : sans ce shim,
# _find_route_handler renvoie None et _should_exempt exempt toutes les routes
# de l'API, y compris /auth/login et /auth/refresh.
_original_find_route_handler = slowapi_middleware._find_route_handler


def _find_route_handler_compat(routes, scope):
    path = scope.get("path", "")
    if (
        path in _STATIC_RATE_LIMIT_PATHS
        or path.startswith(_STATIC_RATE_LIMIT_PREFIXES)
        or path.startswith(_PUBLISH_POLL_RATE_LIMIT_PREFIX)
    ):
        return None
    handler = _original_find_route_handler(routes, scope)
    if handler is not None:
        return handler
    for route in routes:
        effective_routes = getattr(route, "effective_route_contexts", None)
        if effective_routes is None:
            continue
        for context in effective_routes():
            match, _ = context.matches(scope)
            if match == Match.FULL and getattr(context, "endpoint", None):
                return context.endpoint
    return None


slowapi_middleware._find_route_handler = _find_route_handler_compat

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
# Sans ce middleware, les default_limits du Limiter ne sont jamais évalués.
app.add_middleware(SlowAPIMiddleware)


async def _photo_service_error_handler(request: Request, exc: PhotoServiceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


app.add_exception_handler(PhotoServiceError, _photo_service_error_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=3600,
)

@app.get("/health")
async def health_check():
    return {"status": "ok", "version": settings.APP_VERSION}

SPA_PREFIXES = ("api/", "auth/", "admin/", "docs", "redoc", "openapi", "health/", "css/", "js/", "images/", "modules/", "dashboard/", "notifications/", "files/", "community-manager/")


def _is_spa_navigation(request: Request) -> bool:
    return (
        request.method == "GET"
        and SPA_INDEX
        and request.headers.get("accept", "").startswith("text/html")
        and not any(request.url.path.startswith(f"/{prefix}") for prefix in SPA_PREFIXES)
        and not request.url.path.startswith("/housing/public/")
        and not request.url.path.startswith("/sport/publications/meta/")
    )


@app.middleware("http")
async def spa_fallback_middleware(request: Request, call_next):
    if _is_spa_navigation(request):
        return FileResponse(SPA_INDEX)

    response = await call_next(request)
    if (
        response.status_code in (401, 404, 422)
        and _is_spa_navigation(request)
    ):
        return FileResponse(SPA_INDEX)
    return response

app.include_router(auth.router)
app.include_router(modules.router)
app.include_router(admin.router)
app.include_router(admin.settings_router)
app.include_router(audit.router)
app.include_router(buildings.router)
app.include_router(dashboard.router)
app.include_router(equipment.router)
app.include_router(it_asset.router)
app.include_router(housing.router)
app.include_router(maintenance.router)
app.include_router(development.router)
app.include_router(volunteer.router)
app.include_router(sport.router)
app.include_router(sport_publications.router)
app.include_router(sport_publications.public_router)
app.include_router(domotique.router)
app.include_router(notifications.router)
app.include_router(administrative.router)
app.include_router(agenda.router)
app.include_router(photos.public_router)
app.include_router(photos.router)
app.include_router(ai.router)
app.include_router(intendance.router)
app.include_router(community_manager.router)
app.include_router(community_manager.sport_router)
app.include_router(meta_analytics.router)

frontend_path = os.path.join(os.path.dirname(__file__), "..", "src", "public")
SPA_INDEX = None
if os.path.exists(frontend_path):
    SPA_INDEX = os.path.join(frontend_path, "index.html")
    app.mount("/css", StaticFiles(directory=os.path.join(frontend_path, "css")), name="css")
    app.mount("/js", StaticFiles(directory=os.path.join(frontend_path, "js")), name="js")
    app.mount("/images", StaticFiles(directory=os.path.join(frontend_path, "images")), name="images")
    vendor_dir = os.path.join(frontend_path, "vendor")
    if os.path.isdir(vendor_dir):
        app.mount("/vendor", StaticFiles(directory=vendor_dir), name="vendor")
    icons_dir = os.path.join(frontend_path, "icons")
    if os.path.isdir(icons_dir):
        app.mount("/icons", StaticFiles(directory=icons_dir), name="icons")
    music_dir = os.path.join(frontend_path, "music")
    if os.path.isdir(music_dir):
        app.mount("/music", StaticFiles(directory=music_dir), name="music")

    @app.get("/")
    async def serve_index():
        index_path = os.path.join(frontend_path, "index.html")
        if os.path.exists(index_path):
            return FileResponse(index_path)
        return {"message": "Frontend not built"}

    @app.get("/manifest.webmanifest")
    async def serve_web_manifest():
        # Manifest PWA : MIME explicite (le catchall SPA renverrait index.html).
        manifest_path = os.path.join(frontend_path, "manifest.webmanifest")
        if os.path.exists(manifest_path):
            return FileResponse(manifest_path, media_type="application/manifest+json")
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    @app.get("/sw.js")
    async def serve_service_worker():
        # Service worker des notifications telephone : doit etre servi avec
        # un type MIME JavaScript (le catchall SPA renverrait index.html).
        sw_path = os.path.join(frontend_path, "sw.js")
        if os.path.exists(sw_path):
            return FileResponse(sw_path, media_type="application/javascript")
        return JSONResponse(status_code=404, content={"detail": "Not Found"})


@app.get("/files/{full_path:path}")
async def reject_file_path(full_path: str):
    """Ne jamais laisser le fallback SPA traiter un chemin de fichiers arbitraire."""
    return JSONResponse(status_code=404, content={"detail": "Not Found"})


@app.get("/{full_path:path}")
async def spa_catchall(full_path: str):
    if SPA_INDEX:
        return FileResponse(SPA_INDEX)
    return JSONResponse(status_code=404, content={"detail": "Not Found"})
