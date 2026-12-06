"""Construction des commandes FFmpeg pour les segments de montage (sans doublon)."""

from __future__ import annotations

from pathlib import Path

from .color import color_filter


def build_base_vf(width: int, height: int) -> str:
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},"
        "format=yuv420p"
    )


def build_motion_vf(
    *,
    motion: str,
    width: int,
    height: int,
    fps: int,
    duration_s: float,
    zoom_rate: float = 0.0015,
    zoom_max: float = 1.12,
) -> str:
    base = build_base_vf(width, height)
    frames = max(1, int(duration_s * fps))
    # zoompan: z évolue par frame, d = nb frames, s = taille sortie.
    # Expressions FFmpeg: on/frames donne une progression 0->1.
    if motion == "zoom_in":
        return f"{base},zoompan=z='min(zoom+{zoom_rate},{zoom_max})':d={frames}:s={width}x{height}:fps={fps}"
    if motion == "zoom_out":
        # démarre zoomé puis revient
        return f"{base},zoompan=z='if(eq(on,1),{zoom_max},max(zoom-{zoom_rate},1.0))':d={frames}:s={width}x{height}:fps={fps}"
    if motion == "pan_left":
        return f"{base},zoompan=z='{zoom_max}':x='(iw-iw/zoom)*(1-on/{frames})':y='(ih-ih/zoom)/2':d={frames}:s={width}x{height}:fps={fps}"
    if motion == "pan_right":
        return f"{base},zoompan=z='{zoom_max}':x='(iw-iw/zoom)*(on/{frames})':y='(ih-ih/zoom)/2':d={frames}:s={width}x{height}:fps={fps}"
    if motion == "pan_up":
        return f"{base},zoompan=z='{zoom_max}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*(1-on/{frames})':d={frames}:s={width}x{height}:fps={fps}"
    if motion == "pan_down":
        return f"{base},zoompan=z='{zoom_max}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*(on/{frames})':d={frames}:s={width}x{height}:fps={fps}"
    if motion == "hflip":
        return f"{base},hflip"
    # static
    return base


def _sanitize_drawtext_text(text: str) -> str:
    # Retire les emoji/symboles non rendus par les polices DejaVu (?vite les '?'/carr?s).
    import re as _re
    cleaned = "".join(
        ch for ch in text
        if ord(ch) < 0x10000 and not (0x2600 <= ord(ch) <= 0x27BF) and ch not in "\uFE0E\uFE0F\u200D"
    )
    cleaned = _re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def _escape_drawtext(text: str) -> str:
    # ffmpeg drawtext escaping (filtergraph-safe)
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "'\\\\''")
        .replace("%", "\\%")
        .replace(";", "\\;")
        .replace("[", "\\[")
        .replace("]", "\\]")
        .replace("\n", "\\n")
    )


def build_drawtext_filters(
    overlays: list[dict],
    *,
    width: int,
    height: int,
) -> list[str]:
    """Construit des filtres drawtext simples (lisibles, safe-zone)."""
    filters: list[str] = []
    if not overlays:
        return filters
    # positionnement vertical de base : bas de l'écran, pile vers le haut
    base_y = height - int(height * 0.12)
    line_h = max(36, int(height * 0.035))
    for i, ov in enumerate(overlays):
        text = _sanitize_drawtext_text(str(ov.get("text") or "")).strip()
        if not text:
            continue
        role = str(ov.get("role") or "body")
        fontsize = int(ov.get("fontsize") or (54 if role == "title" else 38))
        fontcolor = str(ov.get("fontcolor") or "white")
        y = int(ov.get("y") or (base_y - i * line_h))
        x = str(ov.get("x") or "(w-text_w)/2")
        box = int(ov.get("box", 1))
        boxcolor = str(ov.get("boxcolor") or "black@0.35")
        boxborderw = int(ov.get("boxborderw") or 18)
        enable = str(ov.get("enable") or "").strip()
        alpha = ov.get("alpha")
        font = str(ov.get("font") or "").strip()
        # Windows ffmpeg accepts fontfile path; keep optional.
        parts = [
            f"drawtext=text='{_escape_drawtext(text)}'",
            f"fontsize={fontsize}",
            f"fontcolor={fontcolor}",
            f"x={x}",
            f"y={y}",
        ]
        if font:
            # escape colon for ffmpeg filter
            font_escaped = font.replace("\\", "/").replace(":", "\\:")
            parts.append(f"fontfile='{font_escaped}'")
        if box:
            parts.append(f"box=1:boxcolor={boxcolor}:boxborderw={boxborderw}")
        if enable:
            parts.append(f"enable='{_escape_drawtext(enable)}'")
        if alpha is not None:
            parts.append(f"alpha={alpha}")
        filters.append(":".join(parts))
    return filters


def build_photo_segment_command(
    *,
    ffmpeg: str,
    input_path: Path,
    output_path: Path,
    duration_s: float,
    width: int,
    height: int,
    fps: int,
    motion: str,
    zoom_rate: float = 0.0015,
    zoom_max: float = 1.12,
    color_profile: str | None = None,
    overlays: list[dict] | None = None,
) -> list[str]:
    vf = build_motion_vf(
        motion=motion,
        width=width,
        height=height,
        fps=fps,
        duration_s=duration_s,
        zoom_rate=zoom_rate,
        zoom_max=zoom_max,
    )
    # color grading (subtil, par scène)
    if color_profile:
        vf = f"{vf},{color_filter(color_profile)}"
    # overlays texte
    for dt in build_drawtext_filters(overlays or [], width=width, height=height):
        vf = f"{vf},{dt}"
    return [
        ffmpeg, "-y",
        "-loop", "1",
        "-t", str(duration_s),
        "-i", str(input_path),
        "-vf", vf,
        "-r", str(fps),
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-tune", "stillimage",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(output_path),
    ]
