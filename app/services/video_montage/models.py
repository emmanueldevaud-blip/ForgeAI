"""Modèles de données du montage cinématique (persistés dans design.montage)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


FORMATS = {
    "reel_9_16": {"width": 1080, "height": 1920, "label": "Reel 9:16"},
    "story_9_16": {"width": 1080, "height": 1920, "label": "Story 9:16"},
    "landscape_16_9": {"width": 1920, "height": 1080, "label": "Paysage 16:9"},
}


@dataclass
class PhotoAnalysis:
    photo_id: int
    index: int = 0
    taken_at: str | None = None
    width: int | None = None
    height: int | None = None
    has_gps: bool = False
    face_count: int = 0
    score: float = 0.0
    role: str = "action"  # intro|departure|action|difficulty|climax|outro
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "photo_id": self.photo_id,
            "index": self.index,
            "taken_at": self.taken_at,
            "width": self.width,
            "height": self.height,
            "has_gps": self.has_gps,
            "face_count": self.face_count,
            "score": self.score,
            "role": self.role,
            "tags": self.tags,
        }


@dataclass
class Scene:
    photo_id: int
    order: int
    duration_s: float
    motion: str
    transition: str
    transition_dur: float
    color_profile: str = "natural"
    role: str = "action"
    overlays: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "photo_id": self.photo_id,
            "order": self.order,
            "duration_s": self.duration_s,
            "motion": self.motion,
            "transition": self.transition,
            "transition_dur": self.transition_dur,
            "color_profile": self.color_profile,
            "role": self.role,
            "overlays": self.overlays,
        }
