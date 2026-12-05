"""Helper pour rendu parallax 2.5D (optionnel)."""
from __future__ import annotations

from pathlib import Path

from .color import color_filter
from .renderer_ffmpeg import build_drawtext_filters


def build_parallax_segment_command(
    *,
    ffmpeg: str,
    input_path: Path,
    mask_path: Path,
    output_path: Path,
    duration_s: float,
    width: int,
    height: int,
    fps: int,
    zoom_max: float = 1.10,
    color_profile: str | None = None,
    overlays: list[dict] | None = None,
) -> list[str]:
    frames = max(1, int(duration_s * fps))
    # Fond: zoom lent + flou léger
    bg = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
        f"zoompan=z='min(zoom+0.0008,{zoom_max})':d={frames}:s={width}x{height}:fps={fps},"
        f"gblur=sigma=2,format=rgba[bg]"
    )
    # Masque: scale + zoom coordonné
    mk = (
        f"[1:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
        f"zoompan=z='min(zoom+0.0015,{min(zoom_max+0.06,1.2)})':d={frames}:s={width}x{height}:fps={fps},"
        f"format=gray[mask]"
    )
    # Sujet: scale + zoom plus marqué, alpha depuis masque
    fg = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
        f"zoompan=z='min(zoom+0.0018,{min(zoom_max+0.08,1.22)})':d={frames}:s={width}x{height}:fps={fps},"
        f"format=rgba[fg]"
    )
    tail = "[bg][fgm]overlay=0:0:format=auto,format=yuv420p"
    if color_profile:
        tail += f",{color_filter(color_profile)}"
    for dt in build_drawtext_filters(overlays or [], width=width, height=height):
        tail += f",{dt}"
    tail += "[v]"
    filt = (
        f"{bg};{mk};{fg};"
        f"[fg][mask]alphamerge[fgm];"
        f"{tail}"
    )
    return [
        ffmpeg, "-y",
        "-loop", "1", "-t", str(duration_s), "-i", str(input_path),
        "-loop", "1", "-t", str(duration_s), "-i", str(mask_path),
        "-filter_complex", filt,
        "-map", "[v]",
        "-r", str(fps),
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(output_path),
    ]
