"""Service audio centralisé pour les publications sportives.

Catalogue musical local (/music/*.mp3), sélection intelligente + aléatoire
persistée, configuration audio enrichie stockée dans publication.design["audio"].

Contraintes :
- Les chemins internes (filesystem) ne doivent pas être exposés dans les réponses API.
- Une piste est choisie une seule fois et conservée ; la régénération est explicite.
- Les métadonnées de licence reflètent la réalité (CREDITS.txt / FreePD CC0 1.0).
"""

from __future__ import annotations

import logging
import random
import subprocess
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Racine publique des médias audio servis au frontend (pas de chemin interne)
PUBLIC_MUSIC_URL_PREFIX = "/music"

# Chemins internes candidats (résolution best-effort, jamais exposés)
_MUSIC_DIR_CANDIDATES = [
    Path(__file__).resolve().parents[3] / "src" / "public" / "music",
    Path("/app/src/public/music"),
]

_AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".aac"}
_LIBRARY_CACHE: dict[str, Any] = {"at": 0.0, "items": []}
_LIBRARY_CACHE_TTL_SECONDS = 60.0


def _music_library_root() -> Optional[Path]:
    try:
        from app.core.config import settings
        raw = (getattr(settings, "MUSIC_LIBRARY_PATH", "") or "").strip()
    except Exception:
        raw = ""
    if not raw:
        return None
    p = Path(raw)
    try:
        if p.is_dir():
            return p
    except Exception:
        return None
    return None


def _library_excluded_dir(name: str) -> bool:
    try:
        from app.core.config import settings
        prefixes = [x.strip().lower() for x in str(getattr(settings, "MUSIC_LIBRARY_EXCLUDE_PREFIXES", "_") or "_").split(",") if x.strip()]
        exclude_numeric = bool(getattr(settings, "MUSIC_LIBRARY_EXCLUDE_NUMERIC_DIRS", True))
    except Exception:
        prefixes = ["_"]
        exclude_numeric = True
    low = name.lower()
    if any(low.startswith(pref) for pref in prefixes):
        return True
    if exclude_numeric and name.isdigit():
        return True
    return False


def _nas_track_id(rel_posix: str) -> str:
    return "nas:" + rel_posix


def _nas_rel_from_track_id(track_id: str) -> Optional[str]:
    if not isinstance(track_id, str) or not track_id.startswith("nas:"):
        return None
    rel = track_id[4:].strip().lstrip("/")
    if not rel:
        return None
    rel = rel.replace("\\", "/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        return None
    return "/".join(parts)


def list_library_tracks() -> list[dict[str, Any]]:
    # Scan NAS/local music library (read-only). Returns public-safe metadata.
    import time, os
    now = time.time()
    cached_at = float(_LIBRARY_CACHE.get("at") or 0.0)
    if now - cached_at < _LIBRARY_CACHE_TTL_SECONDS and isinstance(_LIBRARY_CACHE.get("items"), list):
        return list(_LIBRARY_CACHE["items"])
    root = _music_library_root()
    items: list[dict[str, Any]] = []
    if not root:
        _LIBRARY_CACHE.update({"at": now, "items": items})
        return items
    try:
        root_resolved = root.resolve()
    except Exception:
        root_resolved = root
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if not _library_excluded_dir(d)]
        for fn in filenames:
            ext = Path(fn).suffix.lower()
            if ext not in _AUDIO_EXTS:
                continue
            full = Path(dirpath) / fn
            try:
                full_resolved = full.resolve()
                rel = full_resolved.relative_to(root_resolved).as_posix()
            except Exception:
                continue
            track_id = _nas_track_id(rel)
            title = Path(fn).stem.replace("_", " ").replace("-", " ").strip() or fn
            parent = Path(rel).parent.name
            artist = parent if parent and parent not in (".", "") else "Bibliothèque locale"
            items.append({
                "track_id": track_id,
                "title": title,
                "artist": artist,
                "duration": None,
                "mood": "energetic",
                "tags": ["local", "nas"],
                "license": "owner-library",
                "license_name": "Bibliothèque locale (propriétaire)",
                "license_url": None,
                "attribution": "Bibliothèque locale propriétaire",
                "source": "library_local_nas",
                "source_label": "Bibliothèque locale (NAS)",
                "url": f"/community-manager/music/library/{track_id_to_token(track_id)}",
                "available": True,
                "vocals": "confirmed",
                "language": "fr",
            })
    items.sort(key=lambda x: x.get("track_id") or "")
    _LIBRARY_CACHE.update({"at": now, "items": items})
    return list(items)


