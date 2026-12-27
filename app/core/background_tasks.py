import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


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
            logger.exception("[GARMIN-SYNC] Cycle en échec")
        await asyncio.sleep(900)


async def _cm_publish_loop() -> None:
    """A04: publie automatiquement les publications planifiées dont l'horaire est échu."""
    from sqlalchemy import select, update

    from app.db.session import get_db
    from app.models.sport import SportPublication
    from app.services.community_manager.pipeline import publish_targets

    while True:
        try:
            async for db in get_db():
                now = datetime.now(timezone.utc).replace(tzinfo=None)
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
                        # claim atomique: ne traiter que si toujours planifiée/validée avec échéance
                        claim = await db.execute(
                            update(SportPublication)
                            .where(
                                SportPublication.id == pub.id,
                                SportPublication.status.in_(["validated", "scheduled"]),
                                SportPublication.shared_at.is_(None),
                            )
                            .values(status="publishing", error_message=None)
                        )
                        if (claim.rowcount or 0) < 1:
                            await db.rollback()
                            continue
                        await db.commit()

                        fresh = await db.get(SportPublication, pub.id)
                        if not fresh:
                            continue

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
                            if not fresh.user_id:
                                logger.warning("[CM-PUBLISH] Publication %s sans user_id, planification ignorée", fresh.id)
                                fresh.status = "failed"
                                fresh.error_message = "Publication planifiée sans utilisateur propriétaire (user_id manquant)"
                                await db.commit()
                                continue
                            targets = publish_targets(fresh)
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
                                    "user_id": fresh.user_id,
                                    "target": target,
                                    "data": {"caption_override": fresh.content or ""},
                                },
                            )
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        logger.exception("[CM-PUBLISH] Echec planification A04 pour publication %s", pub.id)
                        try:
                            await db.rollback()
                        except Exception:
                            pass
                        # remettre en scheduled pour retry au prochain tour (borné par l'heure/erreur)
                        try:
                            fresh = await db.get(SportPublication, pub.id)
                            if fresh and fresh.status == "publishing":
                                fresh.status = "scheduled" if fresh.scheduled_at else "validated"
                                fresh.error_message = "Échec planification A04 (retry automatique)"
                                await db.commit()
                        except Exception:
                            logger.exception("[CM-PUBLISH] Impossible de remettre la publication %s en scheduled", pub.id)
                            try:
                                await db.rollback()
                            except Exception:
                                pass
                break
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("[CM-PUBLISH] Boucle en échec")
        await asyncio.sleep(60)


async def _ad_sync_loop() -> None:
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
                        logger.info("[AD-SYNC] Synchro automatique nocturne config %s (%s)", config.id, config.name)
                        await DatabaseADService(db).sync_users(config)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        logger.exception("[AD-SYNC] Synchro automatique en échec (config %s)", config.id)
                break
        except asyncio.CancelledError:
            raise
        except Exception:
            # Une erreur de la boucle ne doit pas tuer l'application.
            logger.exception("[AD-SYNC] Boucle de synchro automatique en échec")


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
        except Exception:
            # Une analyse en echec ne doit jamais tuer l'application.
            logger.exception("[SPORT-ANALYSIS] Cycle en échec")
        await asyncio.sleep(60)


async def _meta_sync_loop() -> None:
    """Synchro automatique Meta Analytics (toutes les 4h, besteffort)."""
    from app.services.meta_analytics.scheduler import meta_sync_loop

    while True:
        try:
            await meta_sync_loop()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("[META-SYNC] Boucle en échec")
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
    except Exception:  # noqa: BLE001 - le reset ne doit pas bloquer la boucle
        logger.exception("[PHOTO-JOBS] Reset jobs orphelins impossible")

    while True:
        try:
            async for db in get_db():
                await process_photo_jobs(db)
                await maybe_schedule_scan(db)
                break
        except asyncio.CancelledError:
            raise
        except Exception:
            # Une erreur de job ne doit jamais tuer l'application.
            logger.exception("[PHOTO-JOBS] Boucle en échec")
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
        except Exception:
            # Erreur de surveillance ne doit pas tuer l'application.
            logger.exception("[MONITORING] Boucle en échec")
        try:
            # Actualisation peu fréquente des interfaces web déjà détectées
            # (uniquement les URL périmées, lot borné) — voir IT_WEB_DETECT_*.
            async for db in get_db():
                await AssetMonitoringService(db).refresh_due_management_urls()
        except asyncio.CancelledError:
            raise
        except Exception:
            # Un échec de l'actualisation web ne doit pas tuer la boucle.
            logger.exception("[MONITORING] Refresh interfaces web en échec")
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
                        except Exception:
                            logger.exception("[SURVEILLE] Erreur détection caméra %s", cam.name)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("[SURVEILLE] Boucle en échec")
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
            # Align metadata from registry; NEVER touch status (DB is source of truth for activation).
            db_mod.name = reg_module.info.name
            db_mod.description = reg_module.info.description
            db_mod.icon = reg_module.info.icon
            db_mod.order = reg_module.info.order
            db_mod.version = reg_module.info.version
            db_mod.route_path = reg_module.info.route_path
            db_mod.component_path = reg_module.info.component_path
            db_mod.required_permissions = reg_module.info.required_permissions
            db_mod.is_core = reg_module.info.is_core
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


async def ensure_modules_registered():
    from app.modules import module_registry, register_all_modules

    if not module_registry._modules:
        register_all_modules()


async def cancel_task(task):
    if not task:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


async def _inbox_loop() -> None:
    """Scan p?riodique du dossier inbox g?n?rique (imports automatiques)."""
    from app.db.session import get_db
    from app.services.inbox import scan_and_process_inbox, ensure_inbox_dirs, ensure_default_rules

    ensure_inbox_dirs()
    # seed default rules once (best-effort)
    try:
        async for db in get_db():
            await ensure_default_rules(db)
            break
    except Exception:
        logger.exception("[INBOX] Seed r?gles par d?faut impossible")

    while True:
        try:
            if settings.INBOX_ENABLED:
                async for db in get_db():
                    await scan_and_process_inbox(db)
                    break
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("[INBOX] Boucle en ?chec")
        await asyncio.sleep(max(15, int(settings.INBOX_POLL_SECONDS)))
