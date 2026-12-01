"""Musique audible dans les Stories Instagram publiées.

Meta n'expose aucun paramètre audio pour une Story (`audio_name` et
`audio_configuration` sont réservés aux Reels). Le seul chemin conforme est de
publier une Story **vidéo** dont la bande-son est mélangée dans le MP4.

Ce module fournit les primitives correspondantes :

* récupération (avec cache serveur) du MP3 d'aperçu renvoyé par l'Audio API
  Instagram — URL temporaire, rafraîchie via `GET /{audio_id}` si besoin ;
* rendu FFmpeg image fixe 9:16 + audio AAC, contrôlé par ffprobe ;
* import du MP4 généré comme média technique `Photo` dans un stockage local
  dédié et toujours writable (URL publique signée), puis nettoyage après
  publication — même quand les originaux sont sur un NAS en lecture seule.

Aucun chemin interne ni URL d'aperçu (qui porte des paramètres signés) n'est
exposé dans les journaux : seuls le schéma, l'hôte et le chemin sont journalisés.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User

logger = logging.getLogger(__name__)

CACHE_DIR_NAME = "audio"
# Backend de stockage dédié : toujours accessible en écriture, contrairement
# aux originaux qui peuvent être sur un NAS monté en lecture seule.
STORY_MUSIC_BACKEND = "story_music"
MAX_AUDIO_BYTES = 25 * 1024 * 1024
MIN_DURATION_SECONDS = 3.0
# Une Story vidéo = une photo : durée maximale imposée par le produit (6 s).
STORY_MAX_DURATION_SECONDS = 6.0


class StoryMusicError(Exception):
    """Échec explicite : jamais de Story musicale publiée sans audio réel."""


@dataclass(frozen=True)
class StoryAudioSource:
    path: Path
    audio_id: str
    title: str
    artist: str
    duration_ms: Optional[int]
    origin: str  # cache | download_url | refreshed


def selected_track(config: Any) -> Optional[dict]:
    """Retourne la piste Instagram sélectionnée, ou None si le choix est vide."""
    if not isinstance(config, dict) or config.get("cleared"):
        return None
    audio_id = str(config.get("trackId") or config.get("audio_id") or "").strip()
    source = str(config.get("source") or "instagram").strip().lower()
    if not audio_id or source not in ("instagram", ""):
        return None
    return dict(config)


def _cache_path(audio_id: str) -> Path:
    from app.services.photo.storage import get_photo_storage

    digest = hashlib.sha256(audio_id.encode("utf-8")).hexdigest()[:24]
    # Le cache MP3 vit dans le même répertoire que les MP4 techniques : un
    # espace local writable, indépendant du backend des originaux (NAS en
    # lecture seule en production).
    base = Path(get_photo_storage().backend(STORY_MUSIC_BACKEND).originals_root) / CACHE_DIR_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{digest}.mp3"


def _safe_preview_url(raw: Any) -> str:
    """Accepte uniquement une URL audio http(s), jamais une page instagram.com."""
    if not isinstance(raw, str) or not raw.strip():
        return ""
    try:
        parts = urlsplit(raw.strip())
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return ""
    host = parts.hostname.lower()
    if host == "instagram.com" or host.endswith(".instagram.com"):
        return ""
    return raw.strip()


def _safe_log_url(raw: str) -> str:
    try:
        parts = urlsplit(raw)
        return f"{parts.scheme}://{parts.hostname}{parts.path}"
    except ValueError:
        return "<url invalide>"


async def _download_audio(url: str, destination: Path) -> None:
    """Télécharge l'aperçu MP3 dans un fichier temporaire puis l'installe."""
    safe_url = _safe_log_url(url)
    tmp = destination.with_name(destination.name + f".{hashlib.sha1(url.encode()).hexdigest()[:10]}.part")
    total = 0
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                content_type = (response.headers.get("content-type") or "").lower()
                if content_type and not any(
                    marker in content_type
                    for marker in ("audio/", "application/octet-stream", "binary/octet-stream", "video/mp4")
                ):
                    raise StoryMusicError(
                        f"Aperçu audio Instagram invalide (content-type: {content_type.split(';')[0]})"
                    )
                with tmp.open("wb") as handle:
                    async for chunk in response.aiter_bytes(64 * 1024):
                        total += len(chunk)
                        if total > MAX_AUDIO_BYTES:
                            raise StoryMusicError("Aperçu audio Instagram trop volumineux")
                        handle.write(chunk)
        if total == 0:
            raise StoryMusicError("Aperçu audio Instagram vide")
        tmp.replace(destination)
        logger.info("[STORY-MUSIC] aperçu audio téléchargé (%s octets, %s)", total, safe_url)
    except StoryMusicError:
        raise
    except Exception as exc:  # noqa: BLE001 - erreur réseau liable sans secret
        raise StoryMusicError(f"Téléchargement de l'aperçu audio impossible ({safe_url}) : {type(exc).__name__}") from exc
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


async def _refresh_audio_metadata(db: AsyncSession, audio_id: str) -> Optional[dict]:
    from app.services.community_manager.ig_music import get_ig_audio_metadata

    try:
        return await get_ig_audio_metadata(db, audio_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("[STORY-MUSIC] rafraîchissement métadonnées audio impossible: %s", exc)
        return None


async def resolve_story_audio(db: AsyncSession, config: Any) -> StoryAudioSource:
    """Résout un fichier audio local pour la piste Instagram sélectionnée.

    Ordre : cache serveur -> URL d'aperçu persistée -> métadonnées Meta fraîches.
    Lève `StoryMusicError` si aucune source n'est exploitable : une Story
    demandée avec musique ne doit jamais être publiée sans bande-son.
    """
    track = selected_track(config) or {}
    audio_id = str(track.get("trackId") or track.get("audio_id") or "").strip()
    if not audio_id:
        raise StoryMusicError("Aucune piste Instagram sélectionnée pour la Story")

    destination = _cache_path(audio_id)
    if destination.is_file() and destination.stat().st_size > 0:
        return StoryAudioSource(
            path=destination, audio_id=audio_id,
            title=str(track.get("title") or ""), artist=str(track.get("artist") or ""),
            duration_ms=track.get("duration_in_ms"), origin="cache",
        )

    candidates = [
        track.get("download_url"), track.get("preview_link"),
        track.get("preview_url"), track.get("audio_url"),
    ]
    tried: set[str] = set()
    for raw in candidates:
        url = _safe_preview_url(raw)
        if not url or url in tried:
            continue
        tried.add(url)
        try:
            await _download_audio(url, destination)
            return StoryAudioSource(
                path=destination, audio_id=audio_id,
                title=str(track.get("title") or ""), artist=str(track.get("artist") or ""),
                duration_ms=track.get("duration_in_ms"), origin="download_url",
            )
        except StoryMusicError as exc:
            logger.warning("[STORY-MUSIC] aperçu persistant inutilisable: %s", exc)

    refreshed = await _refresh_audio_metadata(db, audio_id)
    if refreshed:
        for key in ("download_url", "preview_link", "preview_url"):
            url = _safe_preview_url(refreshed.get(key))
            if not url or url in tried:
                continue
            tried.add(url)
            try:
                await _download_audio(url, destination)
                return StoryAudioSource(
                    path=destination, audio_id=audio_id,
                    title=str(refreshed.get("title") or track.get("title") or ""),
                    artist=str(refreshed.get("display_artist") or track.get("artist") or ""),
                    duration_ms=refreshed.get("duration_in_ms") or track.get("duration_in_ms"),
                    origin="refreshed",
                )
            except StoryMusicError as exc:
                logger.warning("[STORY-MUSIC] aperçu rafraîchi inutilisable: %s", exc)

    raise StoryMusicError(
        "Musique Instagram indisponible : l'aperçu a expiré et Meta n'en fournit pas de nouveau. "
        "Retirez la musique ou sélectionnez une autre piste."
    )


def _target_duration(
    audio_probe: dict,
    requested_seconds: Any,
    max_duration: float = STORY_MAX_DURATION_SECONDS,
) -> float:
    try:
        audio_duration = float(audio_probe.get("duration") or 0)
    except (TypeError, ValueError):
        audio_duration = 0.0
    try:
        requested = float(requested_seconds or 0)
    except (TypeError, ValueError):
        requested = 0.0
    positive = [value for value in (requested, audio_duration) if value > 0]
    if not positive:
        return max_duration
    target = min(positive)
    # Une piste très courte est étendue par `apad` sur une durée lisible ;
    # une piste longue est coupée à la limite du format.
    if target < MIN_DURATION_SECONDS:
        return max_duration
    return min(max_duration, target)


def _target_start_seconds(audio_probe: dict, requested_start_seconds: Any, target_duration: float) -> float:
    try:
        audio_duration = float(audio_probe.get("duration") or 0)
    except (TypeError, ValueError):
        audio_duration = 0.0
    try:
        start = float(requested_start_seconds or 0)
    except (TypeError, ValueError):
        start = 0.0
    if start <= 0:
        return 0.0
    if audio_duration <= 0:
        return max(0.0, start)
    max_start = max(0.0, audio_duration - min(target_duration, audio_duration))
    return min(max(0.0, start), max_start)


async def render_story_music_video(
    image_path: Path,
    audio_path: Path,
    output_path: Path,
    duration_seconds: Any = None,
    start_seconds: Any = 0.0,
    *,
    width: int = 1080,
    height: int = 1920,
    max_duration: float = STORY_MAX_DURATION_SECONDS,
    label: str = "Story",
) -> dict:
    """Render une image en MP4 avec musique intégrée.

    Defaults Story (1080x1920, 6 s max) pour ne pas changer le comportement Story.
    Pour Publication/Carrousel, passer width/height/max_duration/label adaptés.
    """
    from app.services.studio_render import StudioRenderService

    ffmpeg = StudioRenderService._find_binary("ffmpeg")
    if not ffmpeg:
        raise StoryMusicError(f"FFmpeg introuvable : impossible d'intégrer la musique à la {label}")

    audio_probe = StudioRenderService._ffprobe(audio_path)
    if not audio_probe.get("has_audio") or not (audio_probe.get("audio_codec") or ""):
        raise StoryMusicError("Le fichier audio sélectionné ne contient pas de piste lisible")
    target = _target_duration(audio_probe, duration_seconds, max_duration=max_duration)
    start = _target_start_seconds(audio_probe, start_seconds, target)
    end = start + target

    fps = 30
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},format=yuv420p"
    )
    video_tmp = output_path.with_name(f"{label.lower()}-video.mp4")
    audio_tmp = output_path.with_name(f"{label.lower()}-audio.m4a")

    cmd_video = [
        ffmpeg, "-y", "-loglevel", "error",
        "-loop", "1", "-t", f"{target:.3f}", "-i", str(image_path),
        "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage",
        "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video_tmp),
    ]
    fade_out = min(0.8, max(0.2, target * 0.1))
    fade_in = min(0.4, max(0.1, target * 0.05))
    af = (
        "volume=1,"
        f"afade=t=in:st=0:d={fade_in},"
        f"afade=t=out:st={max(0.0, target - fade_out):.3f}:d={fade_out},"
        f"apad=whole_dur={target + 0.5:.3f},"
        f"atrim={start:.3f}:{end:.3f},asetpts=PTS-STARTPTS,"
        f"atrim=0:{target:.3f},asetpts=PTS-STARTPTS,"
        "aformat=sample_rates=44100:channel_layouts=stereo"
    )
    cmd_audio = [
        ffmpeg, "-y", "-loglevel", "error",
        "-i", str(audio_path), "-vn", "-af", af,
        "-c:a", "aac", "-b:a", "128k", str(audio_tmp),
    ]
    cmd_mux = [
        ffmpeg, "-y", "-loglevel", "error",
        "-i", str(video_tmp), "-i", str(audio_tmp),
        "-c:v", "copy", "-c:a", "aac", "-t", f"{target:.3f}",
        "-movflags", "+faststart", str(output_path),
    ]
    try:
        for command in (cmd_video, cmd_audio, cmd_mux):
            await asyncio.to_thread(StudioRenderService._run_ffmpeg, command)
    finally:
        for intermediate in (video_tmp, audio_tmp):
            intermediate.unlink(missing_ok=True)

    probe = StudioRenderService._ffprobe(output_path)
    codec_video = str(probe.get("video_codec") or "").lower()
    codec_audio = str(probe.get("audio_codec") or "").lower()
    duration = probe.get("duration")
    if not probe.get("has_video") or not probe.get("has_audio"):
        raise StoryMusicError(f"Le rendu {label} ne contient pas à la fois une vidéo et un audio")
    if codec_video != "h264" or codec_audio != "aac":
        raise StoryMusicError(f"Codecs {label} invalides (vidéo={codec_video}, audio={codec_audio})")
    if duration is None or not (MIN_DURATION_SECONDS - 0.5 <= float(duration) <= max_duration + 0.5):
        raise StoryMusicError(f"Durée {label} invalide : {duration}")

    logger.info(
        "[MUSIC-VIDEO] rendu %s vérifié h264/aac %.2fs, start=%.2fs, %s octets",
        label, float(duration), start, int(probe.get("size") or output_path.stat().st_size),
    )
    return {"probe": probe, "duration": float(duration), "start_time_ms": int(start * 1000)}


async def import_story_video_media(
    db: AsyncSession, user: User, video_path: Path, draft_id: int, slide_index: int
) -> int:
    """Importe le MP4 comme média technique afin d'obtenir une URL publique signée."""
    from uuid import uuid4

    from app.models.photo import Photo
    from app.services.photo.storage import get_photo_storage

    data = video_path.read_bytes()
    storage = get_photo_storage()
    # Média technique éphémère : jamais dans la photothèque (NAS en lecture
    # seule en production), toujours dans le stockage Story musique local.
    rel = storage.save_original(
        user.id, uuid4().hex, ".mp4", data, backend=STORY_MUSIC_BACKEND
    )
    photo = Photo(
        owner_id=user.id,
        title=f"Story #{draft_id} slide {slide_index + 1}",
        original_filename=f"story_music_{draft_id}_{slide_index + 1}.mp4",
        storage_path=rel,
        storage_backend=STORY_MUSIC_BACKEND,
        mime_type="video/mp4",
        byte_size=len(data),
        taken_at=datetime_now(),
        content_hash=storage.hash_bytes(data),
        status="ready",
        analysis_status="pending",
    )
    db.add(photo)
    await db.commit()
    await db.refresh(photo)
    return int(photo.id)


def datetime_now():
    from datetime import UTC, datetime

    return datetime.now(UTC).replace(tzinfo=None)


async def cleanup_story_video_media(db: AsyncSession, user: User, photo_id: int) -> None:
    """Supprime le média technique utilisé uniquement pour l'URL Meta."""
    from app.models.photo import Photo
    from app.services.photo.service import PhotoService

    photo = await db.get(Photo, int(photo_id))
    if photo is None:
        return
    try:
        service = PhotoService(db, user)
        path = service.storage.backend_for_photo(photo).original_path(photo.storage_path)
        if path and Path(path).is_file():
            Path(path).unlink()
    except Exception:  # noqa: BLE001 - nettoyage best-effort, jamais fatal
        logger.warning("[STORY-MUSIC] nettoyage du média vidéo impossible: %s", photo_id, exc_info=True)
    await db.delete(photo)
    await db.flush()
