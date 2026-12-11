from __future__ import annotations

from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.chiffrage import (
    ChiffrageLine, ChiffrageProject, ChiffrageStandardCostLine, ChiffrageStandardCostSet, ChiffrageVersion,
)

ALLOWED_UNITS = {"m2_batiment","m2_plancher","m2_habitable","logement","place","forfait","unite"}


def _d(v):
    if v is None: return None
    if isinstance(v, Decimal): return v
    try: return Decimal(str(v))
    except Exception: return None

def _f(v):
    return float(v) if v is not None else None


def _project_denominator(project: ChiffrageProject, unit_code: str):
    if unit_code == "m2_batiment":
        v = _d(project.building_area_m2); return (v, None) if v and v > 0 else (None, "surface bâtiment manquante")
    if unit_code == "m2_plancher":
        v = _d(project.floor_area_m2); return (v, None) if v and v > 0 else (None, "surface plancher manquante")
    if unit_code == "m2_habitable":
        if project.typology != "LOGEMENT": return (None, "unité m² habitable non applicable")
        v = _d(getattr(project.housing_detail, "total_habitable_area_m2", None)); return (v, None) if v and v > 0 else (None, "surface habitable manquante")
    if unit_code == "logement":
        if project.typology != "LOGEMENT": return (None, "unité logement non applicable")
        n = getattr(project.housing_detail, "housing_units_count", None); return (Decimal(n), None) if n and n > 0 else (None, "nombre de logements manquant")
    if unit_code == "place":
        if project.typology != "SALLE_DE_CULTE": return (None, "unité place non applicable")
        n = getattr(project.worship_detail, "seating_capacity", None); return (Decimal(n), None) if n and n > 0 else (None, "capacité places manquante")
    if unit_code in {"forfait","unite"}:
        return (Decimal(1), None)
    return (None, f"unité inconnue: {unit_code}")


async def list_standard_sets(db: AsyncSession, *, typology: str | None = None, active_only: bool = False):
    stmt = select(ChiffrageStandardCostSet).order_by(ChiffrageStandardCostSet.id.desc())
    if typology: stmt = stmt.where(ChiffrageStandardCostSet.typology == typology)
    if active_only: stmt = stmt.where(ChiffrageStandardCostSet.is_active.is_(True))
    return list((await db.execute(stmt)).scalars().all())


async def get_standard_set(db: AsyncSession, set_id: int):
    stmt = select(ChiffrageStandardCostSet).where(ChiffrageStandardCostSet.id == set_id).options(selectinload(ChiffrageStandardCostSet.lines))
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_standard_set(db: AsyncSession, payload: dict, *, user_id: int | None):
    if payload.get("typology") not in {"LOGEMENT","SALLE_DE_CULTE"}:
        raise ValueError("Typologie standard invalide (LOGEMENT/SALLE_DE_CULTE).")
    if payload.get("unit_code") not in ALLOWED_UNITS:
        raise ValueError("Unité standard invalide.")
    obj = ChiffrageStandardCostSet(
        name=(payload.get("name") or "").strip(),
        typology=payload["typology"],
        scope=payload.get("scope") or "project",
        unit_code=payload["unit_code"],
        currency_code=(payload.get("currency_code") or "EUR").upper(),
        version_label=payload.get("version_label"),
        valid_from=payload.get("valid_from"),
        valid_to=payload.get("valid_to"),
        is_active=bool(payload.get("is_active", True)),
        notes=payload.get("notes"),
        created_by=user_id,
    )
    if not obj.name:
        raise ValueError("Nom du standard requis.")
    db.add(obj)
    await db.flush()
    for line in payload.get("lines") or []:
        unit = line.get("unit_code") or obj.unit_code
        if unit not in ALLOWED_UNITS:
            raise ValueError("Unité de ligne standard invalide.")
        amt = _d(line.get("amount"))
        if amt is None:
            raise ValueError("Montant de ligne standard invalide.")
        db.add(ChiffrageStandardCostLine(
            standard_set_id=obj.id,
            nomenclature_node_id=line.get("nomenclature_node_id"),
            area_code=(line.get("area_code") or None),
            element_code=(line.get("element_code") or None),
            subelement_code=(line.get("subelement_code") or None),
            label=line.get("label"),
            unit_code=unit,
            amount=amt,
            currency_code=(line.get("currency_code") or obj.currency_code).upper(),
            notes=line.get("notes"),
        ))
    await db.commit()
    await db.refresh(obj)
    return await get_standard_set(db, obj.id)