def track_id_to_token(track_id: str) -> str:
    import base64
    raw = str(track_id).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def token_to_track_id(token: str) -> Optional[str]:
    import base64
    if not token or not isinstance(token, str):
        return None
    try:
        pad = "=" * (-len(token) % 4)
        raw = base64.urlsafe_b64decode((token + pad).encode("ascii"))
        tid = raw.decode("utf-8")
    except Exception:
        return None
    return tid if tid else None


def resolve_library_track_path(track_id: str) -> Optional[Path]:
    rel = _nas_rel_from_track_id(track_id)
    if not rel:
        return None
    root = _music_library_root()
    if not root:
        return None
    try:
        root_resolved = root.resolve()
        candidate = (root_resolved / rel).resolve()
        if not str(candidate).startswith(str(root_resolved)):
            return None
        if candidate.is_file() and candidate.suffix.lower() in _AUDIO_EXTS:
            return candidate
    except Exception:
        return None
    return None


def get_library_track(track_id: str) -> Optional[dict[str, Any]]:
    rel = _nas_rel_from_track_id(track_id)
    if not rel:
        return None
    path = resolve_library_track_path(track_id)
    if not path:
        return None
    title = path.stem.replace("_", " ").replace("-", " ").strip() or path.name
    parent = Path(rel).parent.name
    artist = parent if parent and parent not in (".", "") else "Bibliothèque locale"
    return {
        "track_id": track_id,
        "title": title,
        "artist": artist,
        "duration": _probe_duration_seconds(path),
        "mood": "energetic",
        "tags": ["local", "nas"],
        "license": "owner-library",
        "license_name": "Bibliothèque locale (propriétaire)",
        "license_url": None,
        "attribution": "Bibliothèque locale propriétaire",
        "source": "library_local_nas",
        "source_label": "Bibliothèque locale (NAS)",
        "url": f"/community-manager/music/library/{track_id_to_token(track_id)}",
        "available": True,
        "vocals": "confirmed",
        "language": "fr",
    }

LICENSE_CC0 = "CC0-1.0"
LICENSE_NAME = "CC0 1.0 Universal (Public Domain)"
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
LICENSE_SOURCE = "FreePD.com (Kevin MacLeod et contributeurs) / miroir 0lhi/FreePD"
LICENSE_ATTRIBUTION = "Aucune attribution requise (CC0)."


@dataclass(frozen=True)
class TrackInfo:
    track_id: str  # identifiant stable = nom de fichier
    filename: str
    title: str
    artist: str
    duration: float | None  # secondes (indicative)
    mood: str
    tags: tuple[str, ...]
    license: str
    license_name: str
    license_url: str
    source: str
    attribution: str
    available: bool
    vocals: str = "unknown"  # confirmed | instrumental | unknown
    language: str = "unknown"  # fr, en, instrumental, unknown


