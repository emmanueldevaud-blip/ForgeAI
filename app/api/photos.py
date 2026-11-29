"""API REST du module Photos."""

import logging
import os
import urllib.parse
from pathlib import Path
from typing import List, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_module_enabled, require_permission
from app.core.config import get_settings
from app.models.photo import Photo
from app.models.user import User
from app.schemas.photos import (
    MessageResponse,
    PhotoAlbumCreate,
    PhotoAlbumListParams,
    PhotoAlbumListResponse,
    PhotoAlbumPhotosRequest,
    PhotoAlbumResponse,
    PhotoAlbumUpdate,
    PhotoAnalysisResponse,
    PhotoResponse,
    PhotoDetailResponse,
    PhotoDuplicateListResponse,
    PhotoEditCreate,
    PhotoEditResponse,
    PhotoFaceListResponse,
    PhotoFaceResponse,
    PhotoFaceUpdate,
    PhotoJobResponse,
    PhotoListParams,
    PhotoListResponse,
    PhotoPersonCreate,
    PhotoPersonListResponse,
    PhotoPersonMerge,
    PhotoPersonResponse,
    PhotoPersonUpdate,
    PhotoPlaceListResponse,
    PhotoScanQueuedResponse,
    PhotoScanRunResponse,
    PhotoSearchParams,
    PhotoSimilarItem,
    PhotoSimilarResponse,
    PhotoSouvenirsResponse,
    PhotoStorageStatusResponse,
    PhotoTagCreate,
    PhotoTagListResponse,
    PhotoTagResponse,
    PhotoThumbnailRebuildResponse,
    PhotoTimelineGroup,
    PhotoTimelineResponse,
    PhotoUpdate,
    PhotoUploadResponse,
    StudioRenderCreateRequest,
)
from app.services.audit import get_audit_service
from app.services.photo.edits import (
    PhotoEditError,
    PhotoEditUnavailable,
    create_edit,
    revert_to_original,
)
from app.services.photo.jobs import (
    enqueue_job_unique,
    find_active_job,
    run_pending_jobs_now,
)
from app.services.photo.scan import last_scan_run
from app.services.photo.service import (
    PhotoNotFound,
    PhotoService,
    PhotoServiceError,
)
from app.services.sport_media_publish import MediaPublishService, MediaPublishError
from app.services.photo.storage import PhotoStorageError, get_photo_storage

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/photos",
    tags=["photos"],
    dependencies=[Depends(require_module_enabled("photos"))],
)

# Router public pour les endpoints accessibles sans auth standard (ex: meta_token pour Instagram)
public_router = APIRouter(
    prefix="/photos",
    tags=["photos"],
)


