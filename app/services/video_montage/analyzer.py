"""Analyse légère des photos pour le montage (réutilise les métadonnées existantes)."""
from __future__ import annotations

from typing import Any

from .models import PhotoAnalysis


def analyze_photos(photos: list[Any]) -> list[PhotoAnalysis]:
    """Construit une analyse simple à partir des objets Photo (sans recalcul IA)."""
    result: list[PhotoAnalysis] = []
    total = len(photos)
    for i, p in enumerate(photos):
        taken = None
        taken_at = getattr(p, "taken_at", None)
        if taken_at is not None:
            try:
                taken = taken_at.isoformat()
            except Exception:
                taken = str(taken_at)
        width = getattr(p, "width", None)
        height = getattr(p, "height", None)
        has_gps = bool(getattr(p, "gps_latitude", None) and getattr(p, "gps_longitude", None))
        # face_count/quality: best-effort from already-loaded attrs if present
        face_count = 0
        try:
            faces = p.__dict__.get("faces")
        except Exception:
            faces = None
        if isinstance(faces, list):
            face_count = len(faces)
        # simple score: prefer sharp/landscape-ish, gps bonus, faces bonus
        score = 0.5
        if width and height:
            ratio = width / max(1, height)
            if ratio >= 1.2:
                score += 0.15  # landscape
            elif 0.8 <= ratio <= 1.2:
                score += 0.05
        if has_gps:
            score += 0.1
        if face_count > 0:
            score += 0.05
        # slight position bias so first/last keep narrative anchors
        if i == 0 or i == total - 1:
            score += 0.05
        tags: list[str] = []
        if face_count == 1:
            tags.append("portrait")
        elif face_count > 1:
            tags.append("groupe")
        if width and height and width >= height:
            tags.append("paysage")
        if has_gps:
            tags.append("gps")
        result.append(
            PhotoAnalysis(
                photo_id=int(getattr(p, "id")),
                index=i,
                taken_at=taken,
                width=width,
                height=height,
                has_gps=has_gps,
                face_count=face_count,
                score=round(min(score, 1.0), 3),
                tags=tags,
            )
        )
    return result
