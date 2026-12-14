import os
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    admin,
    administrative,
    agenda,
    ai,
    audit,
    auth,
    buildings,
    chiffrage,
    community_manager,
    dashboard,
    development,
    domotique,
    equipment,
    housing,
    inbox,
    intendance,
    it_asset,
    maintenance,
    meta_analytics,
    modules,
    notifications,
    photos,
    sport,
    sport_publications,
    volunteer,
)
from app.core.background_tasks import (
    _ad_sync_loop,
    _cm_publish_loop,
    _inbox_loop,
    _garmin_sync_loop,
    _meta_sync_loop,
    _monitoring_loop,
    _photo_job_loop,
    _sport_analysis_loop,
    _surveillance_motion_loop,
    _sync_module_statuses,
    cancel_task,
    ensure_modules_registered,
)
from app.core.config import get_settings
from app.core.http_setup import (
    _find_route_handler_compat,
    configure_exception_handlers,
    configure_rate_limiting,
    configure_spa,
)
from app.db.session import close_db, init_db
from app.modules import register_all_modules
from app.services.ai_gateway.config_store import apply_from_db as apply_ai_settings_from_db
from app.services.dashboard import register_dashboard_widgets
from app.services.domotique.engine import domotique_loop
from app.services.domotique.seed import seed_domotique
from app.services.notifications.config_store import apply_vapid_from_db
from app.services.rbac import seed_default_rbac
from app.services.surveillance_capture import capture_manager

settings = get_settings()
logger = logging.getLogger(__name__)

garmin_sync_task = None
ad_sync_task = None
sport_analysis_task = None
domotique_task = None
photo_job_task = None
meta_sync_task = None
cm_publish_task = None
surveillance_motion_task = None
monitoring_task = None
inbox_task = None

# Register modules immediately at import time to ensure they are available
# regardless of lifespan/startup handler execution
register_all_modules()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global garmin_sync_task, ad_sync_task, domotique_task, sport_analysis_task, photo_job_task, meta_sync_task, surveillance_motion_task, monitoring_task, cm_publish_task, inbox_task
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
    inbox_task = asyncio.create_task(_inbox_loop())
    yield
    for task in (
        photo_job_task,
        cm_publish_task,
        inbox_task,
        domotique_task,
        sport_analysis_task,
        meta_sync_task,
        ad_sync_task,
        garmin_sync_task,
        monitoring_task,
        surveillance_motion_task,
    ):
        await cancel_task(task)
    await capture_manager.shutdown()
    await close_db()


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
    await ensure_modules_registered()


configure_rate_limiting(app)
configure_exception_handlers(app)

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
app.include_router(chiffrage.router)
app.include_router(inbox.router)
app.include_router(community_manager.router)
app.include_router(community_manager.sport_router)
app.include_router(meta_analytics.router)

frontend_path = os.path.join(os.path.dirname(__file__), "..", "src", "public")
SPA_INDEX = os.path.join(frontend_path, "index.html")
configure_spa(app, frontend_path, SPA_INDEX)