async def _get_auth_for_photo_file(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> tuple[Optional[str], Optional[dict], Optional[User]]:
    """Dependency pour l'endpoint /photos/{id}/file.
    
    Permet l'accès soit par meta_token (publication Instagram, sans auth standard)
    soit par authentification standard (avec header Authorization).
    
    Returns:
        tuple: (meta_token, validation, current_user) - validation is None for standard auth
    """
    # Extraire meta_token des query params
    meta_token = request.query_params.get("meta_token")
    if meta_token:
        # Validation du token Meta
        from app.services.sport_media_publish import MediaPublishService
        media_service = MediaPublishService(db)
        validation = await media_service.validate_media_token(meta_token)
        if not validation:
            raise HTTPException(status_code=403, detail="Token d'acces media invalide ou expire")
        return meta_token, validation, None
    
    # Authentification standard
    from app.api.deps import oauth2_scheme, get_current_user
    from app.services.rbac import RBACService
    
    # Extraire le token Bearer
    token = await oauth2_scheme(request)
    if not token:
        token = request.cookies.get("access_token")
    
    if not token:
        raise HTTPException(status_code=401, detail="Non authentifie")
    
    # Valider le token et récupérer l'utilisateur
    try:
        current_user = await get_current_user(request=request, token=token, db=db)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Non authentifie")
    
    if not current_user.is_active:
        raise HTTPException(status_code=403, detail="Compte désactivé")
    
    # Vérifier la permission photos.view
    rbac = RBACService(db)
    has_perm = await rbac.user_has_permission(current_user, "photos.view")
    if not has_perm:
        raise HTTPException(status_code=403, detail="Permission refusée")
    
    return None, None, current_user


# ================================ Dépendances ================================

async def _service(
    current_user: User = Depends(require_permission("photos.view")),
    db: AsyncSession = Depends(get_db),
) -> PhotoService:
    audit = await get_audit_service(db)
    return PhotoService(db, current_user, audit=audit)


async def _write_service(
    current_user: User = Depends(require_permission("photos.update")),
    db: AsyncSession = Depends(get_db),
) -> PhotoService:
    audit = await get_audit_service(db)
    return PhotoService(db, current_user, audit=audit)


async def _upload_service(
    current_user: User = Depends(require_permission("photos.upload")),
    db: AsyncSession = Depends(get_db),
) -> PhotoService:
    audit = await get_audit_service(db)
    return PhotoService(db, current_user, audit=audit)


async def _delete_service(
    current_user: User = Depends(require_permission("photos.delete")),
    db: AsyncSession = Depends(get_db),
) -> PhotoService:
    audit = await get_audit_service(db)
    return PhotoService(db, current_user, audit=audit)


async def _album_service(
    current_user: User = Depends(require_permission("photos.albums.manage")),
    db: AsyncSession = Depends(get_db),
) -> PhotoService:
    audit = await get_audit_service(db)
    return PhotoService(db, current_user, audit=audit)


async def _people_service(
    current_user: User = Depends(require_permission("photos.people.manage")),
    db: AsyncSession = Depends(get_db),
) -> PhotoService:
    audit = await get_audit_service(db)
    return PhotoService(db, current_user, audit=audit)


async def _edit_service(
    current_user: User = Depends(require_permission("photos.edit")),
    db: AsyncSession = Depends(get_db),
) -> PhotoService:
    audit = await get_audit_service(db)
    return PhotoService(db, current_user, audit=audit)


def _raise_not_found() -> None:
    raise HTTPException(status_code=404, detail="Photo non trouvée")


def _content_disposition(filename: str, *, download: bool) -> str:
    """En-tête sûr : latin-1 obligatoire pour les en-têtes HTTP.

    Sans filtre, un nom non latin-1 (CJK, arabe...) provoquerait une
    UnicodeEncodeError (500) ; sans échappement, un guillemet dans le nom
    casserait les guillemets du paramètre. RFC 6266/5987 : repli ASCII +
    ``filename*`` UTF-8.
    """
    kind = "attachment" if download else "inline"
    fallback = filename.encode("ascii", "ignore").decode("ascii")
    fallback = "".join(c for c in fallback if " " <= c <= "\x7f")
    fallback = fallback.replace('"', "").replace("\\", "").strip()
    if not any(ch.isalnum() for ch in fallback):
        # Nom entièrement non latin-1 : repli sur « photo » + extension.
        suffix = ""
        if "." in fallback:
            suffix = "." + fallback.rsplit(".", 1)[1][:10]
        fallback = f"photo{suffix}"
    encoded = urllib.parse.quote(filename, safe="")
    return f"{kind}; filename=\"{fallback}\"; filename*=UTF-8''{encoded}"


# ================================ Photos ================================

@router.get("", response_model=PhotoListResponse)
async def list_photos(
    params: PhotoListParams = Depends(),
    service: PhotoService = Depends(_service),
):
    items, total, next_cursor = await service.list_photos(params)
    total_pages = max(1, -(-total // params.page_size)) if params.page_size else 1
    return PhotoListResponse(
        items=items,
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
        next_cursor=next_cursor,
    )


@router.get("/search", response_model=PhotoListResponse)
async def search_photos(
    params: PhotoSearchParams = Depends(),
    service: PhotoService = Depends(_service),
):
    list_params = PhotoListParams(
        page=params.page,
        page_size=params.page_size,
        favorite=params.favorite,
        album_id=params.album_id,
        person_id=params.person_id,
        place_id=params.place_id,
        date_from=params.date_from,
        date_to=params.date_to,
        cursor=params.cursor,
    )
    items, total, next_cursor = await service.search_natural(params.q, list_params)
    total_pages = max(1, -(-total // params.page_size)) if params.page_size else 1
    return PhotoListResponse(
        items=items,
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=total_pages,
        next_cursor=next_cursor,
    )


@router.get("/timeline", response_model=PhotoTimelineResponse)
async def photos_timeline(
    params: PhotoListParams = Depends(),
    interval: str = Query("month", pattern="^(month|year)$"),
    q: str | None = Query(None, max_length=500),
    service: PhotoService = Depends(_service),
):
    """Comptages + vignette représentative par mois ou par année.

    Agrégation SQL côté serveur : une seule passe, aucune requête par groupe,
    aucun chargement des photos dans le navigateur.
    """
    groups, total = await service.timeline(params, interval=interval, q=q)
    return PhotoTimelineResponse(
        interval=interval,
        groups=[PhotoTimelineGroup(**g) for g in groups],
        total=total,
    )


@router.get("/souvenirs", response_model=PhotoSouvenirsResponse)
async def photos_souvenirs(
    count: int = Query(6, ge=1, le=24),
    seed: int | None = Query(None),
    service: PhotoService = Depends(_service),
):
    """Souvenirs aléatoires (personnes / lieux / événements) pour le diaporama."""
    stories = await service.build_souvenirs(count=count, seed=seed)
    return PhotoSouvenirsResponse(stories=stories, total=len(stories))


@router.get("/duplicates", response_model=PhotoDuplicateListResponse)
async def list_duplicates(service: PhotoService = Depends(_service)):
    groups = await service.list_duplicates()
    return PhotoDuplicateListResponse(groups=groups, total=len(groups))


@router.post(
    "/upload",
    response_model=PhotoUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_photos(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    backend: Optional[str] = Form(None),
    service: PhotoService = Depends(_upload_service),
):
    settings = get_settings()
    if not settings.PHOTO_ENABLED:
        raise HTTPException(status_code=404, detail="Module Photos désactivé")
    # Seuls les médias techniques (slides Story exportées) peuvent choisir
    # explicitement leur backend : les originaux de la photothèque restent sur
    # le backend configuré (NAS monté en lecture seule en production).
    backend = (backend or "").strip() or None
    if backend and backend != "story_music":
        raise HTTPException(
            status_code=422, detail="Backend d'upload non autorisé"
        )
    try:
        created, errors = await service.upload_files(files, backend=backend)
    except PhotoServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if not created and errors:
        raise HTTPException(status_code=400, detail=errors)
    if created and settings.PHOTO_BACKGROUND_JOBS:
        background_tasks.add_task(run_pending_jobs_now)
    return PhotoUploadResponse(items=created, errors=errors)


# ---------------------------------------------------------------- stockage (V3)

def _require_photos_enabled() -> None:
    if not get_settings().PHOTO_ENABLED:
        raise HTTPException(status_code=404, detail="Module Photos désactivé")


async def _storage_status(db: AsyncSession) -> PhotoStorageStatusResponse:
    """État du stockage courant (vérification réelle, pas de cache) + dernier
    scan persisté."""
    settings = get_settings()
    storage = get_photo_storage()
    backend_name = (settings.PHOTO_STORAGE_BACKEND or "local").strip()
    try:
        status = storage.check(backend_name)
    except PhotoStorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    last = await last_scan_run(db, backend_name)
    return PhotoStorageStatusResponse(
        backend=backend_name,
        path=status.path,
        state=status.state,
        detail=status.detail,
        backends=storage.available_backends(),
        scan_enabled=settings.PHOTO_NAS_SCAN_ENABLED,
        scan_interval_seconds=settings.PHOTO_NAS_SCAN_INTERVAL_SECONDS,
        last_scan=PhotoScanRunResponse.model_validate(last) if last else None,
    )


@router.get("/storage/status", response_model=PhotoStorageStatusResponse)
async def photo_storage_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("photos.view")),
):
    """Statut du stockage d'originaux (backend, chemin, disponibilité,
    dernier scan). Usage interne à l'UI « Stockage »."""
    _require_photos_enabled()
    return await _storage_status(db)


@router.post("/import/scan", response_model=PhotoScanQueuedResponse, status_code=202)
async def photo_import_scan(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("photos.upload")),
):
    """Démarre un scan/import idempotent du répertoire de stockage courant.

    Jamais bloquant : le travail est enfilé en job ``scan_import`` ; aucun
    fichier n'est modifié ou supprimé. Un stockage ``unavailable`` refuse le
    scan avant tout traitement (409)."""
    _require_photos_enabled()
    settings = get_settings()
    storage = get_photo_storage()
    backend_name = (settings.PHOTO_STORAGE_BACKEND or "local").strip()
    try:
        status = storage.check(backend_name)
    except PhotoStorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if status.state != "available":
        raise HTTPException(
            status_code=409,
            detail=f"Stockage {backend_name} indisponible ({status.state}) : {status.detail}",
        )

    existing = await find_active_job(db, type="scan_import", photo_id=None)
    if existing is not None:
        return PhotoScanQueuedResponse(
            queued=False,
            job_id=existing.id,
            message="Un scan est déjà en file",
        )

    job = await enqueue_job_unique(
        db,
        type="scan_import",
        photo_id=None,
        payload={"owner_id": current_user.id, "backend": backend_name},
    )
    if settings.PHOTO_BACKGROUND_JOBS:
        background_tasks.add_task(run_pending_jobs_now)
    return PhotoScanQueuedResponse(
        queued=True,
        job_id=job.id,
        message=f"Scan {backend_name} mis en file",
    )


@router.post(
    "/thumbnails/rebuild",
    response_model=PhotoThumbnailRebuildResponse,
    status_code=202,
)
async def photo_thumbnails_rebuild(
    background_tasks: BackgroundTasks,
    limit: int = Query(200, ge=1, le=2000),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("photos.analyze")),
):
    """Remet en file la génération des miniatures **manquantes**.

    Cible uniquement les photos non supprimées sans aucune ligne de
    miniature (imports antérieurs à V3.1 : HEIC/vidéo sans codec).
    Asynchrone (jobs ``ingest`` dédoublonnés), progressive (``limit``),
    les miniatures déjà présentes ne sont pas touchées. Jamais d'accès à
    un original (NAS inclus)."""
    _require_photos_enabled()
    from sqlalchemy import exists, select

    from app.models.photo import Photo, PhotoThumbnail

    stmt = (
        select(Photo.id)
        .where(Photo.is_deleted.is_(False))
        .where(~exists().where(PhotoThumbnail.photo_id == Photo.id))
        .order_by(Photo.id)
        .limit(limit)
    )
    photo_ids = (await db.execute(stmt)).scalars().all()

    settings = get_settings()
    queued = 0
    for photo_id in photo_ids:
        await enqueue_job_unique(
            db, type="ingest", photo_id=photo_id, commit=False
        )
        queued += 1
    await db.commit()
    if queued and settings.PHOTO_BACKGROUND_JOBS:
        background_tasks.add_task(run_pending_jobs_now)
    return PhotoThumbnailRebuildResponse(
        queued=queued,
        message=(
            f"{queued} photo(s) sans miniature remise(s) en traitement"
            if queued
            else "Aucune photo sans miniature"
        ),
    )


@router.get("/albums", response_model=PhotoAlbumListResponse)
async def list_albums(
    params: PhotoAlbumListParams = Depends(),
    service: PhotoService = Depends(_service),
):
    rows, total = await service.list_albums(params)
    return PhotoAlbumListResponse(
        items=[
            PhotoAlbumResponse(
                id=album.id,
                owner_id=album.owner_id,
                name=album.name,
                description=album.description,
                cover_photo_id=album.cover_photo_id,
                photo_count=count,
                created_at=album.created_at,
                updated_at=album.updated_at,
            )
            for album, count in rows
        ],
        total=total,
        page=params.page,
        page_size=params.page_size,
        total_pages=max(1, -(-total // params.page_size)),
    )


@router.post(
    "/albums", response_model=PhotoAlbumResponse, status_code=status.HTTP_201_CREATED
)
async def create_album(
    data: PhotoAlbumCreate,
    service: PhotoService = Depends(_album_service),
):
    album = await service.create_album(data.model_dump())
    return PhotoAlbumResponse(
        id=album.id,
        owner_id=album.owner_id,
        name=album.name,
        description=album.description,
        cover_photo_id=album.cover_photo_id,
        photo_count=0,
        created_at=album.created_at,
        updated_at=album.updated_at,
    )


@router.get("/albums/{album_id}", response_model=PhotoAlbumResponse)
async def get_album(album_id: int, service: PhotoService = Depends(_service)):
    try:
        album, count = await service.get_album(album_id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Album introuvable") from None
    return PhotoAlbumResponse(
        id=album.id,
        owner_id=album.owner_id,
        name=album.name,
        description=album.description,
        cover_photo_id=album.cover_photo_id,
        photo_count=count,
        created_at=album.created_at,
        updated_at=album.updated_at,
    )


@router.patch("/albums/{album_id}", response_model=PhotoAlbumResponse)
async def update_album(
    album_id: int,
    data: PhotoAlbumUpdate,
    service: PhotoService = Depends(_album_service),
):
    try:
        album = await service.update_album(album_id, data.model_dump(exclude_unset=True))
        _, count = await service.get_album(album_id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Album introuvable") from None
    return PhotoAlbumResponse(
        id=album.id,
        owner_id=album.owner_id,
        name=album.name,
        description=album.description,
        cover_photo_id=album.cover_photo_id,
        photo_count=count,
        created_at=album.created_at,
        updated_at=album.updated_at,
    )


@router.delete("/albums/{album_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_album(
    album_id: int,
    service: PhotoService = Depends(_album_service),
):
    try:
        await service.delete_album(album_id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Album introuvable") from None


@router.post("/albums/{album_id}/photos", response_model=MessageResponse)
async def add_album_photos(
    album_id: int,
    data: PhotoAlbumPhotosRequest,
    service: PhotoService = Depends(_album_service),
):
    try:
        added = await service.add_album_photos(album_id, data.photo_ids)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Album introuvable") from None
    return MessageResponse(message=f"{added} photo(s) ajoutée(s)")


@router.delete(
    "/albums/{album_id}/photos/{photo_id}",
    response_model=MessageResponse,
)
async def remove_album_photo(
    album_id: int,
    photo_id: int,
    service: PhotoService = Depends(_album_service),
):
    try:
        removed = await service.remove_album_photo(album_id, photo_id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Album introuvable") from None
    if not removed:
        raise HTTPException(status_code=404, detail="Photo absente de l'album")
    return MessageResponse(message="Photo retirée de l'album")


# ================================ Personnes / visages ================================

def _person_response(
    person, face_count: int = 0, photo_count: int = 0
) -> PhotoPersonResponse:
    return PhotoPersonResponse(
        id=person.id,
        owner_id=person.owner_id,
        name=person.name,
        cover_face_id=person.cover_face_id,
        face_count=face_count,
        photo_count=photo_count,
        created_at=person.created_at,
    )


@router.get("/people", response_model=PhotoPersonListResponse)
async def list_people(service: PhotoService = Depends(_service)):
    rows = await service.list_people()
    return PhotoPersonListResponse(
        items=[
            _person_response(person, face_count, photo_count)
            for person, face_count, photo_count in rows
        ],
        total=len(rows),
    )


@router.post(
    "/people", response_model=PhotoPersonResponse, status_code=status.HTTP_201_CREATED
)
async def create_person(
    data: PhotoPersonCreate,
    service: PhotoService = Depends(_people_service),
):
    person = await service.create_person(data.name)
    return _person_response(person)


@router.get("/people/{person_id}", response_model=PhotoPersonResponse)
async def get_person(person_id: int, service: PhotoService = Depends(_service)):
    try:
        person = await service.get_person(person_id)
        face_count, photo_count = await service.get_person_counts(person.id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Personne introuvable") from None
    return _person_response(person, face_count, photo_count)


@router.get("/people/{person_id}/faces", response_model=PhotoFaceListResponse)
async def list_person_faces(person_id: int, service: PhotoService = Depends(_service)):
    """Visages du groupe (cadrages) — pour la fiche personne."""
    try:
        faces = await service.list_person_faces(person_id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Personne introuvable") from None
    return PhotoFaceListResponse(items=faces, total=len(faces))


@router.post(
    "/people/{person_id}/merge",
    response_model=PhotoPersonResponse,
)
async def merge_people(
    person_id: int,
    data: PhotoPersonMerge,
    service: PhotoService = Depends(_people_service),
):
    """Fusion de personnes.

    La route porte la **cible** (celle qui survit) ; le corps porte la
    **source** (absorbée : ses visages rejoignent la cible).
    """
    try:
        person = await service.merge_people(person_id, data.person_id)
        face_count, photo_count = await service.get_person_counts(person.id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Personne introuvable") from None
    except PhotoServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None
    return _person_response(person, face_count, photo_count)


@router.patch("/people/{person_id}", response_model=PhotoPersonResponse)
async def update_person(
    person_id: int,
    data: PhotoPersonUpdate,
    service: PhotoService = Depends(_people_service),
):
    payload = data.model_dump(exclude_unset=True)
    if not payload:
        raise HTTPException(status_code=400, detail="Nom ou couverture requis")
    try:
        person = await service.get_person(person_id)
        if "name" in payload:
            if not payload["name"]:
                raise HTTPException(status_code=400, detail="Nom requis")
            person = await service.update_person(person_id, payload["name"])
        if "cover_face_id" in payload:
            person = await service.set_person_cover(
                person_id, payload["cover_face_id"]
            )
        face_count, photo_count = await service.get_person_counts(person.id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Personne introuvable") from None
    except PhotoServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None
    return _person_response(person, face_count, photo_count)


@router.delete("/people/{person_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_person(
    person_id: int,
    service: PhotoService = Depends(_people_service),
):
    try:
        await service.delete_person(person_id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Personne introuvable") from None


@router.patch("/faces/{face_id}", response_model=PhotoFaceResponse)
async def assign_face(
    face_id: int,
    data: PhotoFaceUpdate,
    service: PhotoService = Depends(_people_service),
):
    try:
        face = await service.assign_face(face_id, data.person_id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Visage ou personne introuvable") from None
    return face


@router.post("/faces/{face_id}/unassign", response_model=PhotoFaceResponse)
async def unassign_face(
    face_id: int,
    service: PhotoService = Depends(_people_service),
):
    """Sépare un visage de son groupe (le visage n'est pas supprimé)."""
    try:
        face = await service.unassign_face(face_id)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Visage introuvable") from None
    return face


@router.get("/faces/{face_id}/crop")
async def get_face_crop(
    face_id: int,
    size: str = Query("small", max_length=20),
    service: PhotoService = Depends(_service),
):
    """Recadrage JPEG d'un visage (miniature, privé, jamais d'original modifié)."""
    try:
        content = await service.resolve_face_crop(face_id, size)
    except PhotoNotFound:
        raise HTTPException(status_code=404, detail="Visage introuvable") from None
    except PhotoServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None
    return Response(
        content=content,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=86400"},
    )


# ================================ Tags / lieux / jobs ================================

@router.get("/tags", response_model=PhotoTagListResponse)
async def list_tags(service: PhotoService = Depends(_service)):
    rows = await service.list_tags()
    return PhotoTagListResponse(
        items=[
            PhotoTagResponse(
                id=tag.id,
                name=tag.name,
                slug=tag.slug,
                category=tag.category,
                photo_count=count,
            )
            for tag, count in rows
        ],
        total=len(rows),
    )


@router.get("/places", response_model=PhotoPlaceListResponse)
async def list_places(service: PhotoService = Depends(_service)):
    rows = await service.list_places()
    from app.schemas.photos import PhotoPlaceResponse

    return PhotoPlaceListResponse(
        items=[
            PhotoPlaceResponse(
                id=place.id,
                label=place.label,
                country=place.country,
                lat_cell=place.lat_cell,
                lon_cell=place.lon_cell,
                photo_count=count,
                representative_photo_id=rep_id,
            )
            for place, count, rep_id in rows
        ],
        total=len(rows),
    )


@router.post("/places/geocode", response_model=PhotoScanQueuedResponse, status_code=202)
async def photo_places_geocode(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("photos.update")),
):
    """Met en file la résolution (reverse-geocoding) des lieux sans label.

    Opt-in (``PHOTO_GEOCODING_ENABLED``) : appelle Nominatim en
    arrière-plan (job ``place_geocode``, cadence 1 req/s), résultat caché
    en base — un seul appel par cellule GPS, jamais pendant l'import.
    Idempotent : un job déjà en cours est réutilisé."""
    settings = get_settings()
    if not settings.PHOTO_GEOCODING_ENABLED:
        raise HTTPException(
            status_code=409,
            detail="Géocodage inverse désactivé (PHOTO_GEOCODING_ENABLED)",
        )

    from app.services.photo.geocoding import count_pending_places

    pending = await count_pending_places(db)
    if pending == 0:
        return PhotoScanQueuedResponse(
            queued=False, job_id=None, message="Aucun lieu à résoudre"
        )

    existing = await find_active_job(db, type="place_geocode", photo_id=None)
    if existing is not None:
        return PhotoScanQueuedResponse(
            queued=False,
            job_id=str(existing.id),
            message="Résolution des lieux déjà en cours",
        )

    job = await enqueue_job_unique(db, type="place_geocode", photo_id=None)
    if settings.PHOTO_BACKGROUND_JOBS:
        background_tasks.add_task(run_pending_jobs_now)
    return PhotoScanQueuedResponse(
        queued=True,
        job_id=str(job.id),
        message=f"{pending} lieu(x) à résoudre",
    )


@router.get("/jobs", response_model=List[PhotoJobResponse])
async def list_jobs(service: PhotoService = Depends(_service)):
    return await service.list_jobs()


@router.post("/jobs/studio-render", response_model=PhotoJobResponse)
async def create_studio_render_job(
    body: StudioRenderCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("photos.edit")),
    background_tasks: BackgroundTasks = BackgroundTasks(),
) -> PhotoJobResponse:
    from app.services.studio_render import StudioRenderError, StudioRenderService

    service = StudioRenderService(db, current_user)
    try:
        job = await service.create_render_job(body.publication_id)
    except StudioRenderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    if get_settings().PHOTO_BACKGROUND_JOBS:
        background_tasks.add_task(run_pending_jobs_now)
    return PhotoJobResponse.model_validate(job)


@router.post("/jobs/{job_id}/cancel", response_model=PhotoJobResponse)
async def cancel_studio_render_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("photos.edit")),
) -> PhotoJobResponse:
    from app.services.studio_render import StudioRenderError, StudioRenderService

    service = StudioRenderService(db, current_user)
    try:
        job = await service.cancel_render_job(job_id)
    except StudioRenderError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    return PhotoJobResponse.model_validate(job)


@router.get("/jobs/{job_id}", response_model=PhotoJobResponse)
async def get_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("photos.view")),
) -> PhotoJobResponse:
    from app.services.studio_render import StudioRenderService

    service = StudioRenderService(db, current_user)
    try:
        return await service.get_render_job(job_id)
    except Exception as exc:  # noqa: BLE001 - traduction API minimale
        from app.services.studio_render import StudioRenderError

        if isinstance(exc, StudioRenderError):
            raise HTTPException(status_code=404, detail=str(exc)) from None
        raise


@router.get("/jobs/{job_id}/file")
async def get_job_render_file(
    job_id: str,
    download: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("photos.view")),
):
    from app.services.studio_render import StudioRenderError, StudioRenderService

    service = StudioRenderService(db, current_user)
    try:
        path = await service.get_final_render(job_id)
    except StudioRenderError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="Rendu final indisponible")
    filename = f"studio-render-{job_id}.mp4"
    headers = {
        "Cache-Control": "private, max-age=3600",
        "Content-Disposition": _content_disposition(filename, download=download),
    }
    return FileResponse(path, media_type="video/mp4", headers=headers)


# ================================ Sous-ressources photo ================================

@router.get("/{photo_id}", response_model=PhotoDetailResponse)
async def get_photo(photo_id: int, service: PhotoService = Depends(_service)):
    try:
        detail = await service.get_photo_detail(photo_id)
    except PhotoNotFound:
        _raise_not_found()
    photo = detail["photo"]
    return PhotoDetailResponse(
        id=photo.id,
        owner_id=photo.owner_id,
        title=photo.title,
        original_filename=photo.original_filename,
        mime_type=photo.mime_type,
        byte_size=photo.byte_size,
        width=photo.width,
        height=photo.height,
        taken_at=photo.taken_at,
        imported_at=photo.imported_at,
        is_favorite=photo.is_favorite,
        status=photo.status,
        analysis_status=photo.analysis_status,
        gps_latitude=photo.gps_latitude,
        gps_longitude=photo.gps_longitude,
        camera_make=photo.camera_make,
        camera_model=photo.camera_model,
        is_deleted=photo.is_deleted,
        exif_json=photo.exif_json,
        place=photo.place,
        tags=detail["tags"],
        album_ids=detail["album_ids"],
        edits=detail["edits"],
        face_count=detail["face_count"],
        analysis_status_detail=photo.analysis_status,
    )


@router.patch("/{photo_id}", response_model=PhotoResponse)
async def update_photo(
    photo_id: int,
    data: PhotoUpdate,
    service: PhotoService = Depends(_write_service),
):
    try:
        return await service.update_photo(photo_id, data.model_dump(exclude_unset=True))
    except PhotoNotFound:
        _raise_not_found()


@router.delete("/trash", response_model=int)
async def empty_trash(service: PhotoService = Depends(_delete_service)):
    """Vide la corbeille : suppression définitive de toutes les photos supprimées.

    - Original : effacé si stockage 'local' ; NAS conservé (règle V3)
    - Miniatures + versions : effacées
    - Base : suppression en cascade (visages, tags, analyses, jobs, albums)
    Retourne le nombre de photos purgées.
    """
    return await service.empty_trash()


@router.delete("/trash/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_photo_permanently(
    photo_id: int,
    service: PhotoService = Depends(_delete_service),
):
    """Suppression définitive d'une photo de la corbeille (original + miniatures + versions)."""
    try:
        await service.delete_permanently(photo_id)
    except PhotoNotFound:
        _raise_not_found()


@router.post("/{photo_id}/restore", response_model=PhotoResponse)
async def restore_photo(
    photo_id: int,
    service: PhotoService = Depends(_write_service),
):
    try:
        return await service.restore_photo(photo_id)
    except PhotoNotFound:
        _raise_not_found()


@router.delete("/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_photo(
    photo_id: int,
    service: PhotoService = Depends(_delete_service),
):
    try:
        await service.delete_photo(photo_id)
    except PhotoNotFound:
        _raise_not_found()


@public_router.get("/{photo_id}/file")
async def get_photo_file(
    photo_id: int,
    size: str = Query("small", max_length=20),
    download: bool = Query(False),
    *,
    auth: tuple[Optional[str], Optional[dict], Optional[User]] = Depends(_get_auth_for_photo_file),
    db: AsyncSession = Depends(get_db),
    background_tasks: BackgroundTasks,
):
    """Recupere le fichier d'une photo.
    
    Si un meta_token est fourni (publication Instagram), valide le jeton
    et convertit les HEIC/HEIF en JPEG a la volee pour Meta.
    Sinon, requiert une authentification standard.
    """
    import uuid
    correlation_id = str(uuid.uuid4())[:8]
    logger = logging.getLogger(__name__)
    
    meta_token, validation, current_user = auth
    
    logger.info("get_photo_file: correlation_id=%s, photo_id=%s, meta_token_present=%s, current_user=%s", correlation_id, photo_id, meta_token is not None, current_user.id if current_user else None)
    
    if meta_token:
        if not validation:
            logger.warning("get_photo_file: correlation_id=%s, token validation FAILED", correlation_id)
            raise HTTPException(status_code=403, detail="Token d'acces media invalide ou expire")
        if validation["photo_id"] != photo_id:
            logger.warning("get_photo_file: correlation_id=%s, token photo_id MISMATCH: token=%s, request=%s", correlation_id, validation["photo_id"], photo_id)
            raise HTTPException(status_code=403, detail="Token invalide pour cette photo")
        logger.info("get_photo_file: correlation_id=%s, token validation SUCCESS: photo_id=%s, user_id=%s", correlation_id, validation["photo_id"], validation["user_id"])
        # Token already consumed by dependency, just commit
        await db.commit()
        use_public_resolver = True
    else:
        # Standard authentication - current_user is already validated by require_permission
        use_public_resolver = False
    
    # Get photo service for file resolution
    from app.services.photo.service import PhotoService
    from app.services.audit import get_audit_service
    
    audit = await get_audit_service(db)
    service = PhotoService(db, current_user=current_user, audit=audit)

    try:
        if use_public_resolver:
            # Use public resolver for Meta token access (no ownership check)
            path, filename, media_type = await service.resolve_file_public(photo_id, size)
        else:
            path, filename, media_type = await service.resolve_file(photo_id, size)
        logger.info("get_photo_file: correlation_id=%s, file resolved: path_exists=%s, filename=%s, media_type=%s", correlation_id, os.path.exists(path) if path else False, filename, media_type)
    except PhotoNotFound:
        logger.error("get_photo_file: correlation_id=%s, PhotoNotFound", correlation_id)
        _raise_not_found()
    except PhotoServiceError as exc:
        logger.error("get_photo_file: correlation_id=%s, PhotoServiceError: %s", correlation_id, exc.message)
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None

    # Si un token Meta est fourni et que le fichier est HEIC/HEIF,
    # convertir en JPEG a la volee pour Instagram (Meta n'accepte pas le HEIC)
    converted_path: Optional[Path] = None
    if meta_token and validation:
        result = await db.execute(select(Photo).where(Photo.id == photo_id))
        photo = result.scalar_one_or_none()
        if photo and photo.mime_type.lower() in ("image/heic", "image/heif"):
            logger.info("get_photo_file: correlation_id=%s, HEIC/HEIF detected, converting to JPEG", correlation_id)
            media_service = MediaPublishService(db)
            try:
                converted_path = await media_service.convert_heic_to_jpeg_if_needed(path)
                if converted_path != path:
                    media_type = "image/jpeg"
                    filename = f"{photo_id}.jpg"
                    background_tasks.add_task(lambda p=converted_path: p.unlink(missing_ok=True))
                    logger.info(
                        "Meta media conversion: photo_id=%s, heic->jpeg, url_base=/photos/%d/file",
                        photo_id, photo_id,
                    )
                else:
                    # Conversion non effectuee (pas HEIC ou echec) : servir tel quel
                    logger.warning(
                        "Meta media conversion skipped: photo_id=%s, mime_type=%s",
                        photo_id, photo.mime_type,
                    )
            except Exception as exc:
                logger.error(
                    "Meta media conversion error: photo_id=%s, error=%s",
                    photo_id, str(exc),
                )
                raise HTTPException(
                    status_code=500,
                    detail="Erreur de conversion du media pour Instagram",
                )

    logger.info("get_photo_file: correlation_id=%s, SERVING FILE: media_type=%s, filename=%s", correlation_id, media_type, filename)
    headers = {
        "Cache-Control": "private, max-age=86400",
        "Content-Disposition": _content_disposition(filename, download=download),
    }
    return FileResponse(
        converted_path or path,
        media_type=media_type,
        headers=headers,
        background=background_tasks,
    )


@router.post("/{photo_id}/analyze", response_model=PhotoJobResponse, status_code=201)
async def analyze_photo(
    photo_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_permission("photos.analyze")),
    db: AsyncSession = Depends(get_db),
):
    service = PhotoService(db, current_user)
    try:
        job = await service.request_analysis(photo_id)
    except PhotoNotFound:
        _raise_not_found()
    if get_settings().PHOTO_BACKGROUND_JOBS:
        background_tasks.add_task(run_pending_jobs_now)
    return job


@router.get("/{photo_id}/analysis", response_model=List[PhotoAnalysisResponse])
async def get_photo_analysis(photo_id: int, service: PhotoService = Depends(_service)):
    from sqlalchemy import select

    from app.models.photo import PhotoAnalysis

    try:
        await service.get_photo(photo_id)
    except PhotoNotFound:
        _raise_not_found()
    result = await service.db.execute(
        select(PhotoAnalysis)
        .where(PhotoAnalysis.photo_id == photo_id)
        .order_by(PhotoAnalysis.created_at.desc())
    )
    return result.scalars().all()


@router.get("/{photo_id}/similar", response_model=PhotoSimilarResponse)
async def get_similar_photos(
    photo_id: int,
    limit: int = Query(12, ge=1, le=50),
    service: PhotoService = Depends(_service),
):
    """Photos les plus proches (similarité cosinus sur embeddings)."""
    try:
        photos, scores, indexed, provider = await service.find_similar(photo_id, limit)
    except PhotoNotFound:
        _raise_not_found()
    return PhotoSimilarResponse(
        items=[
            PhotoSimilarItem(photo=photo, score=round(score, 4))
            for photo, score in zip(photos, scores)
        ],
        indexed=indexed,
        provider=provider,
    )


@router.post(
    "/{photo_id}/embeddings", response_model=PhotoJobResponse, status_code=201
)
async def reindex_photo_embedding(
    photo_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_permission("photos.analyze")),
    db: AsyncSession = Depends(get_db),
):
    """Déclenche (ou force) la ré-indexation vectorielle d'une photo."""
    service = PhotoService(db, current_user)
    try:
        job = await service.request_embedding(photo_id)
    except PhotoNotFound:
        _raise_not_found()
    if get_settings().PHOTO_BACKGROUND_JOBS:
        background_tasks.add_task(run_pending_jobs_now)
    return job


@router.post(
    "/{photo_id}/faces", response_model=PhotoJobResponse, status_code=201
)
async def reindex_photo_faces(
    photo_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_permission("photos.analyze")),
    db: AsyncSession = Depends(get_db),
):
    """Déclenche (ou force) la détection des visages d'une photo.

    La ré-détection remplace les visages existants (les groupes qui ne
    contiendraient plus aucun visage sont nettoyés) ; les groupes nommés
    sont conservés, leurs visages désassociés.
    """
    if not get_settings().PHOTO_FACE_ENABLED:
        raise HTTPException(
            status_code=409, detail="Détection de visages désactivée"
        )
    service = PhotoService(db, current_user)
    try:
        job = await service.request_face_detection(photo_id)
    except PhotoNotFound:
        _raise_not_found()
    if get_settings().PHOTO_BACKGROUND_JOBS:
        background_tasks.add_task(run_pending_jobs_now)
    return job


@router.get("/{photo_id}/edits", response_model=List[PhotoEditResponse])
async def list_edits(photo_id: int, service: PhotoService = Depends(_service)):
    detail = await _detail_or_404(service, photo_id)
    return detail["edits"]


@router.post(
    "/{photo_id}/edits",
    response_model=PhotoEditResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_photo_edit(
    photo_id: int,
    data: PhotoEditCreate,
    service: PhotoService = Depends(_edit_service),
):
    try:
        photo = await service.get_photo(photo_id)
    except PhotoNotFound:
        _raise_not_found()
    try:
        edit = await create_edit(
            service.db,
            photo,
            kind=data.kind,
            params=data.params,
            name=data.name,
            created_by=service.current_user.id,
        )
    except PhotoEditUnavailable as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from None
    except PhotoEditError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    if service.audit:
        await service.audit.log(
            action="edit",
            module="photos",
            user=service.current_user,
            object_type="photo_edit",
            object_id=str(edit.id),
            object_repr=f"{photo.original_filename} ({data.kind})",
        )
    return edit


@router.get("/{photo_id}/edits/{edit_id}/file")
async def get_edit_file(
    photo_id: int,
    edit_id: int,
    service: PhotoService = Depends(_service),
):
    try:
        path, filename, media_type = await service.resolve_edit_file(photo_id, edit_id)
    except PhotoNotFound:
        _raise_not_found()
    except PhotoServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from None
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.post("/{photo_id}/revert", response_model=MessageResponse)
async def revert_photo(photo_id: int, service: PhotoService = Depends(_edit_service)):
    photo = await _owned(service, photo_id)
    deactivated = await revert_to_original(service.db, photo)
    return MessageResponse(message=f"Retour à l'original ({deactivated} version(s) désactivée(s))")


@router.get("/{photo_id}/tags", response_model=PhotoTagListResponse)
async def list_photo_tags(photo_id: int, service: PhotoService = Depends(_service)):
    detail = await _detail_or_404(service, photo_id)
    return PhotoTagListResponse(
        items=[PhotoTagResponse(**{**tag, "photo_count": 0}) for tag in detail["tags"]],
        total=len(detail["tags"]),
    )


@router.post("/{photo_id}/tags", response_model=PhotoTagResponse, status_code=201)
async def add_photo_tag(
    photo_id: int,
    data: PhotoTagCreate,
    service: PhotoService = Depends(_write_service),
):
    try:
        tag = await service.add_tag_to_photo(
            photo_id, data.name, data.category or "manual"
        )
    except PhotoNotFound:
        _raise_not_found()
    return PhotoTagResponse(
        id=tag.id,
        name=tag.name,
        slug=tag.slug,
        category=tag.category,
        photo_count=1,
    )


@router.delete("/{photo_id}/tags/{tag_id}", response_model=MessageResponse)
async def remove_photo_tag(
    photo_id: int,
    tag_id: int,
    service: PhotoService = Depends(_write_service),
):
    try:
        removed = await service.remove_tag_from_photo(photo_id, tag_id)
    except PhotoNotFound:
        _raise_not_found()
    if not removed:
        raise HTTPException(status_code=404, detail="Tag absent de la photo")
    return MessageResponse(message="Tag retiré")


async def _detail_or_404(service: PhotoService, photo_id: int) -> dict:
    try:
        return await service.get_photo_detail(photo_id)
    except PhotoNotFound:
        _raise_not_found()


async def _owned(service: PhotoService, photo_id: int):
    try:
        return await service.get_photo(photo_id)
    except PhotoNotFound:
        _raise_not_found()