async def compare_version_to_standard(db: AsyncSession, *, version_id: int, standard_set_id: int, level: int = 4):
    version = (await db.execute(select(ChiffrageVersion).where(ChiffrageVersion.id == version_id))).scalar_one_or_none()
    if not version:
        raise ValueError("Version introuvable")
    project = (await db.execute(select(ChiffrageProject).where(ChiffrageProject.id == version.project_id).options(selectinload(ChiffrageProject.housing_detail), selectinload(ChiffrageProject.worship_detail)))).scalar_one_or_none()
    if not project:
        raise ValueError("Projet introuvable")
    std = await get_standard_set(db, standard_set_id)
    if not std:
        raise ValueError("Standard introuvable")

    warnings = []
    comparable = True
    reason = None
    if std.typology != project.typology:
        comparable = False; reason = "Typologie incompatible (projet vs standard)."
    if (std.currency_code or "EUR") != (version.currency_code or project.currency_code or "EUR"):
        comparable = False; reason = "Devises différentes (conversion non autorisée)."
    denom, denom_reason = _project_denominator(project, std.unit_code)
    if denom is None:
        comparable = False; reason = denom_reason

    # actual amounts by key at level
    lines = list((await db.execute(select(ChiffrageLine).where(ChiffrageLine.version_id == version.id, ChiffrageLine.level == level))).scalars().all())
    actual = {}
    for l in lines:
        key = ((l.area_code or "").strip(), (l.element_code or "").strip(), (l.subelement_code or "").strip())
        actual[key] = actual.get(key, Decimal("0")) + (_d(l.amount_excl_inflation) or Decimal("0"))

    std_map = {}
    for l in (std.lines or []):
        key = ((l.area_code or "").strip(), (l.element_code or "").strip(), (l.subelement_code or "").strip())
        std_map[key] = l

    rows = []
    keys = list(dict.fromkeys([*std_map.keys(), *actual.keys()]))
    for k in keys:
        sl = std_map.get(k)
        actual_total = actual.get(k)
        # standard line amount is interpreted as unit cost per standard unit (e.g. €/m2) => expected = amount * denom
        expected = None
        if sl and denom is not None and comparable:
            if (sl.unit_code or std.unit_code) != std.unit_code:
                # incompatible line unit
                expected = None
            else:
                expected = _d(sl.amount) * denom if _d(sl.amount) is not None else None
        elif sl and denom is not None and (sl.unit_code or std.unit_code) == std.unit_code and _d(sl.amount) is not None:
            # compute even if globally flagged? no, keep but mark reason
            expected = _d(sl.amount) * denom
        delta = None if (expected is None or actual_total is None) else (actual_total - expected)
        pct = None if (delta is None or expected is None or expected == 0) else (delta / expected * Decimal("100"))
        severity = None
        if pct is not None:
            ap = abs(pct)
            severity = "critical" if ap >= 15 else ("warning" if ap >= 5 else "ok")
        rows.append({
            "area_code": k[0] or None, "element_code": k[1] or None, "subelement_code": k[2] or None,
            "label": (sl.label if sl else next((l.label for l in lines if ((l.area_code or "").strip(),(l.element_code or "").strip(),(l.subelement_code or "").strip())==k), None)),
            "standard_amount_unit": _f(_d(sl.amount)) if sl else None,
            "standard_unit_code": (sl.unit_code if sl else std.unit_code),
            "expected_amount": _f(expected),
            "actual_amount": _f(actual_total),
            "delta_amount": _f(delta),
            "delta_percent": float(pct.quantize(Decimal("0.01"))) if pct is not None else None,
            "severity": severity,
            "is_comparable": bool(comparable and expected is not None and actual_total is not None),
            "note": None if (comparable and expected is not None) else (reason or ("donnée standard absente" if sl is None else "donnée réelle absente" if actual_total is None else "non comparable")),
        })

    return {
        "version": {"id": version.id, "project_id": project.id, "currency_code": version.currency_code},
        "project": {"id": project.id, "name": project.name, "typology": project.typology},
        "standard_set": {"id": std.id, "name": std.name, "typology": std.typology, "unit_code": std.unit_code, "currency_code": std.currency_code, "version_label": std.version_label},
        "is_comparable": comparable,
        "incomparability_reason": reason,
        "warnings": warnings,
        "rows": rows,
    }
