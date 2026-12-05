"""Sélection du plan de montage (ordre/mouvements) - déterministe, sans doublon."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from .color import profile_for_role
from .presets import MontageStylePreset, get_preset


@dataclass
class ScenePlan:
    photo_id: int
    index: int
    duration_s: float
    motion: str
    transition: str
    transition_dur: float
    color_profile: str = "natural"
    role: str = "action"
    overlays: list[dict[str, Any]] = field(default_factory=list)


def pick_motion(preset: MontageStylePreset, index: int, seed: int) -> str:
    motions = preset.motions or ("static",)
    if len(motions) == 1:
        return motions[0]
    # déterministe mais non répétitif: rotation seedée
    rng = random.Random(f"{seed}:{index}")
    # éviter de répéter le même mouvement que l'index précédent quand possible
    choice = motions[index % len(motions)]
    if index > 0 and len(motions) > 1:
        prev = motions[(index - 1) % len(motions)]
        if choice == prev:
            # pick a different one deterministically
            candidates = [m for m in motions if m != prev] or [choice]
            choice = candidates[rng.randrange(len(candidates))]
    return choice


def build_scene_plans(
    *,
    photo_ids: list[int],
    seg_dur: float,
    style: str | None,
    seed: int,
    roles: list[str] | None = None,
    overlays_by_index: dict[int, list[dict[str, Any]]] | None = None,
    base_color: str = "natural",
) -> list[ScenePlan]:
    preset = get_preset(style)
    plans: list[ScenePlan] = []
    overlays_by_index = overlays_by_index or {}
    for i, pid in enumerate(photo_ids):
        role = (roles[i] if roles and i < len(roles) else "action")
        plans.append(
            ScenePlan(
                photo_id=pid,
                index=i,
                duration_s=seg_dur,
                motion=pick_motion(preset, i, seed),
                transition=preset.transition,
                transition_dur=min(float(preset.transition_dur), max(0.1, seg_dur / 2)),
                color_profile=profile_for_role(role, base=base_color),
                role=role,
                overlays=overlays_by_index.get(i, []),
            )
        )
    return plans
