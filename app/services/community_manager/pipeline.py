"""Pipeline autonome CM/Garmin : prépare un brouillon jusqu'à "prêt à valider".

Objectif : une activité Garmin importée produit un brouillon complet (média,
contenu option 2, hashtags, musique/overlay) et notifie l'utilisateur.
Seule la validation/publication reste manuelle.

Le pipeline est idempotent et best-effort : une étape en échec n'annule pas
les autres, l'erreur est tracée sur la publication.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.sport import EditorialCalendarEntry, SportActivity, SportPublication
from app.models.user import User

logger = logging.getLogger(__name__)

READY_STATUS = "ready_to_review"
PIPELINE_KEY = "_pipeline"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _pipeline_meta(pub: SportPublication) -> dict[str, Any]:
    design = pub.design if isinstance(pub.design, dict) else {}
    meta = design.get(PIPELINE_KEY)
    return dict(meta) if isinstance(meta, dict) else {}


def _set_pipeline_meta(pub: SportPublication, **patch: Any) -> None:
    design = dict(pub.design) if isinstance(pub.design, dict) else {}
    meta = _pipeline_meta(pub)
    meta.update(patch)
    design[PIPELINE_KEY] = meta
    pub.design = design


def publish_targets(pub: SportPublication) -> list[dict[str, Any]]:
    """Cibles de publication (plateformes) d'une publication.

    La colonne `publish_targets` n'a jamais existé sur le modèle ni en
    migration : on lit l'attribut s'il est un jour ajouté, sinon défaut
    aligné sur le comportement réel de l'application — Meta Instagram +
    Facebook, ce que la boucle de publication traduit en cible "both".
    """
    value = getattr(pub, "publish_targets", None)
    if isinstance(value, list) and value:
        return value
    return [
        {"platform": "instagram", "enabled": True},
        {"platform": "facebook", "enabled": True},
    ]


def checklist(pub: SportPublication) -> list[str]:
    """Raisons bloquantes pour le passage en prêt-à-valider."""
    reasons: list[str] = []
    if not (pub.content or "").strip():
        reasons.append("texte manquant")
    if not (pub.hashtags or "").strip():
        reasons.append("hashtags manquants")
    has_media = bool(pub.photo_id) or bool(getattr(pub, 'carousel_media_ids', None)) or bool(getattr(pub, 'slide_photo_ids', None))
    is_card = (pub.visual_type or "") == "card"
    if not has_media and not is_card:
        reasons.append("média manquant")
    targets = publish_targets(pub)
    enabled = [t for t in targets if isinstance(t, dict) and t.get("enabled", True) and t.get("platform")]
    if not enabled:
        reasons.append("aucune destination")
    return reasons


class CommunityManagerPipeline:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def prepare_garmin_publication(self, publication_id: int, user: User) -> Optional[SportPublication]:
        """Prépare un brouillon Garmin jusqu'à prêt-à-valider (idempotent)."""
        pub = await self.db.get(SportPublication, publication_id)
        if pub is None:
            return None
        # Ne jamais toucher une publication déjà publiée/planifiée/validée manuellement.
        if pub.status in {"shared", "publishing", "scheduled"}:
            return pub
        if pub.status == "validated" and (pub.validated_at is not None):
            return pub

        _set_pipeline_meta(pub, started_at=_pipeline_meta(pub).get("started_at") or _now_iso(), last_step="start")
        await self.db.flush()

        from app.services.community_manager.studio import CommunityManagerStudioService

        studio = CommunityManagerStudioService(self.db, user)

        # 1) Média auto (si absent)
        try:
            await self._ensure_media(studio, pub)
            _set_pipeline_meta(pub, media_ready_at=_now_iso(), media_error=None)
        except Exception as exc:
            logger.exception("[CM-PIPELINE] media failed for pub %s", pub.id)
            _set_pipeline_meta(pub, media_error=str(exc)[:300])

        # 2) Defaults/contenu Garmin (option 2) + hashtags/musique
        try:
            pub = await studio._apply_garmin_publication_defaults(pub, force=False)
            # garantir contenu option 2 même si force=False a laissé vide
            if not (pub.content or "").strip() and pub.activity_id:
                pub = await studio._apply_garmin_publication_defaults(pub, force=True)
            _set_pipeline_meta(pub, content_ready_at=_now_iso(), content_error=None)
        except Exception as exc:
            logger.exception("[CM-PIPELINE] content failed for pub %s", pub.id)
            _set_pipeline_meta(pub, content_error=str(exc)[:300])

        # 3) Companion video / preview best-effort (ne bloque pas)
        try:
            if (pub.visual_type or "photo") in ("photo", "post", "") and pub.photo_id:
                from app.services.community_manager.audio import select_track, normalize_audio_config, get_recently_used_track_ids
                design = dict(pub.design) if isinstance(pub.design, dict) else {}
                audio = design.get("audio") if isinstance(design.get("audio"), dict) else {}
                if not audio.get("track_id") and pub.activity_id:
                    act = await self.db.get(SportActivity, pub.activity_id)
                    exclude = await get_recently_used_track_ids(self.db, pub.athlete_id, days=15)
                    design["audio"] = normalize_audio_config(select_track(activity=act, tone="epique", existing=None, force=True, exclude_track_ids=exclude))
                    pub.design = design
            _set_pipeline_meta(pub, preview_ready_at=_now_iso())
        except Exception as exc:
            logger.exception("[CM-PIPELINE] preview/music prep failed for pub %s", pub.id)
            _set_pipeline_meta(pub, preview_error=str(exc)[:300])

        # 4) Statut prêt à valider si checklist OK
        reasons = checklist(pub)
        _set_pipeline_meta(pub, checked_at=_now_iso(), blocking_reasons=reasons)
        became_ready = False
        if not reasons and pub.status == "draft":
            pub.status = READY_STATUS
            pub.error_message = None
            became_ready = True
            _set_pipeline_meta(pub, ready_at=_now_iso())
        elif reasons and pub.status == "draft":
            # rester en brouillon, mais tracer la raison
            pub.error_message = "Préparation auto incomplète: " + ", ".join(reasons)

        await self.db.commit()
        await self.db.refresh(pub)

        if became_ready:
            await self._notify_ready(pub, user)
        return pub

    async def _ensure_media(self, studio: Any, pub: SportPublication) -> None:
        if pub.photo_id or getattr(pub, 'carousel_media_ids', None) or getattr(pub, 'slide_photo_ids', None) or (pub.visual_type or "") == "card":
            return
        if not pub.activity_id:
            return
        suggestions = await studio.get_suggested_photos_for_activity(pub.activity_id, limit=8)
        if not suggestions:
            _set_pipeline_meta(pub, media_note="no_suggestion")
            return
        best = suggestions[0]
        photo_id = best.get("id")
        if not photo_id:
            return
        pub.photo_id = int(photo_id)
        if hasattr(pub, 'carousel_media_ids'):
            pub.carousel_media_ids = [int(photo_id)]
        # also set editorial default for the chosen media
        try:
            from app.services.sport_publications import SportPublicationService
            svc = SportPublicationService(self.db, studio.current_user)
            act = await self.db.get(SportActivity, pub.activity_id)
            if act is not None:
                svc._set_editorial_design_defaults(pub, act, [int(photo_id)])
        except Exception:
            logger.exception("[CM-PIPELINE] editorial defaults failed for pub %s", pub.id)
        _set_pipeline_meta(pub, auto_photo_id=int(photo_id), auto_photo_score=best.get("score"))


    async def refresh_after_activity_update(self, activity_id: int, user: User) -> Optional[SportPublication]:
        """Met ? jour le brouillon li? si l'activit? Garmin change, sans ?craser les champs verrouill?s."""
        res = await self.db.execute(
            select(SportPublication).where(SportPublication.activity_id == activity_id).order_by(SportPublication.created_at.desc())
        )
        pub = res.scalars().first()
        if pub is None or pub.status in {"shared", "publishing", "scheduled"}:
            return pub
        if pub.status == "validated":
            return pub
        from app.services.community_manager.studio import CommunityManagerStudioService
        studio = CommunityManagerStudioService(self.db, user)
        act = await self.db.get(SportActivity, activity_id)
        if act is None:
            return pub
        try:
            from app.services.community_manager.studio import _sport_stats_from_activity, _garmin_content_from_stats, _ensure_garmin_publication_hashtags, _build_garmin_ai_title, _ensure_garmin_publication_design
            stats = _sport_stats_from_activity(act)
            if not pub.title_locked and (not (pub.title or "").strip() or (pub.source == "garmin")):
                pub.title = _build_garmin_ai_title(act)
            if not pub.content_locked:
                pub.content = _garmin_content_from_stats(stats)
            pub.hashtags = _ensure_garmin_publication_hashtags(pub.hashtags)
            design = dict(pub.design) if isinstance(pub.design, dict) else {}
            pub.design = _ensure_garmin_publication_design(design, stats)
            _set_pipeline_meta(pub, refreshed_at=_now_iso())
            reasons = checklist(pub)
            _set_pipeline_meta(pub, blocking_reasons=reasons)
            if not reasons and pub.status == "draft":
                pub.status = READY_STATUS
                pub.error_message = None
                _set_pipeline_meta(pub, ready_at=_now_iso())
            await self.db.commit()
            await self.db.refresh(pub)
        except Exception:
            logger.exception("[CM-PIPELINE] refresh_after_activity_update failed for activity %s", activity_id)
        return pub
    async def _notify_ready(self, pub: SportPublication, user: User) -> None:
        """Notification push ciblée (best-effort, dédupliquée)."""
        try:
            meta = _pipeline_meta(pub)
            if meta.get("notified_ready_at"):
                return
            from app.models.config import ConfigCategory, ConfigEntry
            from app.services.notifications import send_push_to_user

            # reuse global push enabled flag if present
            enabled = True
            row = (
                await self.db.execute(
                    select(ConfigEntry).join(ConfigCategory).where(ConfigCategory.code == "notifications", ConfigEntry.key == "push_enabled")
                )
            ).scalar_one_or_none()
            if row and isinstance(row.value, dict) and row.value.get("enabled") is False:
                enabled = False
            if not enabled:
                return
            title = "Publication prête à valider"
            body = (pub.title or "Activité Garmin").strip()
            url = f"/publisher/post?publication_id={pub.id}"
            await send_push_to_user(
                self.db,
                user_id=user.id,
                title=title,
                body=f"{body} — à valider",
                url=url,
                tag=f"cm-ready-{pub.id}",
            )
            pub2 = await self.db.get(SportPublication, pub.id)
            if pub2 is not None:
                _set_pipeline_meta(pub2, notified_ready_at=_now_iso())
                await self.db.commit()
        except Exception:
            logger.exception("[CM-PIPELINE] notify failed for pub %s", pub.id)