# Catalogue statique (source de vérité = src/public/music + CREDITS.txt)
_CATALOG: dict[str, TrackInfo] = {
    "lovely-piano.mp3": TrackInfo(
        track_id="lovely-piano.mp3", filename="lovely-piano.mp3",
        title="Lovely Piano Song", artist="Kevin MacLeod / FreePD",
        duration=120.0, mood="calm", tags=("piano", "romance", "doux"),
        license=LICENSE_CC0, license_name=LICENSE_NAME, license_url=LICENSE_URL,
        source=LICENSE_SOURCE, attribution=LICENSE_ATTRIBUTION, available=True,
        vocals="instrumental", language="instrumental",
    ),
    "calm-piano.mp3": TrackInfo(
        track_id="calm-piano.mp3", filename="calm-piano.mp3",
        title="Calm Sketch for Piano", artist="Kevin MacLeod / FreePD",
        duration=120.0, mood="calm", tags=("piano", "calme", "zoned"),
        license=LICENSE_CC0, license_name=LICENSE_NAME, license_url=LICENSE_URL,
        source=LICENSE_SOURCE, attribution=LICENSE_ATTRIBUTION, available=True,
        vocals="instrumental", language="instrumental",
    ),
    "infinite-peace.mp3": TrackInfo(
        track_id="infinite-peace.mp3", filename="infinite-peace.mp3",
        title="Infinite Peace", artist="Kevin MacLeod / FreePD",
        duration=120.0, mood="calm", tags=("piano", "paisible"),
        license=LICENSE_CC0, license_name=LICENSE_NAME, license_url=LICENSE_URL,
        source=LICENSE_SOURCE, attribution=LICENSE_ATTRIBUTION, available=True,
        vocals="instrumental", language="instrumental",
    ),
    "nostalgia-piano.mp3": TrackInfo(
        track_id="nostalgia-piano.mp3", filename="nostalgia-piano.mp3",
        title="Nostalgic Piano", artist="Kevin MacLeod / FreePD",
        duration=120.0, mood="calm", tags=("piano", "nostalgie", "romance"),
        license=LICENSE_CC0, license_name=LICENSE_NAME, license_url=LICENSE_URL,
        source=LICENSE_SOURCE, attribution=LICENSE_ATTRIBUTION, available=True,
        vocals="instrumental", language="instrumental",
    ),
    "city-sunshine.mp3": TrackInfo(
        track_id="city-sunshine.mp3", filename="city-sunshine.mp3",
        title="City Sunshine", artist="Kevin MacLeod / FreePD",
        duration=120.0, mood="energetic", tags=("upbeat", "été", "énergie"),
        license=LICENSE_CC0, license_name=LICENSE_NAME, license_url=LICENSE_URL,
        source=LICENSE_SOURCE, attribution=LICENSE_ATTRIBUTION, available=True,
        vocals="instrumental", language="instrumental",
    ),
    "happy-ukulele.mp3": TrackInfo(
        track_id="happy-ukulele.mp3", filename="happy-ukulele.mp3",
        title="Happy Whistling Ukulele", artist="Kevin MacLeod / FreePD",
        duration=120.0, mood="energetic", tags=("upbeat", "joyeux", "léger"),
        license=LICENSE_CC0, license_name=LICENSE_NAME, license_url=LICENSE_URL,
        source=LICENSE_SOURCE, attribution=LICENSE_ATTRIBUTION, available=True,
        vocals="instrumental", language="instrumental",
    ),
    "nomadic-sunset.mp3": TrackInfo(
        track_id="nomadic-sunset.mp3", filename="nomadic-sunset.mp3",
        title="Nomadic Sunset", artist="Kevin MacLeod / FreePD",
        duration=128.0, mood="calm", tags=("world", "voyage", "aventure"),
        license=LICENSE_CC0, license_name=LICENSE_NAME, license_url=LICENSE_URL,
        source=LICENSE_SOURCE, attribution=LICENSE_ATTRIBUTION, available=True,
        vocals="instrumental", language="instrumental",
    ),
    "space-ambience.mp3": TrackInfo(
        track_id="space-ambience.mp3", filename="space-ambience.mp3",
        title="Space Ambience", artist="Kevin MacLeod / FreePD",
        duration=180.0, mood="calm", tags=("electronic", "ambiance", "espace"),
        license=LICENSE_CC0, license_name=LICENSE_NAME, license_url=LICENSE_URL,
        source=LICENSE_SOURCE, attribution=LICENSE_ATTRIBUTION, available=True,
        vocals="instrumental", language="instrumental",
    ),
    "mysterious-lights.mp3": TrackInfo(
        track_id="mysterious-lights.mp3", filename="mysterious-lights.mp3",
        title="Mysterious Lights", artist="Kevin MacLeod / FreePD",
        duration=120.0, mood="energetic", tags=("ambiance", "intense", "mystère"),
        license=LICENSE_CC0, license_name=LICENSE_NAME, license_url=LICENSE_URL,
        source=LICENSE_SOURCE, attribution=LICENSE_ATTRIBUTION, available=True,
        vocals="instrumental", language="instrumental",
    ),
}

_ENERGETIC_IDS = [tid for tid, t in _CATALOG.items() if t.mood == "energetic"]
_CALM_IDS = [tid for tid, t in _CATALOG.items() if t.mood == "calm"]
_ALL_IDS = list(_CATALOG.keys())


def resolve_music_dir() -> Optional[Path]:
    for p in _MUSIC_DIR_CANDIDATES:
        try:
            if p.is_dir():
                return p
        except Exception:
            continue
    return None


def resolve_track_path(track_id: str) -> Optional[Path]:
    # Résout le chemin interne d'une piste (usage serveur uniquement, ne pas exposer).
    nas_path = resolve_library_track_path(track_id)
    if nas_path:
        return nas_path
    info = _CATALOG.get(track_id)
    if not info:
        return None
    base = resolve_music_dir()
    if not base:
        return None
    path = (base / info.filename).resolve()
    try:
        if not str(path).startswith(str(base.resolve())):
            return None
        if path.is_file():
            return path
    except Exception:
        return None
    return None
    base = resolve_music_dir()
    if not base:
        return None
    path = (base / info.filename).resolve()
    try:
        if not str(path).startswith(str(base.resolve())):
            return None
        if path.is_file():
            return path
    except Exception:
        return None
    return None


