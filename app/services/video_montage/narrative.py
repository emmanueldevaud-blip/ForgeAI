"""Narration/ordonnancement du montage."""
from __future__ import annotations

from .models import PhotoAnalysis

# Rôles narratifs par position
ROLES = ["intro", "departure", "action", "difficulty", "climax", "outro"]


def assign_roles(analyses: list[PhotoAnalysis]) -> list[PhotoAnalysis]:
    n = len(analyses)
    if n == 0:
        return analyses
    for i, a in enumerate(analyses):
        if n == 1:
            a.role = "climax"
        elif i == 0:
            a.role = "intro"
        elif i == n - 1:
            a.role = "outro"
        else:
            # distribute middle roles
            pos = i / max(1, n - 1)
            if pos < 0.25:
                a.role = "departure"
            elif pos < 0.6:
                a.role = "action"
            elif pos < 0.8:
                a.role = "difficulty"
            else:
                a.role = "climax"
    # pick a climax as the highest-score middle photo when possible
    if n >= 3:
        middle = list(range(1, n - 1))
        best = max(middle, key=lambda idx: (analyses[idx].score, -idx))
        analyses[best].role = "climax"
    return analyses


def order_for_story(analyses: list[PhotoAnalysis], *, respect_manual: bool = False) -> list[PhotoAnalysis]:
    """Ordonne les photos pour raconter une histoire.

    - si respect_manual: conserve l'ordre fourni.
    - sinon: tri par taken_at quand disponible, puis assigne les rôles.
    """
    items = list(analyses)
    if not respect_manual:
        def key(a: PhotoAnalysis):
            # taken_at iso sorts lexicographically; fallback to original index
            return (a.taken_at or "9999", a.index)
        items.sort(key=key)
        # reindex
        for i, a in enumerate(items):
            a.index = i
    assign_roles(items)
    return items
