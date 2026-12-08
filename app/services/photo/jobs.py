"""File de tâches d'arrière-plan du module Photos.

Mécanisme repris du pattern « job persistant en base » (type
``DevelopmentTask``) : les jobs sont écrits par les endpoints puis consommés
soit par la boucle ``photo_job_loop`` (lifespan), soit immédiatement après la
réponse via ``BackgroundTasks`` si ``PHOTO_BACKGROUND_JOBS`` est actif.

Le traitement lourd (Pillow) s'exécute dans un thread pour ne jamais bloquer
la boucle d'événements — la galerie reste réactive pendant l'import.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.photo import Photo, PhotoFace, PhotoJob, PhotoPlace
from app.models.sport import StoryDraft
from app.models.user import User
from app.services.photo.storage import PhotoStorageError, get_photo_storage

logger = logging.getLogger(__name__)

JobHandler = Callable[[AsyncSession, Photo | None, dict], Awaitable[None]]

# Un job 'running' plus ancien que ce délai est considéré comme orphelin
# (processus mort en plein traitement) et re-mis en file : sans ça, la photo
# resterait « pending » à vie après un crash. Large marge par rapport à la
# durée réelle d'un ingest pour ne jamais reprendre un job encore vivant.
STALE_RUNNING_AFTER = timedelta(minutes=15)


def _utcnow() -> datetime:
    # Horloge alignée sur CURRENT_TIMESTAMP (UTC) des bases MySQL / SQLite.
    return datetime.now(UTC).replace(tzinfo=None)


async def reset_running_jobs(db: AsyncSession) -> int:
    """Remet en file les jobs laissés 'running' par un processus mort.

    À appeler une fois au démarrage : un job 'running' en base au lancement
    ne peut appartenir à aucun traitant vivant (aucune requête n'a encore
    été servie). C'est le seul endroit où un ``scan_import`` interrompu est
    repris — la reprise « stale » l'en exclut car il tourne légitimement
    des heures."""
    result = await db.execute(
        update(PhotoJob)
        .where(PhotoJob.status == "running")
        .values(status="pending", available_at=_utcnow() - timedelta(seconds=1))
    )
    await db.commit()
    if result.rowcount:
        logger.warning(
            "[PHOTO-JOBS] %s job(s) 'running' orphelin(s) du démarrage précédent remis en file",
            result.rowcount,
        )
    return result.rowcount


class PhotoJobError(Exception):
    pass


async def enqueue_job(
    db: AsyncSession,
    *,
    type: str,
    photo_id: int | None = None,
    payload: dict[str, Any] | None = None,
    commit: bool = True,
) -> PhotoJob:
    """Ajoute un job à la file.

    ``commit=False`` : le job est simplement flushé, pour que l'appelant
    l'enregistre dans SA transaction (photo + job atomiques à l'import).
    """
    job = PhotoJob(
        photo_id=photo_id,
        type=type,
        status="pending",
        payload_json=payload or {},
        max_attempts=get_settings().PHOTO_JOB_MAX_ATTEMPTS,
        # Petite tolérance de barrière : le job doit être immédiatement
        # consommable même si l'horloge applicative avance d'une fraction
        # par rapport à CURRENT_TIMESTAMP (secondes tronquées).
        available_at=_utcnow() - timedelta(seconds=1),
    )
    db.add(job)
    try:
        if commit:
            await db.commit()
            await db.refresh(job)
        else:
            await db.flush()
    except IntegrityError:
        if commit:
            await db.rollback()
        else:
            # L'appelant possède la transaction; il doit décider.
            raise
        # Idempotence DB-side (si contrainte unique active): retourner le job actif existant.
        pub_id = payload.get("publication_id") if isinstance(payload, dict) else None
        if pub_id is not None:
            existing = await db.execute(
                select(PhotoJob)
                .where(
                    PhotoJob.type == type,
                    PhotoJob.status.in_(("pending", "running")),
                )
                .order_by(PhotoJob.created_at.desc())
                .limit(50)
            )
            for row in existing.scalars().all():
                pld = row.payload_json if isinstance(row.payload_json, dict) else {}
                if str(pld.get("publication_id")) == str(pub_id):
                    return row
        existing = await find_active_job(db, type=type, photo_id=photo_id)
        if existing is not None:
            return existing
        raise
    return job


async def find_active_job(
    db: AsyncSession, *, type: str, photo_id: int | None
) -> PhotoJob | None:
    """Job en attente ou en cours pour (type, photo) — anti-doublons."""
    result = await db.execute(
        select(PhotoJob)
        .where(
            PhotoJob.type == type,
            PhotoJob.photo_id == photo_id,
            PhotoJob.status.in_(("pending", "running")),
        )
        .order_by(PhotoJob.created_at)
        .limit(1)
    )
    return result.scalars().first()


async def enqueue_job_unique(
    db: AsyncSession,
    *,
    type: str,
    photo_id: int | None = None,
    payload: dict[str, Any] | None = None,
    commit: bool = True,
) -> PhotoJob:
    """Ajoute un job sauf si un job du même type est déjà en file.

    Retourne le job existant ou le job créé : jamais deux jobs « analyze »
    ou « embedding » simultanés pour une même photo (double travail et
    écritures concurrentes sur la même ligne d'analyse).
    """
    existing = await find_active_job(db, type=type, photo_id=photo_id)
    if existing is not None:
        if commit:
            await db.commit()
        return existing
    return await enqueue_job(
        db, type=type, photo_id=photo_id, payload=payload, commit=commit
    )


async def _update_job_progress(db: AsyncSession, job_id: str | None, stage: str, percent: int) -> None:
    """Met à jour la progression d'un job de rendu."""
    if not job_id:
        return
    job = await db.get(PhotoJob, job_id)
    if job:
        job.payload_json = {
            **(job.payload_json or {}),
            "progress": {"stage": stage, "percent": percent},
        }
        await db.commit()


# ------------------------------------------------------------------ ingest

async def _resolve_place(db: AsyncSession, photo: Photo) -> None:
    """Associe la photo à une cellule GPS (cache en base, pas d'appel par photo)."""
    if photo.gps_latitude is None or photo.gps_longitude is None:
        return
    lat_cell = round(photo.gps_latitude, 2)
    lon_cell = round(photo.gps_longitude, 2)
    # Tolérance ±1e-4 : lat_cell/lon_cell sont des FLOAT MySQL (4 bytes),
    # la valeur stockée n'est jamais strictement égale au double Python
    # (42.53) — une égalité stricte ne retrouverait pas la ligne et
    # l'INSERT suivant échouerait en doublon. 1e-4 couvre l'arrondi
    # float32 (~1e-6) sans jamais rejoindre la cellule voisine (écart
    # 0.01). Portable : fonctionne aussi sur SQLite (tests).
    eps = 1e-4
    result = await db.execute(
        select(PhotoPlace)
        .where(
            PhotoPlace.lat_cell.between(lat_cell - eps, lat_cell + eps),
            PhotoPlace.lon_cell.between(lon_cell - eps, lon_cell + eps),
        )
        .limit(1)
    )
    place = result.scalar_one_or_none()
    if place is None:
        try:
            # Savepoint : la boucle de jobs et les BackgroundTasks HTTP
            # consomment en parallèle — deux photos de même cellule GPS
            # peuvent tenter le même INSERT. La contrainte unique tranche,
            # on réutilise alors la ligne gagnante.
            async with db.begin_nested():
                place = PhotoPlace(
                    lat_cell=lat_cell, lon_cell=lon_cell, label="", source="coords"
                )
                db.add(place)
                await db.flush()
                if get_settings().PHOTO_GEOCODING_ENABLED:
                    # Reverse-geocoding en arrière-plan (1 job global
                    # dédoublonné pour tous les lieux en attente) — jamais
                    # d'appel réseau dans le chemin d'import.
                    await enqueue_job_unique(
                        db, type="place_geocode", photo_id=None, commit=False
                    )
        except IntegrityError:
            # FOR UPDATE (lecture « courante ») : en REPEATABLE READ, un
            # SELECT simple lirait la snapshot de la transaction (elle peut
            # précéder le commit concurrent) et ne verrait pas la ligne
            # gagnante → NoResultFound.
            result = await db.execute(
                select(PhotoPlace)
                .where(
                    PhotoPlace.lat_cell.between(lat_cell - eps, lat_cell + eps),
                    PhotoPlace.lon_cell.between(lon_cell - eps, lon_cell + eps),
                )
                .with_for_update()
                .limit(1)
            )
            place = result.scalar_one()
    photo.place_id = place.id


async def _store_thumbnails(db: AsyncSession, photo: Photo, results: list[dict]) -> None:
    """Remplace les miniatures d'une photo (ré-ingestion, même logique V1)."""
    from app.models.photo import PhotoThumbnail

    existing = await db.execute(
        select(PhotoThumbnail).where(PhotoThumbnail.photo_id == photo.id)
    )
    old_thumbs = existing.scalars().all()
    for row in old_thumbs:
        await db.delete(row)
    if old_thumbs:
        # Flush intermédiaire : SQLA émet les INSERT avant les DELETE pour une
        # même table (pas de dépendance de clé étrangère), ce qui violerait la
        # contrainte UNIQUE (photo_id, size) sur une ré-ingestion.
        await db.flush()
    for item in results:
        db.add(
            PhotoThumbnail(
                photo_id=photo.id,
                size=item["size"],
                # Relatif à la racine des miniatures (avec le dossier photo).
                storage_path=f"{photo.id}/{item['storage_path']}",
                width=item["width"],
                height=item["height"],
                byte_size=item["byte_size"],
            )
        )


async def _generate_thumbnails_safe(
    original_path, thumbs_dir
) -> tuple[list[dict] | None, str | None]:
    """Génération protégée : une miniature impossible (HEIC corrompu,
    ffmpeg absent, codec non supporté, fichier parti…) **ne fait jamais
    échouer l'import** — elle dégrade en (None, raison journalisée)."""
    from app.services.photo.thumbnails import generate_thumbnails, parse_thumbnail_sizes

    try:
        results = await asyncio.to_thread(
            generate_thumbnails,
            original_path,
            thumbs_dir,
            parse_thumbnail_sizes(),
        )
    except Exception as exc:  # noqa: BLE001 - l'import doit survivre
        logger.warning(
            "[PHOTO] miniatures impossibles pour %s: %s", original_path.name, exc
        )
        return None, str(exc)[:300] or type(exc).__name__
    if not results:
        return None, "aucune taille de miniature générée"
    return results, None


async def _ingest(db: AsyncSession, photo: Photo | None, payload: dict) -> None:
    if photo is None:
        raise PhotoJobError("Photo introuvable")

    from app.services.photo.metadata import MetadataError, extract_metadata
    from app.services.photo.scan import is_video_ext

    storage = get_photo_storage()
    # Backend de la photo (colonne), jamais le backend courant : changer la
    # configuration ne doit pas rendre une photo existante inaccessible.
    try:
        original_path = storage.backend_for_photo(photo).original_path(
            photo.storage_path
        )
    except PhotoStorageError as exc:
        raise PhotoJobError(f"Backend de la photo non configuré: {exc}") from exc
    if not original_path.is_file():
        raise PhotoJobError("Fichier original introuvable")

    ext = original_path.suffix.lower()
    thumbs_dir = storage.thumbs_root / str(photo.id)

    if photo.mime_type.startswith("video/") or is_video_ext(ext):
        # Vidéo (import NAS) : frame via ffmpeg si disponible. L'analyse
        # image / visages V1-V2 ne s'exécute jamais sur une vidéo.
        results, thumb_error = await _generate_thumbnails_safe(
            original_path, thumbs_dir
        )
        if results:
            await _store_thumbnails(db, photo, results)
            photo.width = results[0].get("source_width") or photo.width
            photo.height = results[0].get("source_height") or photo.height
            photo.error = None
        else:
            # Une miniature absente ne transforme pas une vidéo valide en
            # import échoué : la vidéo reste servable en original.
            photo.error = f"Vidéo importée, miniature indisponible : {thumb_error}"
        photo.status = "ready"
        photo.analysis_status = "skipped"
        await db.commit()
        return

    data = await asyncio.to_thread(original_path.read_bytes)
    try:
        meta = await asyncio.to_thread(extract_metadata, data)
    except MetadataError as exc:
        # L'extraction des métadonnées a échoué (fichier tronqué/corrompu,
        # codec absent…). On ne fait pas échouer l'ingest : on tente quand
        # même les miniatures (Pillow tolère les images tronquées via
        # LOAD_TRUNCATED_IMAGES) et on marque la photo ready, avec l'erreur
        # renseignée si les miniatures sont aussi impossibles.
        logger.warning(
            "[PHOTO] métadonnées illisibles pour %s (%s): %s",
            photo.id, original_path.name, exc,
        )
        results, thumb_error = await _generate_thumbnails_safe(original_path, thumbs_dir)
        if results:
            await _store_thumbnails(db, photo, results)
            photo.width = results[0].get("source_width") or photo.width
            photo.height = results[0].get("source_height") or photo.height
            photo.status = "ready"
            photo.analysis_status = "skipped"
            photo.error = None
        else:
            photo.status = "ready"
            photo.analysis_status = "skipped"
            photo.error = f"Métadonnées et miniatures indisponibles : {thumb_error}"
        await db.commit()
        return

    photo.width = meta["width"]
    photo.height = meta["height"]
    if meta.get("taken_at"):
        photo.taken_at = meta["taken_at"]
    if meta.get("gps"):
        photo.gps_latitude, photo.gps_longitude = meta["gps"]
    photo.camera_make = meta.get("camera_make") or photo.camera_make
    photo.camera_model = meta.get("camera_model") or photo.camera_model
    photo.exif_json = meta.get("exif") or photo.exif_json
    await _resolve_place(db, photo)

    # Miniatures (HEIC compris via pillow-heif) : un échec ne fait jamais
    # échouer l'import — la photo reste « ready » avec l'erreur renseignée.
    results, thumb_error = await _generate_thumbnails_safe(original_path, thumbs_dir)
    if results:
        await _store_thumbnails(db, photo, results)
        photo.status = "ready"
        photo.error = None
    else:
        photo.status = "ready"
        photo.error = f"Miniatures indisponibles : {thumb_error}"
        # Pas de pipeline d'analyse sans miniature exploitable.
        if photo.analysis_status == "pending":
            photo.analysis_status = "skipped"
    await db.commit()

    if results:
        settings = get_settings()
        analysis_queued = False
        if settings.PHOTO_ANALYSIS_ENABLED and photo.analysis_status == "pending":
            await enqueue_job_unique(db, type="analyze", photo_id=photo.id)
            analysis_queued = True
        elif settings.PHOTO_EMBEDDING_ENABLED:
            # Analyse désactivée : on passe directement à l'indexation vectorielle.
            await enqueue_job_unique(db, type="embedding", photo_id=photo.id)
        if settings.PHOTO_FACE_ENABLED and not analysis_queued:
            # Chaîne INGEST → ANALYZE → FACE_DETECT : si l'analyse est en file,
            # c'est elle qui enchaîne la détection (sinon on l'enfile ici —
            # photo déjà analysée ou analyse désactivée).
            await enqueue_job_unique(db, type="face_detect", photo_id=photo.id)


async def _analyze(db: AsyncSession, photo: Photo | None, payload: dict) -> None:
    if photo is None:
        raise PhotoJobError("Photo introuvable")
    from app.services.photo.analysis import run_analysis

    analysis = await run_analysis(db, photo)
    if analysis.status == "failed":
        # L'erreur est consignée dans photo_analyses ; on lève ici pour que
        # le mécanisme de retry (backoff, max_attempts) s'applique.
        raise PhotoJobError(analysis.error or "Analyse échouée")

    settings = get_settings()
    if settings.PHOTO_FACE_ENABLED:
        # Chaîne ANALYZE → FACE_DETECT (dédoublement : un job déjà en file
        # est réutilisé, jamais deux détections simultanées pour la photo).
        await enqueue_job_unique(db, type="face_detect", photo_id=photo.id)
    if settings.PHOTO_EMBEDDING_ENABLED:
        await enqueue_job_unique(db, type="embedding", photo_id=photo.id)


async def _embedding(db: AsyncSession, photo: Photo | None, payload: dict) -> None:
    if photo is None:
        raise PhotoJobError("Photo introuvable")
    from app.services.photo.embeddings import run_embedding

    await run_embedding(db, photo, force=bool((payload or {}).get("force")))


async def _face_detect(db: AsyncSession, photo: Photo | None, payload: dict) -> None:
    """Détection de visages : miniature uniquement, original intact."""
    if photo is None:
        raise PhotoJobError("Photo introuvable")
    if not get_settings().PHOTO_FACE_ENABLED:
        # Désactivé entre-temps : rien à faire, le job se termine proprement.
        return
    from app.services.photo.face_detection import run_face_detection
    from app.services.photo.face_grouping import cleanup_empty_auto_people

    force = bool((payload or {}).get("force"))
    state = await run_face_detection(db, photo, force=force)
    if state.status == "failed":
        # Erreur consignée (kind="faces") ; on lève pour le retry.
        raise PhotoJobError(state.error or "Détection de visages échouée")

    # Une ré-detection a pu vider d'anciens groupes anonymes : nettoyage.
    await cleanup_empty_auto_people(db, photo.owner_id)
    await db.commit()

    face_count = state.result_json.get("faces", 0) if state.result_json else 0
    if face_count and get_settings().PHOTO_FACE_GROUPING_ENABLED:
        await enqueue_job_unique(db, type="face_embedding", photo_id=photo.id)


async def _face_embedding(db: AsyncSession, photo: Photo | None, payload: dict) -> None:
    """Indexation des visages : affectation des visages non groupés.

    Les embeddings sont produits par le détecteur au moment de la
    détection (protocol ``FaceDetectionProvider``) ; cette étape vérifie
    qu'il reste des visages non affectés pour ce propriétaire puis lance
    le regroupement (centroïdes, groupes anonymes).
    """
    if photo is None:
        raise PhotoJobError("Photo introuvable")
    settings = get_settings()
    if not settings.PHOTO_FACE_ENABLED or not settings.PHOTO_FACE_GROUPING_ENABLED:
        return
    from sqlalchemy import exists

    from app.services.photo.face_grouping import group_owner_faces

    has_unassigned = (
        await db.execute(
            select(Photo.id)
            .where(
                Photo.id == photo.id,
                exists().where(
                    PhotoFace.photo_id == Photo.id,
                    PhotoFace.person_id.is_(None),
                    PhotoFace.embedding_json.is_not(None),
                ),
            )
            .limit(1)
        )
    ).first()
    if has_unassigned is None:
        # Rien à regrouper : évite un O(n·k) complet à chaque photo.
        return
    await group_owner_faces(db, photo.owner_id)


async def _scan_import(db: AsyncSession, photo: Photo | None, payload: dict) -> None:
    """Scan/import d'un répertoire de stockage (V3) — job global (photo_id
    nul), propriétaire porté par le payload. Un état non ``available`` est
    un échec (retries + ``failed``) : **aucune suppression** n'a eu lieu."""
    if photo is not None:
        raise PhotoJobError("scan_import ne porte pas de photo")
    from app.services.photo.scan import run_scan

    payload = payload or {}
    result = await run_scan(
        db,
        owner_id=payload.get("owner_id"),
        backend=payload.get("backend"),
        mark_missing=bool(payload.get("mark_missing", True)),
    )
    if result["state"] != "available":
        detail = result.get("detail") or ""
        raise PhotoJobError(f"Scan interrompu ({result['state']}): {detail}")


async def _place_geocode(db: AsyncSession, photo: Photo | None, payload: dict) -> None:
    """Reverse-geocoding des lieux en attente (job global, opt-in).

    Traite un lot de ``PHOTO_GEOCODING_BATCH`` lieux (cadence ~1 req/s
    imposée par Nominatim), puis se remet en file si d'autres lieux restent
    (lieux créés pendant l'exécution ou dépassement du lot). Un usage
    ``place_geocode`` ne porte pas de photo.
    """
    if photo is not None:
        raise PhotoJobError("place_geocode ne porte pas de photo")
    settings = get_settings()
    if not settings.PHOTO_GEOCODING_ENABLED:
        # Désactivé entre-temps : rien à faire, le job se termine proprement.
        return
    from app.services.photo.geocoding import GeocodeError, resolve_pending_places

    try:
        resolved, remaining = await resolve_pending_places(
            db, limit=settings.PHOTO_GEOCODING_BATCH
        )
    except GeocodeError as exc:
        # Erreur réseau/API : levee pour que le retry (backoff,
        # max_attempts) s'applique ; les lieux déjà résolus sont commités.
        raise PhotoJobError(f"Geocodage inverse échoué: {exc}") from exc
    if remaining:
        # Job « plain » (pas unique) : le job courant est encore 'running',
        # le dédoublonnage unique le réutiliserait et rien ne repartirait.
        await enqueue_job(db, type="place_geocode", photo_id=None, commit=False)
    if resolved:
        logger.info(
            "[PHOTO-GEOCOD] %s lieu(x) résolu(s), %s restant(s)", resolved, remaining
        )


async def _studio_render(db: AsyncSession, photo: Photo | None, payload: dict) -> None:
    from app.services.studio_render import StudioRenderService

    user_id = payload.get("user_id") or (photo.owner_id if photo else None)
    user = await db.get(User, user_id) if user_id else None
    if user is None:
        raise PhotoJobError("Utilisateur introuvable")

    job_id = payload.get("job_id")
    job = await db.get(PhotoJob, job_id) if job_id else None
    if job is not None and job.status == "cancelled":
        return

    service = StudioRenderService(db, user)

    # Rendu vidéo musical compagnon d'une publication sportive (image + audio intégré)
    # Rendu vid?o compagnon (sport) ou montage cin?matique (m?me moteur, config design.montage).
    kind = payload.get("kind")
    if kind in ("sport_companion_video", "cinematic_montage"):
        publication_id = payload.get("publication_id")
        if not publication_id:
            raise PhotoJobError("publication_id requis pour le rendu compagnon")
        duration = float(payload.get("duration") or 12.0)
        force = bool(payload.get("force"))
        await service.render_sport_companion_video(
            publication_id=int(publication_id),
            job_id=str(job_id) if job_id else None,
            duration=duration,
            force=force,
        )
        return

    # Rendu d'une slide Story Studio (format 9:16)
    if payload.get("kind") == "story_slide":
        draft_id = payload.get("draft_id")
        slide_index = payload.get("slide_index")
        if draft_id is None or slide_index is None:
            raise PhotoJobError("draft_id et slide_index requis pour le rendu Story")
        design = payload.get("design")
        if not design:
            raise PhotoJobError("Design introuvable")
        design["format"] = {"width": 1080, "height": 1920, "type": "story_916", "platform": "instagram"}

        # Mettre à jour le job avec la progression
        await _update_job_progress(db, job_id, "video", 10)

        final_path, plan = await service.render(
            design=design,
            job_id=job_id,
            publication_id=draft_id,
        )

        # Mettre à jour le StoryDraft avec le chemin de rendu
        from app.models.sport import StoryDraft
        draft = await db.get(StoryDraft, draft_id)
        if draft:
            render_jobs = list(draft.render_jobs or [])
            for j in render_jobs:
                if j.get("job_id") == job_id:
                    j["status"] = "done"
                    j["output_path"] = str(final_path)
                    j["updated_at"] = datetime.now(UTC).replace(tzinfo=None).isoformat()
                    break
            draft.render_jobs = render_jobs
            # Vérifier si tous les jobs sont terminés
            if all(j.get("status") == "done" for j in render_jobs):
                draft.status = "awaiting_validation"
            elif any(j.get("status") == "failed" for j in render_jobs):
                draft.status = "failed"
                draft.error_message = "Échec du rendu d'une ou plusieurs slides"
            await db.commit()

        return

    design = payload.get("design")
    if not design:
        raise PhotoJobError("Design introuvable")

    await service.render(
        design=design,
        job_id=job_id,
        publication_id=payload.get("publication_id"),
    )


async def _community_publish(db: AsyncSession, photo: Photo | None, payload: dict) -> None:
    """Publication Community Manager hors requête HTTP (rendu + Meta)."""
    from app.services.community_manager.studio import CommunityManagerStudioService
    from app.schemas.sport import PublicationPublishRequest

    user = await db.get(User, payload.get("user_id"))
    if user is None:
        raise PhotoJobError("Utilisateur introuvable")
    service = CommunityManagerStudioService(db, user)

    kind = payload.get("kind")

    # Publication d'une slide Story Studio individuelle
    if kind == "story_slide_publish":
        from app.services.sport_instagram_publish import MetaPublishService
        from app.services.sport_media_publish import MediaPublishService

        draft_id = payload.get("draft_id")
        slide_index = payload.get("slide_index")
        photo_id = payload.get("photo_id")
        if draft_id is None or slide_index is None or photo_id is None:
            raise PhotoJobError("draft_id, slide_index et photo_id requis pour la publication Story")

        draft = await db.get(StoryDraft, draft_id)
        if not draft:
            raise PhotoJobError("Brouillon Story introuvable")
        slides = draft.slides or []
        if slide_index < 0 or slide_index >= len(slides):
            raise PhotoJobError("Index de slide Story invalide")
        if int(slides[slide_index].get("published_photo_id") or 0) != int(photo_id):
            raise PhotoJobError("Le visuel de cette slide ne correspond plus au brouillon")

        # Une slide peut être publiée sur Instagram, Facebook, ou les deux.
        # Les jobs créés avant cette évolution n'ont pas de plateforme : défaut Instagram.
        platform = payload.get("platform") or "instagram"
        if platform not in ("instagram", "facebook"):
            raise PhotoJobError(f"Plateforme Story inconnue: {platform}")
        expected_platforms = [
            value for value in (payload.get("expected_platforms") or [platform])
            if value in ("instagram", "facebook")
        ] or [platform]

        # Musique Instagram :Meta n'accepte aucun paramètre audio sur une Story.
        # On publie donc une Story VIDÉO dont la bande-son est intégrée au MP4.
        from app.services.community_manager.story_music import (
            cleanup_story_video_media,
            import_story_video_media,
            render_story_music_video,
            resolve_story_audio,
            selected_track,
        )

        music_track = selected_track(payload.get("audio_configuration")) if platform == "instagram" else None
        video_photo_id = None
        temp_dir = None
        music_info = None
        audio = None
        render_info = None

        async def _cleanup_video() -> None:
            nonlocal video_photo_id
            if video_photo_id is not None:
                await cleanup_story_video_media(db, user, video_photo_id)
                video_photo_id = None

        try:
            meta_service = MetaPublishService(db)
            media_service = MediaPublishService(db)
            if music_track:
                from app.services.photo.service import PhotoService

                image_path, _filename, _mime = await PhotoService(db, user).resolve_file(
                    int(photo_id), "original"
                )
                image_path = Path(str(image_path))
                if not image_path.is_file():
                    raise PhotoJobError("Visuel Story introuvable pour le rendu musical")
                audio = await resolve_story_audio(db, music_track)
                temp_dir = Path(tempfile.mkdtemp(prefix="forgeai-story-music-"))
                video_path = temp_dir / "story.mp4"
                try:
                    requested_seconds = float(music_track.get("duration_in_ms") or 0) / 1000.0
                except (TypeError, ValueError):
                    requested_seconds = 0.0
                try:
                    requested_start_seconds = float(
                        music_track.get("start_time_ms")
                        or music_track.get("startMs")
                        or music_track.get("start_seconds")
                        or 0
                    ) / 1000.0
                except (TypeError, ValueError):
                    requested_start_seconds = 0.0
                render_info = await render_story_music_video(
                    image_path,
                    audio.path,
                    video_path,
                    duration_seconds=requested_seconds or None,
                    start_seconds=max(0.0, requested_start_seconds),
                )
                # Média technique : uniquement pour obtenir l'URL publique signée.
                video_photo_id = await import_story_video_media(
                    db, user, video_path, int(draft_id), int(slide_index)
                )
                media_info = await media_service.prepare_media_for_publish(
                    video_photo_id, user.id, size="original"
                )
                if not media_info.is_video:
                    raise PhotoJobError("Le rendu musical Story n'est pas une vidéo MP4")
            else:
                media_info = await media_service.prepare_media_for_publish(
                    int(photo_id), user.id, size="original"
                )
                if media_info.is_video:
                    raise PhotoJobError("Le rendu Story doit être une image JPEG")

            if platform == "facebook":
                connection = await meta_service.resolve_facebook_publish_context()
                if not connection or not connection.facebook_page_id:
                    raise PhotoJobError("Page Facebook non configurée")
                media_id = await meta_service.publish_story_to_facebook_page(
                    connection,
                    media_info.url,
                    mime_type=media_info.mime_type,
                    publication_id=int(draft_id),
                )
                permalink = await meta_service.get_facebook_media_permalink(connection, media_id)
            else:
                connection = await meta_service.resolve_publish_context()
                if not connection or not connection.instagram_business_account_id:
                    raise PhotoJobError("Compte Instagram Business non configuré")
                media_id = await meta_service.publish_story(
                    connection,
                    media_info.url,
                    mime_type=media_info.mime_type,
                    is_video=bool(music_track),
                    publication_id=int(draft_id),
                )
                permalink = await meta_service.get_media_permalink(connection, media_id)

            if music_track:
                music_info = {
                    "audio_id": audio.audio_id,
                    "title": audio.title,
                    "artist": audio.artist,
                    "source": "instagram",
                    "origin": audio.origin,
                    "embedded": True,
                    "codec": "aac",
                    "duration": render_info["duration"],
                    "start_time_ms": int(render_info.get("start_time_ms") or 0),
                }
        except Exception as exc:
            try:
                await _cleanup_video()
            except Exception:  # noqa: BLE001 - le nettoyage ne masque jamais l'erreur d'origine
                logger.warning("[STORY-MUSIC] nettoyage après échec impossible", exc_info=True)
            draft.status = "failed"
            draft.error_message = str(exc)
            await db.commit()
            raise
        finally:
            if temp_dir is not None:
                shutil.rmtree(temp_dir, ignore_errors=True)
        await _cleanup_video()

        publication_results = list(draft.publication_results or [])
        result_item = {
            "slide_index": slide_index,
            "platform": platform,
            "media_id": media_id,
            "permalink": permalink,
            "published_at": datetime.now(UTC).replace(tzinfo=None).isoformat(),
        }
        if music_info:
            result_item["audio"] = music_info
        publication_results.append(result_item)
        draft.publication_results = publication_results
        published_targets = {
            (item.get("slide_index"), item.get("platform"))
            for item in publication_results
            if item.get("platform") in expected_platforms
        }
        required_targets = {
            (index, target)
            for index in range(len(slides))
            for target in expected_platforms
        }
        if required_targets and required_targets <= published_targets:
            draft.status = "published"
            draft.published_at = datetime.now(UTC).replace(tzinfo=None)
            draft.error_message = None

        await db.commit()
        return

    # Publication classique (existante)
    data = PublicationPublishRequest.model_validate(payload.get("data") or {})
    pub_id = int(payload["publication_id"])
    target = (payload.get("target") or "instagram").lower()
    logger.info("[CM-DIAG] community_publish job start job=%s pub=%s user=%s target=%s", payload.get("job_id"), pub_id, payload.get("user_id"), target)
    try:
        if target == "facebook":
            pub = await service.publish_to_facebook_page(pub_id, data)
        elif target == "both":
            pub = await service.publish_to_both(pub_id, data)
        else:
            pub = await service.publish_to_instagram(pub_id, data)
        logger.info("[CM-DIAG] community_publish job ok pub=%s status=%s ig_media=%s fb_media=%s target=%s", pub_id, getattr(pub, "status", None), getattr(pub, "instagram_media_id", None), getattr(pub, "facebook_media_id", None), target)
    except Exception:
        logger.exception("[CM-DIAG] community_publish job failed pub=%s target=%s", pub_id, target)
        raise


HANDLERS: dict[str, JobHandler] = {
    "ingest": _ingest,
    "analyze": _analyze,
    "embedding": _embedding,
    "face_detect": _face_detect,
    "face_embedding": _face_embedding,
    "scan_import": _scan_import,
    "place_geocode": _place_geocode,
    "studio_render": _studio_render,
    "community_publish": _community_publish,
}


async def process_photo_jobs(
    db: AsyncSession, *, limit: int | None = None, types: list[str] | None = None
) -> int:
    """Exécute les jobs en attente. Retourne le nombre de jobs traités."""
    settings = get_settings()
    batch = limit or settings.PHOTO_JOB_BATCH

    query = select(PhotoJob).where(
        PhotoJob.status == "pending",
        PhotoJob.available_at <= func.now(),
    )
    if types:
        query = query.where(PhotoJob.type.in_(types))
    query = query.order_by(PhotoJob.created_at).limit(batch)

    result = await db.execute(query)
    jobs = list(result.scalars().all())
    processed = 0

    # Reprise des jobs orphelins : un 'running' trop ancien vient d'un
    # processus mort en pleine exécution (pas de timeout par job).
    # Un scan_import est exclu : il peut légitimement tourner des heures
    # (parcours complet du stockage) et la reprise le relancerait à côté
    # du scan encore vivant — double exécution et doublons en base. Sa
    # reprise après crash est faite au démarrage (reset_running_jobs).
    stale = await db.execute(
        update(PhotoJob)
        .where(
            PhotoJob.status == "running",
            PhotoJob.started_at < _utcnow() - STALE_RUNNING_AFTER,
            PhotoJob.type != "scan_import",
        )
        # Même tolérance de barrière qu'à la création : available_at porte
        # des micros secondes mais func.now() est tronqué à la seconde.
        .values(status="pending", available_at=_utcnow() - timedelta(seconds=1))
    )
    if stale.rowcount:
        await db.commit()
        logger.warning(
            "[PHOTO-JOBS] %s job(s) 'running' orphelin(s) remis en file",
            stale.rowcount,
        )
        result = await db.execute(query)
        jobs = list(result.scalars().all())

    # Ids lus AVANT la boucle : un handler en échec fait un rollback, qui
    # expire TOUTES les instances de la session — l'accès différé aux
    # attributs des jobs restants lèverait alors MissingGreenlet (lazy
    # load hors greenlet) et casserait tout le batch.
    job_ids = [job.id for job in jobs]

    for job_id in job_ids:
        claim = await db.execute(
            update(PhotoJob)
            .where(PhotoJob.id == job_id, PhotoJob.status == "pending")
            .values(
                status="running",
                attempts=PhotoJob.attempts + 1,
                started_at=_utcnow(),
            )
        )
        if claim.rowcount == 0:
            continue
        # Le claim (status='running' + attempts+1) est commité AVANT
        # l'exécution : sinon un handler qui casse la transaction (flush ou
        # commit en échec) l'annule avec, les tentatives ne sont jamais
        # persistées et le même job est rejoué indéfiniment.
        await db.commit()

        # Rechargement explicite : un rollback précédent du batch a pu
        # expirer l'instance issue de la requête initiale.
        job = await db.get(PhotoJob, job_id, populate_existing=True)
        handler = HANDLERS.get(job.type)
        job_type = job.type
        photo_id = job.photo_id
        payload = job.payload_json or {}
        photo = None
        if photo_id:
            photo = await db.get(Photo, photo_id)
        try:
            if handler is None:
                raise PhotoJobError(f"Type de job inconnu: {job_type}")
            await handler(db, photo, payload)
            if job.status != "cancelled":
                job.status = "done"
                job.finished_at = _utcnow()
                job.error = None
        except Exception as exc:  # noqa: BLE001 - un job en échec ne tue pas la boucle
            # La session peut être en échec (flush/commit annulé) : on repart
            # d'un état propre pour que l'état du job soit bien persisté.
            await db.rollback()
            job = await db.get(PhotoJob, job_id, populate_existing=True) or job
            job.error = f"{type(exc).__name__}: {exc}"
            if job.attempts >= job.max_attempts:
                job.status = "failed"
                job.finished_at = _utcnow()
                if photo is not None and job_type == "ingest":
                    # ``photo`` est expiré après rollback : rechargement explicite.
                    photo = await db.get(Photo, photo_id, populate_existing=True)
                    photo.status = "failed"
                    photo.error = job.error
                logger.warning(
                    "[PHOTO-JOBS] job=%s photo=%s échec définitif: %s",
                    job_type,
                    photo_id,
                    job.error,
                )
            else:
                # Retry avec backoff simple.
                job.status = "pending"
                job.available_at = _utcnow() + timedelta(seconds=30 * job.attempts)
                logger.warning(
                    "[PHOTO-JOBS] job=%s tentative %s/%s: %s",
                    job_type,
                    job.attempts,
                    job.max_attempts,
                    job.error,
                )
        await db.commit()
        processed += 1

    return processed


async def run_pending_jobs_now() -> None:
    """Traite les jobs avec une session dédiée (post-réponse HTTP)."""
    from app.db.session import get_db_context

    try:
        async with get_db_context() as db:
            await process_photo_jobs(db)
    except Exception:  # noqa: BLE001
        logger.exception("[PHOTO-JOBS] exécution immédiate impossible")