def get_track(track_id: str) -> Optional[TrackInfo]:
    t = _CATALOG.get(track_id)
    if t:
        return t
    nas = get_library_track(track_id)
    if not nas:
        return None
    return TrackInfo(
        track_id=nas["track_id"], filename=Path(str(nas["track_id"][4:])).name,
        title=nas.get("title") or "Musique", artist=nas.get("artist") or "Bibliothèque locale",
        duration=nas.get("duration"), mood=nas.get("mood") or "energetic", tags=tuple(nas.get("tags") or []),
        license=nas.get("license") or "owner-library", license_name=nas.get("license_name") or "Bibliothèque locale",
        license_url=nas.get("license_url"), source=nas.get("source_label") or "Bibliothèque locale (NAS)",
        attribution=nas.get("attribution") or "Bibliothèque locale propriétaire", available=True,
        vocals=nas.get("vocals") or "confirmed", language=nas.get("language") or "fr",
    )


def list_tracks() -> list[dict[str, Any]]:
    """Catalogue exposable (sans chemins internes)."""
    out = []
    base = resolve_music_dir()
    for t in _CATALOG.values():
        available = bool(base and (base / t.filename).is_file())
        out.append({
            "track_id": t.track_id,
            "title": t.title,
            "artist": t.artist,
            "duration": t.duration,
            "mood": t.mood,
            "tags": list(t.tags),
            "license": t.license,
            "license_name": t.license_name,
            "license_url": t.license_url,
            "attribution": t.attribution,
            "source": t.source,
            "url": f"{PUBLIC_MUSIC_URL_PREFIX}/{t.filename}",
            "available": available,
            "vocals": t.vocals,
            "language": t.language,
        })
    return out


def _probe_duration_seconds(path: Path) -> Optional[float]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        res = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=10,
        )
        if res.returncode == 0:
            return float(res.stdout.strip())
    except Exception:
        return None
    return None


def _mood_for_context(activity: Any = None, tone: str | None = None) -> tuple[str, str]:
    """Retourne (mood, raison) selon activité/ton (heuristique)."""
    tone_l = (tone or "").lower()
    # Ton éditorial prioritaire si explicite
    if any(k in tone_l for k in ("humor", "fun", "léger", "decale", "décal")):
        return "energetic", "ton léger/décalé"
    if any(k in tone_l for k in ("epique", "épique", "cinema", "cinéma", "exploit", "motivant")):
        return "energetic", "ton épique/motivant"
    if any(k in tone_l for k in ("calm", "zen", "recup", "récup", "longue")):
        return "calm", "ton calme/progressif"

    dist_km = 0.0
    elev = 0.0
    dur = 0.0
    sport_type = ""
    if activity is not None:
        dist_km = (getattr(activity, "distance_m", None) or 0) / 1000.0
        elev = float(getattr(activity, "elevation_gain_m", None) or 0)
        dur = float(getattr(activity, "duration_seconds", None) or 0)
        sport_type = (getattr(activity, "sport_type", None) or "").lower()

    if "trail" in sport_type and (elev >= 300 or dist_km >= 10):
        return "energetic", "trail engagé (dénivelé/distance)"
    if dist_km >= 15 or elev >= 500 or dur >= 5400:
        return "energetic", "effort long/intense"
    if dist_km > 0 or dur > 0:
        # allure/effort modéré -> calme inspirant par défaut
        return "calm", "sortie modérée/inspirante"
    return "calm", "ambiance par défaut"


