"""Détourage optionnel du sujet pour effet 2.5D/parallax.

Fallback silencieux si aucune dépendance n'est disponible.
Cache les masques pour éviter les recalculs.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional
import hashlib


def _cache_path(image_path: Path, cache_dir: Path | None) -> Path | None:
    if cache_dir is None:
        return None
    try:
        st = image_path.stat()
        key = hashlib.sha1(f"{image_path}:{st.st_size}:{st.st_mtime_ns}".encode()).hexdigest()[:20]
    except Exception:
        key = hashlib.sha1(str(image_path).encode()).hexdigest()[:20]
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{key}.png"


def _simple_center_mask(image_path: Path, out_path: Path) -> Optional[Path]:
    """Fallback sans dépendance: masque elliptique central (sujet probable)."""
    try:
        from PIL import Image, ImageDraw  # type: ignore
        img = Image.open(image_path).convert('L')
        w, h = img.size
        mask = Image.new('L', (w, h), 0)
        draw = ImageDraw.Draw(mask)
        # ellipse centrée (couvre sujet typique portrait/paysage)
        pad_x, pad_y = int(w * 0.12), int(h * 0.06)
        draw.ellipse([pad_x, pad_y, w - pad_x, h - pad_y], fill=255)
        # adoucir bords
        try:
            from PIL import ImageFilter
            mask = mask.filter(ImageFilter.GaussianBlur(radius=max(8, min(w, h) // 40)))
        except Exception:
            pass
        out_path.parent.mkdir(parents=True, exist_ok=True)
        mask.save(out_path)
        return out_path
    except Exception:
        # dernier recours: raw PGM/PNG via ffmpeg impossible ici; renoncer
        return None


def extract_subject_mask(image_path: Path, out_path: Path, cache_dir: Path | None = None) -> Optional[Path]:
    """Retourne un masque PNG (sujet blanc, fond noir) ou None."""
    cache = _cache_path(image_path, cache_dir)
    target = cache or out_path
    if target.exists() and target.stat().st_size > 0:
        # copier/retourner
        if target != out_path:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                out_path.write_bytes(target.read_bytes())
            except Exception:
                return target
        return out_path if out_path.exists() else target

    # Option 1: rembg (si installé)
    try:
        from rembg import remove  # type: ignore
        from PIL import Image  # type: ignore
        import io

        data = image_path.read_bytes()
        result = remove(data)
        img = Image.open(io.BytesIO(result)).convert("RGBA")
        # masque alpha
        alpha = img.split()[-1]
        mask = Image.new("L", img.size, 0)
        mask.paste(255, mask=alpha)
        target.parent.mkdir(parents=True, exist_ok=True)
        mask.save(target)
        if target != out_path:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(target.read_bytes())
            return out_path
        return target
    except Exception:
        pass

    # Option 2: OpenCV grabcut grossier (si installé)
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        img = cv2.imread(str(image_path))
        if img is None:
            raise RuntimeError("no image")
        h, w = img.shape[:2]
        mask = np.zeros((h, w), np.uint8)
        bgdModel = np.zeros((1, 65), np.float64)
        fgdModel = np.zeros((1, 65), np.float64)
        rect = (int(w * 0.08), int(h * 0.05), int(w * 0.84), int(h * 0.9))
        cv2.grabCut(img, mask, rect, bgdModel, fgdModel, 3, cv2.GC_INIT_WITH_RECT)
        mask2 = np.where((mask == 2) | (mask == 0), 0, 255).astype("uint8")
        # léger flou
        mask2 = cv2.GaussianBlur(mask2, (21, 21), 0)
        target.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(target), mask2)
        if target != out_path:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(target.read_bytes())
            return out_path
        return target
    except Exception:
        pass

        # Option 3: fallback simple (Pillow) pour activer 2.5D quand même
    res = _simple_center_mask(image_path, target)
    if res and target != out_path and target.exists():
        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(target.read_bytes())
            return out_path
        except Exception:
            return target
    return res
