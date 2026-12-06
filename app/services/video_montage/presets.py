"""Presets de montage vidéo (sans doublon avec le renderer existant)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MontageStylePreset:
    name: str
    transition: str = "fade"
    transition_dur: float = 0.5
    # motion kind: static | zoom_in | zoom_out | pan_left | pan_right | pan_up | pan_down | parallax | hflip
    motions: tuple[str, ...] = ("zoom_in",)
    zoom_rate: float = 0.0015
    zoom_max: float = 1.12


PRESETS: dict[str, MontageStylePreset] = {
    # Presets existants (compat comportement render_sport_companion_video)
    "performance": MontageStylePreset(name="performance", transition="fade", transition_dur=0.5, motions=("zoom_in", "pan_right", "zoom_out"), zoom_rate=0.0012, zoom_max=1.10),
    "cinematique": MontageStylePreset(name="cinematique", transition="fade", transition_dur=0.8, motions=("zoom_in", "pan_left", "parallax", "zoom_out"), zoom_rate=0.0015, zoom_max=1.12),
    "dynamique": MontageStylePreset(name="dynamique", transition="fade", transition_dur=0.25, motions=("zoom_in",), zoom_rate=0.004, zoom_max=1.18),
    "humour": MontageStylePreset(name="humour", transition="fade", transition_dur=0.35, motions=("hflip",)),
    # Nouveaux presets (Phase 1+)
    "trail_epique": MontageStylePreset(name="trail_epique", transition="fadeblack", transition_dur=0.6, motions=("zoom_in", "pan_right", "parallax", "zoom_out", "pan_left"), zoom_rate=0.0018, zoom_max=1.14),
    "souvenir_calme": MontageStylePreset(name="souvenir_calme", transition="fade", transition_dur=0.9, motions=("zoom_in", "pan_left", "zoom_out"), zoom_rate=0.0008, zoom_max=1.08),
}


def get_preset(style: str | None) -> MontageStylePreset:
    key = str(style or "performance").lower().strip()
    return PRESETS.get(key, PRESETS["performance"])
