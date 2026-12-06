"""Orchestration du montage (analyse -> narration -> plan)."""
from __future__ import annotations

from typing import Any

from .analyzer import analyze_photos
from .narrative import order_for_story
from .planner import build_scene_plans


def _snap_duration_to_beats(duration_s: float, bpm: float, min_s: float = 1.5, max_s: float = 3.0) -> float:
    if not bpm or bpm <= 0:
        return duration_s
    beat = 60.0 / float(bpm)
    # prefer 2 or 4 beats per scene, choose closest
    candidates = [beat * n for n in (1, 2, 3, 4, 6, 8)]
    candidates = [c for c in candidates if min_s <= c <= max_s]
    if not candidates:
        return duration_s
    return min(candidates, key=lambda c: (abs(c - duration_s), c))


def build_montage_plan(
    *,
    photos: list[Any],
    photo_ids: list[int],
    seg_dur: float,
    style: str | None,
    seed: int,
    respect_manual_order: bool = False,
    stats: dict[str, Any] | None = None,
    title: str | None = None,
    signature: str = "#Jepepagtrail",
    base_color: str = "natural",
    music_bpm: float | None = None,
):
    """Retourne (ordered_photo_ids, scene_plans, analysis_dicts)."""
    # analyse (réutilise métadonnées Photo) ; conserve tous les IDs demandés.
    from .models import PhotoAnalysis
    analyses = analyze_photos(photos) if photos else []
    analyses_by_id = {int(a.photo_id): a for a in analyses}
    full: list[PhotoAnalysis] = []
    for i, pid in enumerate(photo_ids):
        a = analyses_by_id.get(int(pid))
        if a is None:
            a = PhotoAnalysis(photo_id=int(pid), index=i)
        else:
            a.index = i
        full.append(a)
    analyses = order_for_story(full, respect_manual=respect_manual_order) if full else []
    ordered_ids = [a.photo_id for a in analyses] if analyses else list(photo_ids)
    roles = [a.role for a in analyses] if analyses else ["action"] * len(ordered_ids)

    overlays_by_index: dict[int, list[dict[str, Any]]] = {}
    # Overlay final (bilan sportif) sur la dernière photo
    if ordered_ids:
        last = len(ordered_ids) - 1
        lines: list[str] = []
        if title:
            lines.append(str(title))
        if stats:
            parts = []
            # Accept both structured keys and preformatted keys from _sport_stats_from_activity
            dist = stats.get("distance") or (f"{stats.get('distance_km')} km" if stats.get("distance_km") is not None else None)
            dur = stats.get("duration_text") or stats.get("duree") or stats.get("duration")
            dplus = stats.get("denivele") or (f"D+ {stats.get('dplus_m')} m" if stats.get("dplus_m") is not None else None)
            if dist:
                parts.append(str(dist))
            if dur:
                parts.append(str(dur))
            if dplus:
                parts.append(str(dplus))
            if parts:
                lines.append(" - ".join(parts))
            loc = stats.get("location_name") or stats.get("location")
            if loc:
                lines.append(str(loc))
        lines.append(signature)
        # Derni?re sc?ne: stats + signature (sans r?p?ter le titre pour ?viter superposition)
        outro_lines = [l for l in lines[1:] if l] if (title and lines and lines[0] == str(title)) else [l for l in lines if l]
        overlays_by_index[last] = [
            {"text": line, "role": "body", "fontsize": 42 if i == 0 else 36}
            for i, line in enumerate(outro_lines)
        ]
        # Titre intro uniquement sur la premi?re sc?ne (pas de doublon)
    if ordered_ids and title:
        overlays_by_index[0] = [{"text": str(title), "role": "title", "fontsize": 54}]

    # Beat-sync: quantize duration per scene to BPM grid when provided
    snapped_seg_dur = _snap_duration_to_beats(seg_dur, music_bpm) if (music_bpm and len(ordered_ids) > 1) else seg_dur
    snapped_seg_dur = min(float(snapped_seg_dur), 3.0)

    plans = build_scene_plans(
        photo_ids=ordered_ids,
        seg_dur=snapped_seg_dur,
        style=style,
        seed=seed,
        roles=roles,
        overlays_by_index=overlays_by_index,
        base_color=base_color,
    )
    return ordered_ids, plans, [a.to_dict() for a in analyses]
