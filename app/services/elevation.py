from __future__ import annotations

import logging
from typing import Iterable

import httpx

logger = logging.getLogger(__name__)


async def fetch_elevations(points: list[tuple[float, float]]) -> list[float | None]:
    """Fetch elevations (meters) for (lat, lon) points using Open-Meteo Elevation API.

    Returns a list aligned with input points. On failure returns None values.
    """
    if not points:
        return []
    lats = ",".join(str(p[0]) for p in points)
    lons = ",".join(str(p[1]) for p in points)
    url = "https://api.open-meteo.com/v1/elevation"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params={"latitude": lats, "longitude": lons})
            resp.raise_for_status()
            data = resp.json() or {}
        elev = data.get("elevation")
        if isinstance(elev, list):
            out: list[float | None] = []
            for v in elev:
                try:
                    out.append(float(v) if v is not None else None)
                except Exception:
                    out.append(None)
            # pad/trim
            if len(out) < len(points):
                out.extend([None] * (len(points) - len(out)))
            return out[: len(points)]
    except Exception as e:
        logger.warning("Elevation lookup failed: %s", e)
    return [None for _ in points]
