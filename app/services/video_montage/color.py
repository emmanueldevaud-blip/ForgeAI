"""Profils colorimétriques FFmpeg (légers, sans LUT obligatoire)."""
from __future__ import annotations

# Chaque profil retourne un filtre ffmpeg (sans le scale/crop de base).
# Objectif: rendu naturel, pas de filtre identique aveugle.
PROFILES: dict[str, str] = {
    "natural": "eq=contrast=1.03:saturation=1.05:gamma=1.0",
    "cinematic": "curves=preset=medium_contrast,eq=contrast=1.06:saturation=0.98:gamma=1.02",
    "warm": "colortemperature=temperature=5600,eq=contrast=1.04:saturation=1.08",
    "cool": "colortemperature=temperature=7000,eq=contrast=1.03:saturation=0.96",
    "vivid": "eq=contrast=1.10:saturation=1.18:gamma=0.98",
    "matte": "curves=preset=lighter,eq=contrast=0.95:saturation=0.90:gamma=1.05",
}


def profile_for_role(role: str, base: str = "natural") -> str:
    # légère adaptation par rôle, garde la cohérence globale
    role_map = {
        "intro": "cinematic",
        "departure": "natural",
        "action": "vivid" if base in ("vivid", "natural") else base,
        "difficulty": "cinematic",
        "climax": "warm",
        "outro": "cinematic",
    }
    chosen = role_map.get(role, base)
    if chosen not in PROFILES:
        chosen = "natural"
    return chosen


def color_filter(profile: str) -> str:
    return PROFILES.get(profile, PROFILES["natural"])
