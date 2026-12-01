"""Service de publication Meta (Instagram Business & Facebook Pages) - Publication effective."""

import asyncio
import json
import logging
import os
from typing import Optional

import httpx
from httpx import HTTPStatusError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.sport import SportPublication

logger = logging.getLogger(__name__)


class MetaPublishError(Exception):
    """Erreur lors de la publication sur Meta."""

    def __init__(self, message: str, meta_error_code: Optional[str] = None, meta_error_subcode: Optional[str] = None) -> None:
        super().__init__(message)
        self.meta_error_code = meta_error_code
        self.meta_error_subcode = meta_error_subcode


class FacebookPageTokenMissingError(MetaPublishError):
    """FACEBOOK_PAGE_TOKEN_MISSING — jeton de Page Facebook absent."""

    code = "FACEBOOK_PAGE_TOKEN_MISSING"


class FacebookPageTokenInvalidError(MetaPublishError):
    """FACEBOOK_PAGE_TOKEN_INVALID — jeton de Page Facebook invalide."""

    code = "FACEBOOK_PAGE_TOKEN_INVALID"


class FacebookPageTokenExpiredError(MetaPublishError):
    """FACEBOOK_PAGE_TOKEN_EXPIRED — jeton de Page Facebook expiré."""

    code = "FACEBOOK_PAGE_TOKEN_EXPIRED"


class FacebookPageMismatchError(MetaPublishError):
    """FACEBOOK_PAGE_MISMATCH — identifiant de Page Facebook incohérent."""

    code = "FACEBOOK_PAGE_MISMATCH"


class FacebookPagePermissionMissingError(MetaPublishError):
    """FACEBOOK_PAGE_PERMISSION_MISSING — tâches/permissions de publication absentes."""

    code = "FACEBOOK_PAGE_PERMISSION_MISSING"


class FacebookPageTokenResolutionFailedError(MetaPublishError):
    """FACEBOOK_PAGE_TOKEN_RESOLUTION_FAILED — échec de résolution du jeton."""

    code = "FACEBOOK_PAGE_TOKEN_RESOLUTION_FAILED"


# Extensions de fichiers vidéo acceptées par Meta
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
# Extensions de fichiers photo acceptées par Meta
PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


class _MetaConfigContext:
    """Contexte de publication tiré de la configuration Meta centralisée.

    Contrat attendu par MetaPublishService : jeton chiffré Fernet +
    compte Instagram. Pas d'expiration gérée (renouvellement manuel via
    la configuration Meta, donc aucun refresh auto).
    """

    def __init__(self, encrypted_token: str, instagram_business_account_id: str) -> None:
        self.encrypted_long_lived_token = encrypted_token
        self.encrypted_access_token = encrypted_token
        self.instagram_business_account_id = instagram_business_account_id
        self.facebook_page_id: Optional[str] = None
        self.expires_in = None
        self.obtained_at = None
        self.auth_type = "meta_config"
        self.status = "active"
        self.scopes = ""
        self.metadata_json = {"source": "meta_config"}