def select_track(
    activity: Any = None,
    tone: str | None = None,
    existing: dict[str, Any] | None = None,
    force: bool = False,
    exclude_track_ids: set[str] | list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Sélectionne une piste (intelligente + aléatoire) et retourne une config enrichie.

    - Si une piste valide est déjà sélectionnée et force=False : conservée (persistée).
    - Si force=True : nouvelle sélection (régénération volontaire).
    - exclude_track_ids : pistes à éviter (ex. utilisées récemment).
    """
    existing = existing or {}
    existing_id = existing.get("track_id") or existing.get("track")
    if not force and existing_id and existing_id in _CATALOG:
        # Conserver la sélection existante en complétant les champs manquants
        info = _CATALOG[existing_id]
        return normalize_audio_config({**_base_config(info, "conservée (persistée)"), **existing, "track_id": info.track_id, "track": info.track_id})
    if not force and existing_id and isinstance(existing_id, str) and existing_id.startswith("nas:"):
        nas = get_library_track(existing_id)
        if nas:
            return normalize_audio_config({**nas, **existing, "track_id": nas["track_id"], "track": nas["track_id"], "enabled": existing.get("enabled", True)})

    mood, reason = _mood_for_context(activity, tone)
    pool = _ENERGETIC_IDS if mood == "energetic" else _CALM_IDS
    pool = [tid for tid in pool if tid in _CATALOG]
    if not pool:
        pool = list(_ALL_IDS)

    excluded = {str(t) for t in (exclude_track_ids or []) if str(t) in _CATALOG}
    filtered = [tid for tid in pool if tid not in excluded]
    if not filtered:
        filtered = [tid for tid in _ALL_IDS if tid not in excluded]
    if not filtered:
        filtered = pool  # dernier recours : éviter l'échec si tout est exclu

    # Paroles françaises OBLIGATOIRES : préférer piste francophone confirmée du catalogue embarqué.
    # Sinon fallback sur bibliothèque locale NAS (owner-curated, validée propriétaire).
    french_vocal = [
        tid for tid in filtered
        if _CATALOG[tid].language == "fr" and _CATALOG[tid].vocals == "confirmed"
    ]
    if not french_vocal:
        french_vocal = [
            tid for tid in _ALL_IDS
            if tid not in excluded
            and _CATALOG[tid].language == "fr"
            and _CATALOG[tid].vocals == "confirmed"
        ]
    if french_vocal:
        chosen_id = random.choice(french_vocal)
        info = _CATALOG[chosen_id]
        selection_reason = f"{reason}; humeur={mood}; sélection aléatoire contrôlée; paroles françaises obligatoires"
        if excluded:
            selection_reason += "; exclusion récents"
        return _base_config(info, selection_reason)

    library = list_library_tracks()
    lib_ids = [t["track_id"] for t in library if t.get("track_id")]
    lib_filtered = [tid for tid in lib_ids if tid not in excluded]
    if not lib_filtered:
        lib_filtered = lib_ids
    if lib_filtered:
        chosen_id = random.choice(lib_filtered)
        chosen = next((t for t in library if t.get("track_id") == chosen_id), None)
        if chosen:
            selection_reason = f"{reason}; sélection aléatoire bibliothèque locale NAS (fallback owner-curated)"
            if excluded:
                selection_reason += "; exclusion récents"
            return {
                "source": "library_local_nas",
                "track_id": chosen["track_id"],
                "track": chosen["track_id"],
                "title": chosen.get("title"),
                "artist": chosen.get("artist"),
                "url": chosen.get("url"),
                "duration": chosen.get("duration"),
                "volume": 1.0,
                "fade_in": 0.0,
                "fade_out": 0.0,
                "enabled": True,
                "license": chosen.get("license") or "owner-library",
                "license_name": chosen.get("license_name") or "Bibliothèque locale (propriétaire)",
                "license_url": chosen.get("license_url"),
                "attribution": chosen.get("attribution") or "Bibliothèque locale propriétaire",
                "source_label": chosen.get("source_label") or "Bibliothèque locale (NAS)",
                "vocals": "confirmed",
                "language": "fr",
                "selection_reason": selection_reason,
                "selected_at": datetime.now(timezone.utc).isoformat(),
                "embedded": False,
                "audio_status": "selected",
            }

    return {
        "source": "library_local",
        "enabled": False,
        "track_id": None,
        "track": None,
        "title": None,
        "artist": None,
        "url": None,
        "duration": None,
        "volume": 1.0,
        "fade_in": 0.0,
        "fade_out": 0.0,
        "license": None,
        "license_name": None,
        "license_url": None,
        "attribution": None,
        "source_label": None,
        "vocals": "confirmed",
        "language": "fr",
        "selection_reason": f"{reason}; aucune musique locale disponible (catalogue/NAS)",
        "selected_at": datetime.now(timezone.utc).isoformat(),
        "embedded": False,
        "audio_status": "unavailable",
    }


def _base_config(info: TrackInfo, selection_reason: str) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    # Tentative de durée réelle (best-effort, serveur uniquement)
    duration = info.duration
    path = resolve_track_path(info.track_id)
    probed = _probe_duration_seconds(path) if path else None
    if probed:
        duration = probed
    return {
        "source": "library_local",
        "track_id": info.track_id,
        "track": info.track_id,  # compat existante
        "title": info.title,
        "artist": info.artist,
        "url": f"{PUBLIC_MUSIC_URL_PREFIX}/{info.filename}",
        # pas de file_path interne exposé
        "duration": duration,
        "volume": 1.0,
        "fade_in": 0.0,
        "fade_out": 0.0,
        "enabled": True,
        "license": info.license,
        "license_name": info.license_name,
        "license_url": info.license_url,
        "attribution": info.attribution,
        "source_label": info.source,
        "vocals": info.vocals,
        "language": info.language,
        "selection_reason": selection_reason,
        "selected_at": now,
        "embedded": False,
        "audio_status": "selected",  # selected | integrated | rendering | ready | error
    }


def normalize_audio_config(cfg: dict[str, Any] | None) -> dict[str, Any]:
    """Normalise une config audio pour exposition (sans chemins internes)."""
    if not isinstance(cfg, dict):
        return {}
    out = dict(cfg)
    # Ne jamais exposer de chemin interne
    out.pop("file_path", None)
    out.pop("path", None)
    # Garantir champs essentiels si track connu
    tid = out.get("track_id") or out.get("track")
    if tid and tid in _CATALOG:
        info = _CATALOG[tid]
        out.setdefault("source", "library_local")
        out.setdefault("track_id", info.track_id)
        out.setdefault("track", info.track_id)
        out.setdefault("title", info.title)
        out.setdefault("artist", info.artist)
        out.setdefault("url", f"{PUBLIC_MUSIC_URL_PREFIX}/{info.filename}")
        out.setdefault("duration", info.duration)
        out.setdefault("license", info.license)
        out.setdefault("license_name", info.license_name)
        out.setdefault("license_url", info.license_url)
        out.setdefault("attribution", info.attribution)
        out.setdefault("source_label", info.source)
        out.setdefault("vocals", info.vocals)
        out.setdefault("language", info.language)
    elif tid and isinstance(tid, str) and tid.startswith("nas:"):
        nas = get_library_track(tid)
        if nas:
            for k in ("source","track_id","track","title","artist","url","duration","license","license_name","license_url","attribution","source_label","vocals","language"):
                if k == "track":
                    out.setdefault("track", nas.get("track_id"))
                else:
                    out.setdefault(k, nas.get(k))
        else:
            out.setdefault("source", "library_local_nas")
    out.setdefault("enabled", True)
    out.setdefault("volume", 1.0)
    out.setdefault("fade_in", 0.0)
    out.setdefault("fade_out", 0.0)
    out.setdefault("embedded", False)
    out.setdefault("audio_status", "selected")
    return out




async def get_recently_used_track_ids(db, athlete_id: int, days: int = 15) -> set[str]:
    """Retourne les track_id locaux utilisés dans les publications récentes (fenêtre glissante)."""
    if not db or not athlete_id:
        return set()
    try:
        from sqlalchemy import select
        from app.models.sport import SportPublication
    except Exception:
        return set()

    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, int(days)))
    try:
        result = await db.execute(
            select(SportPublication.design, SportPublication.updated_at, SportPublication.created_at)
            .where(SportPublication.athlete_id == athlete_id)
            .order_by(SportPublication.updated_at.desc())
            .limit(200)
        )
        rows = result.all()
    except Exception:
        return set()

    used: set[str] = set()
    for design, updated_at, created_at in rows:
        ts = updated_at or created_at
        if ts is None:
            continue
        if ts.tzinfo is None:
            # comparer en naive UTC si nécessaire
            if ts < cutoff.replace(tzinfo=None):
                continue
        else:
            if ts < cutoff:
                continue
        if not isinstance(design, dict):
            continue
        audio = design.get("audio")
        if not isinstance(audio, dict):
            continue
        track_id = audio.get("track_id") or audio.get("track")
        if isinstance(track_id, str) and (track_id in _CATALOG or track_id.startswith("nas:")):
            used.add(track_id)
    return used
def ensure_audio_config(
    design: dict[str, Any] | None,
    activity: Any = None,
    tone: str | None = None,
    force: bool = False,
    exclude_track_ids: set[str] | list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Retourne un design mis à jour avec une config audio valide/persistée."""
    design = dict(design or {})
    current = design.get("audio") if isinstance(design.get("audio"), dict) else {}
    selected = select_track(activity=activity, tone=tone, existing=current, force=force, exclude_track_ids=exclude_track_ids)
    design["audio"] = normalize_audio_config(selected)
    return design