class MetaPublishService:
    """Service pour publier du contenu sur Instagram via l'API Meta Graph."""

    def __init__(self, db: AsyncSession):
        self.db = db

    @property
    def _base_url(self) -> str:
        return f"https://graph.facebook.com/{get_settings().META_API_VERSION}"

    async def resolve_publish_context(self):
        """Source de la publication Instagram : la configuration Meta centralisée
        (jeton SUAT partagé, stocké une seule fois)."""
        return await self._config_publish_context()

    async def _config_publish_context(self) -> Optional[_MetaConfigContext]:
        """Construit le contexte depuis la config Meta si le jeton est exploitable."""
        from app.services.config_modules import get_admin_configs

        admin_configs = await get_admin_configs(
            self.db,
            ("meta_access_token", "instagram_user_id", "facebook_page_id"),
        )
        configs = {
            key: config.value
            for key, config in admin_configs.items()
            if config.value is not None
        }
        raw_token = configs.get("meta_access_token")
        ig_user_id = configs.get("instagram_user_id")
        fb_page_id = configs.get("facebook_page_id")
        if not raw_token or not ig_user_id:
            return None

        from app.services.sport_instagram import _decrypt_token

        if not _decrypt_token(raw_token):
            logger.warning(
                "meta_access_token illisible — publication impossible tant que le jeton "
                "n'est pas régénéré dans la configuration Meta"
            )
            return None

        context = _MetaConfigContext(
            encrypted_token=raw_token,
            instagram_business_account_id=str(ig_user_id),
        )
        if fb_page_id:
            context.facebook_page_id = str(fb_page_id)
        return context

    def _get_long_lived_token(self, connection) -> Optional[str]:
        """Déchiffre le token de publication du contexte de publication."""
        from app.services.sport_instagram import _decrypt_token
        return _decrypt_token(connection.encrypted_long_lived_token or connection.encrypted_access_token)

    async def _get_valid_token(self, connection) -> Optional[str]:
        """Jeton de publication (le SUAT n'est pas renouvelé automatiquement :
        expiration choisie à la création de la configuration Meta)."""
        return self._get_long_lived_token(connection)

    def _detect_media_type_from_url(self, url: str) -> str:
        """Détecte le type de média à partir de l'extension du fichier dans l'URL.

        Retourne "video" ou "photo".
        """
        import os
        ext = os.path.splitext(url.split("?")[0])[1].lower()
        if ext in VIDEO_EXTENSIONS:
            return "video"
        if ext in PHOTO_EXTENSIONS:
            return "photo"
        # Par défaut, on considère que c'est une photo (cas des URLs sans extension
        # explicite mais qui servent une image via Content-Type)
        return "photo"

    def _validate_media_type_consistency(self, is_video_expected: bool, url: str, mime_type: str) -> None:
        """Vérifie que le type de média attendu (photo/vidéo) est cohérent
        avec le type MIME et l'extension du fichier.

        Raises:
            MetaPublishError: si une incohérence est détectée.
        """
        detected_type = self._detect_media_type_from_url(url)
        mime_is_video = mime_type in {"video/mp4", "video/quicktime"}

        # Si l'extension suggère une vidéo mais qu'on attend une photo (ou vice versa)
        if is_video_expected and not mime_is_video and detected_type != "video":
            raise MetaPublishError(
                f"Incohérence de type de média : publication vidéo demandée mais "
                f"le fichier semble être une image (MIME: {mime_type}, extension détectée: {detected_type}). "
                f"Vérifiez le visuel associé à la publication."
            )
        if not is_video_expected and mime_is_video:
            raise MetaPublishError(
                f"Incohérence de type de média : publication photo demandée mais "
                f"le fichier est une vidéo (MIME: {mime_type}). "
                f"Sélectionnez 'Reel' ou 'Vidéo' comme type de visuel, ou choisissez une photo."
            )

    async def create_media_container(
        self,
        connection,
        image_url: str,
        caption: str,
        is_video: bool = False,
        is_reel: bool = False,
        mime_type: Optional[str] = None,
        publication_id: Optional[int] = None,
        audio_configuration: Optional[dict] = None,
        is_story: bool = False,
        is_carousel_item: bool = False,
    ) -> str:
        """Crée un conteneur média sur Instagram (étape 1 de la publication).

        Args:
            connection: Contexte de publication Meta (jeton + compte).
            image_url: URL publique du média (photo ou vidéo).
            caption: Légende de la publication.
            is_video: True si le média est une vidéo/Reel, False pour une photo.
            is_reel: True si le média est un Reel (utilise media_type=REELS
              au lieu de VIDEO).
            mime_type: Type MIME du média (pour validation et logs).
            publication_id: Identifiant de publication ForgeAI (pour les logs).
            audio_configuration: Musique Instagram à attacher (Audio API,
              Reels uniquement) : {"audio_id", "audio_volume", "video_volume"}.
            is_carousel_item: True pour un élément enfant d'un carrousel
              (is_carousel_item=true, pas de caption/media_type).
        """
        # Validation de cohérence du type de média
        if mime_type:
            self._validate_media_type_consistency(is_video, image_url, mime_type)

        token = await self._get_valid_token(connection)
        if not token:
            raise MetaPublishError("Aucun token valide disponible pour la publication")

        ig_account_id = connection.instagram_business_account_id
        if not ig_account_id:
            raise MetaPublishError("Aucun compte Instagram Business associé")

        url = f"{self._base_url}/{ig_account_id}/media"
        params = {"access_token": token}
        if not is_story and not is_carousel_item:
            params["caption"] = caption

        # Construction du payload selon le type de média
        if is_carousel_item:
            # Élément enfant d'un carrousel : image_url/video_url + is_carousel_item.
            # Pas de caption, pas de media_type VIDEO/REELS/STORIES.
            params["is_carousel_item"] = "true"
            params["video_url" if is_video else "image_url"] = image_url
            media_type_param = "CAROUSEL_ITEM"
        elif is_story:
            params["media_type"] = "STORIES"
            params["video_url" if is_video else "image_url"] = image_url
            media_type_param = "STORIES"
        elif is_reel:
            # Reels nécessitent media_type=REELS (pas VIDEO)
            params["media_type"] = "REELS"
            params["video_url"] = image_url
            media_type_param = "REELS"
            if audio_configuration and audio_configuration.get("audio_id"):
                # Audio API : la musique n'est attachable qu'aux Reels
                params["audio_configuration"] = json.dumps(audio_configuration)
        elif is_video:
            params["media_type"] = "VIDEO"
            params["video_url"] = image_url
            media_type_param = "VIDEO"
        else:
            params["image_url"] = image_url
            media_type_param = None

        # Log de diagnostic détaillé (sans le token)
        safe_url = image_url.split("?")[0] if "?" in image_url else image_url
        logger.info(
            "Meta create_media_container: publication_id=%s, is_video=%s, is_reel=%s, "
            "media_type=%s, mime_type=%s, audio=%s, url_base=%s",
            publication_id, is_video, is_reel, media_type_param,
            mime_type or "unknown",
            (audio_configuration or {}).get("audio_id") if audio_configuration else None,
            safe_url,
        )

        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                # Log du payload exact (sans le token) avant l'appel Meta
                safe_params = {k: v for k, v in params.items() if k != "access_token"}
                logger.info(
                    "Meta create_media_container REQUEST: publication_id=%s, "
                    "url=%s, params=%s",
                    publication_id, url, safe_params,
                )
                response = await client.post(url, params=params)
                # Log de la réponse Meta complète (sans le token)
                fbtrace_id = response.headers.get("fbtrace-id", "unknown")
                logger.info(
                    "Meta create_media_container RESPONSE: publication_id=%s, "
                    "http_status=%s, content_type=%s, fbtrace_id=%s, "
                    "body=%s",
                    publication_id, response.status_code,
                    response.headers.get("content-type", "unknown"),
                    fbtrace_id,
                    response.text[:500],
                )
                if not response.is_success:
                    error_data = {}
                    try:
                        error_data = response.json()
                    except Exception:
                        pass
                    error = error_data.get("error", {})
                    error_code = error.get("code")
                    error_subcode = error.get("error_subcode")
                    error_type = error.get("type")
                    error_message = error.get("message", str(response.status_code))
                    logger.error(
                        "Meta create_media_container ERROR: publication_id=%s, "
                        "http_status=%s, meta_code=%s, meta_subcode=%s, "
                        "meta_type=%s, fbtrace_id=%s, message=%s, url_base=%s",
                        publication_id, response.status_code, error_code,
                        error_subcode, error_type, fbtrace_id,
                        error_message, safe_url,
                    )
                    raise MetaPublishError(
                        f"Erreur création conteneur: {error_message}",
                        meta_error_code=error_code,
                        meta_error_subcode=error_subcode,
                    )
                response.raise_for_status()
                data = response.json()
                container_id = data.get("id")
                if not container_id:
                    raise MetaPublishError("Meta n'a pas retourné d'ID de conteneur média")
                logger.info(f"Media container created: container_id={container_id}, publication_id={publication_id}")
                return container_id
            except HTTPStatusError as exc:
                error_data = exc.response.json() if exc.response.content else {}
                error = error_data.get("error", {})
                fbtrace_id = exc.response.headers.get("fbtrace-id", "unknown")
                logger.error(
                    "Meta create_media_container HTTP error: publication_id=%s, "
                    "http_status=%s, meta_code=%s, meta_subcode=%s, "
                    "meta_type=%s, fbtrace_id=%s, message=%s, url_base=%s",
                    publication_id, exc.response.status_code,
                    error.get("code"), error.get("error_subcode"),
                    error.get("type"), fbtrace_id,
                    error.get("message", str(exc)), safe_url,
                )
                raise MetaPublishError(
                    f"Erreur création conteneur: {error.get('message', str(exc))}",
                    meta_error_code=error.get("code"),
                    meta_error_subcode=error.get("error_subcode"),
                ) from exc
            except httpx.RequestError as exc:
                logger.error(
                    "Meta create_media_container network error: publication_id=%s, "
                    "error=%s, url_base=%s",
                    publication_id, str(exc), safe_url,
                )
                raise MetaPublishError(f"Erreur réseau: {str(exc)}") from exc

    async def publish_media_container(
        self,
        connection,
        container_id: str,
        poll_timeout_seconds: float = 60.0,
    ) -> str:
        """Publie un conteneur média précédemment créé (étape 2 de la publication).

        `poll_timeout_seconds` est porté à 300 s pour les Stories vidéo : Meta
        peut mettre plusieurs minutes à finaliser un conteneur vidéo 9:16.
        """
        token = await self._get_valid_token(connection)
        if not token:
            raise MetaPublishError("Aucun token valide disponible pour la publication")

        ig_account_id = connection.instagram_business_account_id
        if not ig_account_id:
            raise MetaPublishError("Aucun compte Instagram Business associé")

        url = f"{self._base_url}/{ig_account_id}/media_publish"
        params = {
            "access_token": token,
            "creation_id": container_id,
        }

        # Polling pour vérifier le statut du conteneur
        max_attempts = max(1, int(poll_timeout_seconds / 2))
        for attempt in range(max_attempts):
            async with httpx.AsyncClient(timeout=30.0) as client:
                try:
                    status_resp = await client.get(
                        f"{self._base_url}/{container_id}",
                        params={"fields": "status_code", "access_token": token},
                    )
                    if status_resp.status_code == 200:
                        status_data = status_resp.json()
                        status_code = status_data.get("status_code")
                        if status_code == "FINISHED":
                            break
                        elif status_code in ("ERROR", "EXPIRED"):
                            raise MetaPublishError(f"Conteneur média invalide: {status_code}")
                        # IN_PROGRESS -> continuer le polling
                    await asyncio.sleep(2)
                except Exception as e:
                    logger.warning(f"Erreur polling conteneur: {e}")
                    await asyncio.sleep(2)
        else:
            raise MetaPublishError(
                f"Timeout: le conteneur média n'est pas prêt après {int(poll_timeout_seconds)} secondes"
            )

        # Publier le conteneur
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(
                    url,
                    params=params,
                )
                response.raise_for_status()
                data = response.json()
                media_id = data.get("id")
                if not media_id:
                    raise MetaPublishError("Meta n'a pas retourné d'ID de média publié")
                logger.info(f"Media published successfully: {media_id}")
                return media_id
            except HTTPStatusError as exc:
                error_data = exc.response.json() if exc.response.content else {}
                error = error_data.get("error", {})
                raise MetaPublishError(
                    f"Erreur publication: {error.get('message', str(exc))}",
                    meta_error_code=error.get("code"),
                    meta_error_subcode=error.get("error_subcode"),
                ) from exc
            except httpx.RequestError as exc:
                raise MetaPublishError(f"Erreur réseau: {str(exc)}") from exc

    async def publish_photo(
        self,
        connection,
        image_url: str,
        caption: str,
        mime_type: Optional[str] = None,
        publication_id: Optional[int] = None,
    ) -> str:
        """Publie une photo sur Instagram (workflow complet: container + publish)."""
        container_id = await self.create_media_container(connection, image_url, caption, is_video=False, mime_type=mime_type, publication_id=publication_id)
        media_id = await self.publish_media_container(connection, container_id)
        return media_id

    async def publish_video(
        self,
        connection,
        video_url: str,
        caption: str,
        mime_type: Optional[str] = None,
        is_reel: bool = False,
        publication_id: Optional[int] = None,
        audio_configuration: Optional[dict] = None,
    ) -> str:
        """Publie une vidéo sur Instagram (workflow complet: container + publish).

        Args:
            connection: Contexte de publication Meta.
            video_url: URL publique de la vidéo.
            caption: Légende de la publication.
            mime_type: Type MIME de la vidéo.
            is_reel: True si c'est un Reel (utilise media_type=REELS).
            publication_id: Identifiant de publication ForgeAI (pour les logs).
            audio_configuration: Musique Instagram à attacher (Reels uniquement).
        """
        container_id = await self.create_media_container(
            connection, video_url, caption, is_video=True, mime_type=mime_type,
            is_reel=is_reel, publication_id=publication_id,
            audio_configuration=audio_configuration,
        )
        media_id = await self.publish_media_container(connection, container_id)
        return media_id

    async def publish_carousel(
        self,
        connection,
        image_urls: list[str],
        caption: str,
        mime_types: Optional[list[Optional[str]]] = None,
        publication_id: Optional[int] = None,
        is_videos: Optional[list[bool]] = None,
    ) -> str:
        """Publie un carrousel Instagram (photo ou vidéo).

        Workflow Meta Graph API :
        1. Créer un conteneur enfant par média (is_carousel_item=true).
        2. Attendre que chaque enfant soit FINISHED (pas de publish individuel).
        3. Créer le conteneur parent (media_type=CAROUSEL, children, caption).
        4. Publier le conteneur parent.
        """
        if not image_urls or len(image_urls) < 2:
            raise MetaPublishError("Un carrousel Instagram requiert au moins 2 médias")
        if len(image_urls) > 10:
            raise MetaPublishError("Un carrousel Instagram accepte au maximum 10 médias")

        mime_types = mime_types or [None] * len(image_urls)
        if len(mime_types) != len(image_urls):
            mime_types = [None] * len(image_urls)
        is_videos = is_videos or [False] * len(image_urls)
        if len(is_videos) != len(image_urls):
            is_videos = [False] * len(image_urls)

        # 1) Conteneurs enfants
        child_ids: list[str] = []
        for index, image_url in enumerate(image_urls):
            child_id = await self.create_media_container(
                connection,
                image_url,
                caption="",
                is_video=bool(is_videos[index]),
                mime_type=mime_types[index],
                publication_id=publication_id,
                is_carousel_item=True,
            )
            child_ids.append(child_id)

        # 2) Attendre la disponibilité de chaque enfant
        token = await self._get_valid_token(connection)
        if not token:
            raise MetaPublishError("Aucun token valide disponible pour la publication")
        for child_id, child_is_video in zip(child_ids, is_videos):
            await self._wait_for_container_ready(
                token,
                child_id,
                poll_timeout_seconds=300.0 if child_is_video else 90.0,
                publication_id=publication_id,
            )

        # 3) Conteneur parent
        ig_account_id = connection.instagram_business_account_id
        if not ig_account_id:
            raise MetaPublishError("Aucun compte Instagram Business associé")
        url = f"{self._base_url}/{ig_account_id}/media"
        params = {
            "access_token": token,
            "media_type": "CAROUSEL",
            "children": ",".join(child_ids),
            "caption": caption,
        }
        safe_caption = (caption[:80] + "...") if len(caption) > 80 else caption
        logger.info(
            "Meta publish_carousel: publication_id=%s, children=%s, caption_preview=%s",
            publication_id, len(child_ids), safe_caption,
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(url, params=params)
            fbtrace_id = response.headers.get("fbtrace-id", "unknown")
            data = {}
            try:
                data = response.json()
            except Exception:
                pass
            if not response.is_success:
                error = data.get("error", {})
                logger.error(
                    "Meta publish_carousel parent ERROR: publication_id=%s, http_status=%s, "
                    "meta_code=%s, meta_subcode=%s, fbtrace_id=%s, message=%s",
                    publication_id, response.status_code, error.get("code"),
                    error.get("error_subcode"), fbtrace_id, error.get("message", response.status_code),
                )
                raise MetaPublishError(
                    f"Erreur création conteneur carrousel: {error.get('message', str(response.status_code))}",
                    meta_error_code=error.get("code"),
                    meta_error_subcode=error.get("error_subcode"),
                )
            parent_id = data.get("id")
            if not parent_id:
                raise MetaPublishError("Meta n'a pas retourné d'ID de conteneur carrousel")

        # 4) Publication
        return await self.publish_media_container(
            connection, parent_id, poll_timeout_seconds=120.0
        )

    async def _wait_for_container_ready(
        self,
        token: str,
        container_id: str,
        poll_timeout_seconds: float = 60.0,
        publication_id: Optional[int] = None,
    ) -> None:
        """Attend qu'un conteneur Instagram soit FINISHED (sans le publier)."""
        max_attempts = max(1, int(poll_timeout_seconds / 2))
        for _attempt in range(max_attempts):
            async with httpx.AsyncClient(timeout=30.0) as client:
                try:
                    status_resp = await client.get(
                        f"{self._base_url}/{container_id}",
                        params={"fields": "status_code,status", "access_token": token},
                    )
                    if status_resp.status_code == 200:
                        status_data = status_resp.json()
                        status_code = status_data.get("status_code")
                        if status_code == "FINISHED":
                            return
                        if status_code in ("ERROR", "EXPIRED"):
                            raise MetaPublishError(
                                f"Conteneur média invalide: {status_code}",
                            )
                    await asyncio.sleep(2)
                except MetaPublishError:
                    raise
                except Exception as e:
                    logger.warning(
                        "Erreur polling conteneur %s (publication_id=%s): %s",
                        container_id, publication_id, e,
                    )
                    await asyncio.sleep(2)
        raise MetaPublishError(
            f"Timeout: le conteneur média {container_id} n'est pas prêt après {int(poll_timeout_seconds)} secondes"
        )

    async def publish_story(
        self,
        connection,
        media_url: str,
        mime_type: Optional[str] = None,
        is_video: bool = False,
        publication_id: Optional[int] = None,
    ) -> str:
        """Publie une image ou vidéo comme Story Instagram.

        Une Story vidéo musicale est un MP4 dont l'audio est déjà intégré :
        aucun paramètre audio n'est envoyé à Meta (non supporté pour STORIES).
        """
        container_id = await self.create_media_container(
            connection,
            media_url,
            "",
            is_video=is_video,
            mime_type=mime_type,
            publication_id=publication_id,
            is_story=True,
        )
        return await self.publish_media_container(
            connection, container_id,
            poll_timeout_seconds=300.0 if is_video else 60.0,
        )

    async def get_media_permalink(self, connection, media_id: str) -> Optional[str]:
        """Récupère le permalink d'un média publié."""
        token = await self._get_valid_token(connection)
        if not token:
            return None

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(
                    f"{self._base_url}/{media_id}",
                    params={"fields": "permalink", "access_token": token},
                )
                response.raise_for_status()
                data = response.json()
                return data.get("permalink")
            except Exception as e:
                logger.warning(f"Failed to get permalink: {e}")
                return None

    # ===================================================================== #
    # Facebook Page Publishing
    # ===================================================================== #

    _FACEBOOK_PAGE_CONTENT_TASKS = frozenset({"MANAGE", "CREATE_CONTENT"})

    async def _get_facebook_page_token(self, connection) -> Optional[str]:
        """Jeton d'accès de la Page Facebook publiée (jamais de fallback silencieux sur le SUAT).

        Stratégie : SUAT (configuration Meta) -> GET /me/accounts?fields=id,name,tasks,access_token
        -> sélection exacte de la Page configurée -> jeton de Page + vérification des tâches.
        """
        token = await self._get_valid_token(connection)
        if not token:
            raise FacebookPageTokenMissingError(
                "Aucun jeton Meta centralisé (SUAT) disponible pour résoudre le jeton de Page Facebook"
            )
        fb_page_id = getattr(connection, "facebook_page_id", None)
        if not fb_page_id:
            raise FacebookPageTokenMissingError("Aucun identifiant de Page Facebook configuré")

        url = f"{self._base_url}/me/accounts"
        params = {"fields": "id,name,tasks,access_token", "access_token": token}
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, params=params)
            if response.status_code != 200:
                raise FacebookPageTokenResolutionFailedError(
                    f"Résolution du jeton de Page Facebook impossible (HTTP {response.status_code})"
                )
            data = response.json()
        accounts = data.get("data") if isinstance(data, dict) else None
        page_entry = None
        for account in accounts or []:
            if isinstance(account, dict) and str(account.get("id")) == str(fb_page_id):
                page_entry = account
                break
        if not page_entry:
            raise FacebookPageMismatchError(
                f"Aucune Page Facebook accessible ne correspond à l'identifiant configuré {fb_page_id}"
            )
        page_token = page_entry.get("access_token")
        if not page_token:
            raise FacebookPageTokenMissingError("La Page Facebook configurée ne retourne pas de jeton d'accès")
        tasks = page_entry.get("tasks") or {}
        task_types = {str(k) for k in tasks.keys()} if isinstance(tasks, dict) else (
            {str(t) for t in tasks} if isinstance(tasks, list) else set()
        )
        if not (task_types & self._FACEBOOK_PAGE_CONTENT_TASKS):
            raise FacebookPagePermissionMissingError(
                "Jeton de Page Facebook insuffisant : tâches de création de contenu absentes"
            )
        return str(page_token)

    async def publish_to_facebook_page(
        self,
        connection,
        image_url: str,
        caption: str,
        mime_type: Optional[str] = None,
        is_video: bool = False,
        publication_id: Optional[int] = None,
    ) -> str:
        """Publie une photo ou vidéo sur une Page Facebook (workflow Graph Page).

        Photo : POST /{page-id}/photos (url + caption) — renvoie le post_id.
        Vidéo : POST /{page-id}/videos (file_url + description) — renvoie l'id vidéo.
        """
        if mime_type:
            self._validate_media_type_consistency(is_video, image_url, mime_type)

        token = await self._get_facebook_page_token(connection)
        if not token:
            raise MetaPublishError("Aucun token valide disponible pour la publication")

        fb_page_id = getattr(connection, "facebook_page_id", None)
        if not fb_page_id:
            raise MetaPublishError("Aucun ID de Page Facebook associé")

        if is_video:
            url = f"{self._base_url}/{fb_page_id}/videos"
            params = {
                "access_token": token,
                "file_url": image_url,
                "description": caption,
                "published": "true",
            }
            media_kind = "video"
        else:
            url = f"{self._base_url}/{fb_page_id}/photos"
            params = {
                "access_token": token,
                "url": image_url,
                "caption": caption,
                "published": "true",
            }
            media_kind = "photo"

        safe_url = image_url.split("?")[0] if "?" in image_url else image_url
        logger.info(
            "Meta publish_to_facebook_page: publication_id=%s, type=%s, url=%s, fb_page_id=%s",
            publication_id, media_kind, safe_url, fb_page_id,
        )

        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                response = await client.post(url, params=params)
                fbtrace_id = response.headers.get("fbtrace-id", "unknown")
                data = {}
                try:
                    data = response.json()
                except Exception:
                    pass
                if not response.is_success:
                    error = data.get("error", {})
                    logger.error(
                        "Meta publish_to_facebook_page ERROR: publication_id=%s, "
                        "http_status=%s, meta_code=%s, meta_subcode=%s, meta_type=%s, "
                        "fbtrace_id=%s, message=%s, url=%s",
                        publication_id, response.status_code, error.get("code"),
                        error.get("error_subcode"), error.get("type"), fbtrace_id,
                        error.get("message", str(response.status_code)), safe_url,
                    )
                    raise MetaPublishError(
                        f"Erreur publication Facebook: {error.get('message', str(response.status_code))}",
                        meta_error_code=error.get("code"),
                        meta_error_subcode=error.get("error_subcode"),
                    )
                # Photo -> post_id (le post reel) ; video -> id video
                media_id = data.get("post_id") or data.get("id")
                if not media_id:
                    raise MetaPublishError("Meta n'a pas retourné d'ID de média publié")
                logger.info(
                    "Facebook publish succeeded: media_id=%s, publication_id=%s",
                    media_id, publication_id,
                )
                return media_id
            except httpx.RequestError as exc:
                logger.error(
                    "Meta publish_to_facebook_page network error: publication_id=%s, error=%s",
                    publication_id, str(exc),
                )
                raise MetaPublishError(f"Erreur réseau: {str(exc)}") from exc

    async def publish_carousel_to_facebook_page(
        self,
        connection,
        image_urls: list[str],
        caption: str,
        mime_types: Optional[list[Optional[str]]] = None,
        publication_id: Optional[int] = None,
        is_videos: Optional[list[bool]] = None,
    ) -> str:
        """Publie un carrousel (photo/vidéo) sur une Page Facebook.

        Workflow Graph API Page :
        1. POST /{page-id}/photos ou /videos avec published=false pour chaque média -> id.
        2. POST /{page-id}/feed avec attached_media[] -> post_id.
        """
        if not image_urls or len(image_urls) < 2:
            raise MetaPublishError("Un carrousel Facebook requiert au moins 2 médias")
        if len(image_urls) > 10:
            raise MetaPublishError("Un carrousel Facebook accepte au maximum 10 médias")

        mime_types = mime_types or [None] * len(image_urls)
        if len(mime_types) != len(image_urls):
            mime_types = [None] * len(image_urls)
        is_videos = is_videos or [False] * len(image_urls)
        if len(is_videos) != len(image_urls):
            is_videos = [False] * len(image_urls)

        token = await self._get_facebook_page_token(connection)
        if not token:
            raise MetaPublishError("Aucun token valide disponible pour la publication")
        fb_page_id = getattr(connection, "facebook_page_id", None)
        if not fb_page_id:
            raise MetaPublishError("Aucun ID de Page Facebook associé")

        media_ids: list[str] = []
        async with httpx.AsyncClient(timeout=120.0) as client:
            for index, image_url in enumerate(image_urls):
                is_video = bool(is_videos[index])
                if mime_types[index]:
                    self._validate_media_type_consistency(is_video, image_url, mime_types[index])
                safe_url = image_url.split("?")[0] if "?" in image_url else image_url
                logger.info(
                    "Meta publish_carousel_to_facebook_page upload: publication_id=%s, index=%s, is_video=%s, url=%s",
                    publication_id, index, is_video, safe_url,
                )
                endpoint = "videos" if is_video else "photos"
                params = {
                    "access_token": token,
                    "published": "false",
                }
                if is_video:
                    params["file_url"] = image_url
                    params["description"] = ""
                else:
                    params["url"] = image_url
                response = await client.post(
                    f"{self._base_url}/{fb_page_id}/{endpoint}",
                    params=params,
                )
                data = {}
                try:
                    data = response.json()
                except Exception:
                    pass
                if not response.is_success:
                    error = data.get("error", {})
                    raise MetaPublishError(
                        f"Erreur upload média carrousel Facebook: {error.get('message', str(response.status_code))}",
                        meta_error_code=error.get("code"),
                        meta_error_subcode=error.get("error_subcode"),
                    )
                media_id = data.get("id") or data.get("video_id")
                if not media_id:
                    raise MetaPublishError("Meta n'a pas retourné d'ID de média pour le carrousel Facebook")
                media_ids.append(str(media_id))

            attached_media = json.dumps([{"media_fbid": mid} for mid in media_ids])
            response = await client.post(
                f"{self._base_url}/{fb_page_id}/feed",
                params={
                    "access_token": token,
                    "message": caption,
                    "attached_media": attached_media,
                    "published": "true",
                },
            )
            data = {}
            try:
                data = response.json()
            except Exception:
                pass
            if not response.is_success:
                error = data.get("error", {})
                raise MetaPublishError(
                    f"Erreur publication carrousel Facebook: {error.get('message', str(response.status_code))}",
                    meta_error_code=error.get("code"),
                    meta_error_subcode=error.get("error_subcode"),
                )
            post_id = data.get("post_id") or data.get("id")
            if not post_id:
                raise MetaPublishError("Meta n'a pas retourné d'ID de post carrousel Facebook")
            logger.info(
                "Facebook carousel publish succeeded: post_id=%s, publication_id=%s, children=%s",
                post_id, publication_id, len(media_ids),
            )
            return str(post_id)

    async def publish_story_to_facebook_page(
        self,
        connection,
        image_url: str,
        mime_type: Optional[str] = None,
        publication_id: Optional[int] = None,
    ) -> str:
        """Publie une image comme Story sur une Page Facebook.

        Workflow officiel Facebook Stories API (Pages) :
          1. POST /{page_id}/photos avec `published=false` -> photo_id non publié ;
          2. POST /{page_id}/photo_stories avec `photo_id` -> post_id de la Story.

        Le média d'une Story n'a pas de légende : aucun `caption` n'est envoyé à Meta,
        conformément au comportement déjà retenu pour les Stories Instagram.
        """
        if mime_type:
            self._validate_media_type_consistency(False, image_url, mime_type)

        token = await self._get_facebook_page_token(connection)
        fb_page_id = getattr(connection, "facebook_page_id", None)
        if not token:
            raise MetaPublishError("Aucun token valide disponible pour la publication")
        if not fb_page_id:
            raise MetaPublishError("Aucun ID de Page Facebook associé")

        safe_url = image_url.split("?")[0] if "?" in image_url else image_url
        logger.info(
            "Meta publish_story_to_facebook_page: publication_id=%s, url=%s, fb_page_id=%s",
            publication_id, safe_url, fb_page_id,
        )

        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                upload_response = await client.post(
                    f"{self._base_url}/{fb_page_id}/photos",
                    params={
                        "access_token": token,
                        "url": image_url,
                        "published": "false",
                    },
                )
                upload_data = {}
                try:
                    upload_data = upload_response.json()
                except Exception:
                    pass
                if not upload_response.is_success:
                    error = upload_data.get("error", {})
                    logger.error(
                        "Meta story upload Facebook ERROR: publication_id=%s, http_status=%s, "
                        "meta_code=%s, fbtrace_id=%s, message=%s",
                        publication_id, upload_response.status_code, error.get("code"),
                        upload_response.headers.get("fbtrace-id", "unknown"),
                        error.get("message", str(upload_response.status_code)),
                    )
                    raise MetaPublishError(
                        f"Erreur envoi Story Facebook: {error.get('message', str(upload_response.status_code))}",
                        meta_error_code=error.get("code"),
                        meta_error_subcode=error.get("error_subcode"),
                    )
                photo_id = upload_data.get("id")
                if not photo_id:
                    raise MetaPublishError("Meta n'a pas retourné d'ID de photo pour la Story Facebook")

                story_response = await client.post(
                    f"{self._base_url}/{fb_page_id}/photo_stories",
                    params={"access_token": token, "photo_id": photo_id},
                )
                story_data = {}
                try:
                    story_data = story_response.json()
                except Exception:
                    pass
                if not story_response.is_success:
                    error = story_data.get("error", {})
                    logger.error(
                        "Meta story publication Facebook ERROR: publication_id=%s, http_status=%s, "
                        "meta_code=%s, fbtrace_id=%s, message=%s",
                        publication_id, story_response.status_code, error.get("code"),
                        story_response.headers.get("fbtrace-id", "unknown"),
                        error.get("message", str(story_response.status_code)),
                    )
                    raise MetaPublishError(
                        f"Erreur publication Story Facebook: {error.get('message', str(story_response.status_code))}",
                        meta_error_code=error.get("code"),
                        meta_error_subcode=error.get("error_subcode"),
                    )
                post_id = story_data.get("post_id") or story_data.get("id")
                if not post_id:
                    raise MetaPublishError("Meta n'a pas retourné d'ID de Story Facebook")
                logger.info(
                    "Facebook Story publish succeeded: post_id=%s, publication_id=%s",
                    post_id, publication_id,
                )
                return str(post_id)
            except httpx.RequestError as exc:
                logger.error(
                    "Meta publish_story_to_facebook_page network error: publication_id=%s, error=%s",
                    publication_id, str(exc),
                )
                raise MetaPublishError(f"Erreur réseau: {str(exc)}") from exc

    async def get_facebook_media_permalink(self, connection, media_id: str) -> Optional[str]:
        """Récupère le permalink d'un média publié sur Facebook Page."""
        token = await self._get_valid_token(connection)
        if not token:
            return None

        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(
                    f"{self._base_url}/{media_id}",
                    params={"fields": "permalink_url", "access_token": token},
                )
                response.raise_for_status()
                data = response.json()
                return data.get("permalink_url")
            except Exception as e:
                logger.warning(f"Failed to get Facebook permalink: {e}")
                return None

    async def resolve_facebook_publish_context(self) -> Optional["_MetaConfigContext"]:
        """Résout le contexte de publication pour Facebook Page.
        
        Récupère la config Meta (jeton + page_id) depuis l'administration.
        """
        from app.services.config_modules import get_admin_configs

        admin_configs = await get_admin_configs(
            self.db,
            ("meta_access_token", "facebook_page_id"),
        )
        configs = {
            key: config.value
            for key, config in admin_configs.items()
            if config.value is not None
        }
        raw_token = configs.get("meta_access_token")
        fb_page_id = configs.get("facebook_page_id")
        if not raw_token or not fb_page_id:
            logger.warning("Configuration Facebook Page incomplète (token ou page_id manquant)")
            return None

        from app.services.sport_instagram import _decrypt_token

        if not _decrypt_token(raw_token):
            logger.warning(
                "meta_access_token illisible — publication Facebook impossible"
            )
            return None

        # Étend le contexte avec le facebook_page_id
        context = _MetaConfigContext(
            encrypted_token=raw_token,
            instagram_business_account_id=str(fb_page_id),  # réutilisé pour compatibilité
        )
        context.facebook_page_id = str(fb_page_id)
        return context


# Fonction helper pour récupérer le service
async def get_meta_publish_service(db: AsyncSession) -> MetaPublishService:
    return MetaPublishService(db)
