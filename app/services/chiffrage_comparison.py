from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.chiffrage import (
    ChiffrageBudget,
    ChiffrageLine,
    ChiffrageProject,
    ChiffrageVersion,
)

DEFAULT_THRESHOLDS = {"warning_pct": Decimal("5"), "critical_pct": Decimal("15")}


def _dec(v: Any) -> Decimal | None:
    if v is None:
        return None
    if isinstance(v, Decimal):
        return v
    try:
        return Decimal(str(v))
    except Exception:
        return None


def _f(v: Decimal | None) -> float | None:
    if v is None:
        return None
    return float(v)


def _pct(delta: Decimal | None, ref: Decimal | None) -> Decimal | None:
    if delta is None or ref is None or ref == 0:
        return None
    return (delta / ref) * Decimal("100")


def _severity(pct: Decimal | None, thresholds: dict[str, Decimal]) -> str | None:
    if pct is None:
        return None
    a = abs(pct)
    if a >= thresholds["critical_pct"]:
        return "critical"
    if a >= thresholds["warning_pct"]:
        return "warning"
    return "ok"


def _line_key(line: ChiffrageLine) -> tuple:
    # stable analytical key
    return (line.level, (line.area_code or "").strip(), (line.element_code or "").strip(), (line.subelement_code or "").strip())


def _l5_key(line: ChiffrageLine) -> tuple:
    # Stable key for matching L5 lines across versions. Ratio code is primary when present;
    # label/option keep distinction when ratio is reused.
    return (
        (line.area_code or "").strip(),
        (line.element_code or "").strip(),
        (line.subelement_code or "").strip(),
        (line.ratio_code or "").strip().lower(),
        (line.label or "").strip().lower(),
        (line.option_phase or "").strip().lower(),
    )


def _line_label(line: ChiffrageLine) -> str:
    return (line.label or "").strip() or " / ".join([x for x in [line.area_code, line.element_code, line.subelement_code] if x]) or f"Niveau {line.level}"


async def _get_version_with_project(db: AsyncSession, version_id: int) -> ChiffrageVersion | None:
    stmt = select(ChiffrageVersion).where(ChiffrageVersion.id == version_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def _get_project(db: AsyncSession, project_id: int) -> ChiffrageProject | None:
    stmt = (
        select(ChiffrageProject)
        .where(ChiffrageProject.id == project_id)
        .options(selectinload(ChiffrageProject.housing_detail), selectinload(ChiffrageProject.worship_detail), selectinload(ChiffrageProject.budgets))
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def _version_has_lines(db: AsyncSession, version_id: int) -> bool:
    n = (await db.execute(select(func.count()).select_from(ChiffrageLine).where(ChiffrageLine.version_id == version_id))).scalar_one() or 0
    return n > 0


async def _load_aggregate_lines(db: AsyncSession, version_id: int) -> list[ChiffrageLine]:
    stmt = (
        select(ChiffrageLine)
        .where(ChiffrageLine.version_id == version_id, ChiffrageLine.level.in_([1, 2, 3, 4]))
        .order_by(ChiffrageLine.level.asc(), ChiffrageLine.sort_order.asc(), ChiffrageLine.id.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def _load_l5_lines(db: AsyncSession, version_id: int) -> list[ChiffrageLine]:
    stmt = (
        select(ChiffrageLine)
        .where(ChiffrageLine.version_id == version_id, ChiffrageLine.level == 5)
        .order_by(ChiffrageLine.sort_order.asc(), ChiffrageLine.id.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_baseline_version(db: AsyncSession, project_id: int) -> ChiffrageVersion | None:
    stmt = (
        select(ChiffrageVersion)
        .where(ChiffrageVersion.project_id == project_id, ChiffrageVersion.is_baseline.is_(True))
        .order_by(ChiffrageVersion.id.desc())
    )
    return (await db.execute(stmt)).scalars().first()


async def set_baseline_version(db: AsyncSession, *, version: ChiffrageVersion, user_id: int | None) -> ChiffrageVersion:
    # Explicit action only. Baseline must be validated? spec says "Baseline = une version validée".
    # We allow setting baseline on draft only if no validated status workflow exists? Better enforce validated OR allow draft with warning.
    # Spec: "Baseline = version validée" => enforce.
    if version.status != "validated":
        raise ValueError("Seule une version validée peut être définie comme baseline.")
    # unset previous baselines for project
    others = list((await db.execute(
        select(ChiffrageVersion).where(ChiffrageVersion.project_id == version.project_id, ChiffrageVersion.is_baseline.is_(True), ChiffrageVersion.id != version.id)
    )).scalars().all())
    for o in others:
        o.is_baseline = False
    version.is_baseline = True
    await db.commit()
    await db.refresh(version)
    return version


async def mark_version_validated(db: AsyncSession, *, version: ChiffrageVersion, user_id: int | None) -> ChiffrageVersion:
    # explicit, used to allow baseline designation
    if version.status == "validated":
        return version
    # must have lines
    if not await _version_has_lines(db, version.id):
        raise ValueError("Impossible de valider une version sans lignes matérialisées.")
    version.status = "validated"
    from datetime import datetime, timezone
    version.validated_at = datetime.now(timezone.utc)
    version.validated_by = user_id
    await db.commit()
    await db.refresh(version)
    return version


def _compare_amounts(ref: Decimal | None, cur: Decimal | None, thresholds: dict[str, Decimal], *, comparable: bool, reason: str | None = None) -> dict[str, Any]:
    if not comparable:
        return {
            "reference_amount": _f(ref),
            "current_amount": _f(cur),
            "delta_amount": None,
            "delta_percent": None,
            "severity": None,
            "is_comparable": False,
            "incomparability_reason": reason or "Incomparable",
        }
    delta = None if (ref is None or cur is None) else (cur - ref)
    pct = _pct(delta, ref)
    return {
        "reference_amount": _f(ref),
        "current_amount": _f(cur),
        "delta_amount": _f(delta),
        "delta_percent": _f(pct.quantize(Decimal("0.01"))) if pct is not None else None,
        "severity": _severity(pct, thresholds),
        "is_comparable": True,
        "incomparability_reason": None,
    }

def _compare_number(ref: Decimal | None, cur: Decimal | None, *, comparable: bool, reason: str | None = None) -> dict[str, Any]:
    if not comparable:
        return {
            "reference": _f(ref),
            "current": _f(cur),
            "delta": None,
            "delta_percent": None,
            "is_comparable": False,
            "incomparability_reason": reason or "Incomparable",
        }
    delta = None if (ref is None or cur is None) else (cur - ref)
    pct = _pct(delta, ref)
    return {
        "reference": _f(ref),
        "current": _f(cur),
        "delta": _f(delta),
        "delta_percent": _f(pct.quantize(Decimal("0.01"))) if pct is not None else None,
        "is_comparable": True,
        "incomparability_reason": None,
    }


def _indicator(value: Decimal | None, *, available: bool, reason: str | None = None) -> dict[str, Any]:
    return {
        "value": _f(value) if available and value is not None else None,
        "available": bool(available and value is not None),
        "reason": None if (available and value is not None) else (reason or "non disponible"),
    }


def _project_indicators(project: ChiffrageProject, version: ChiffrageVersion | None) -> dict[str, Any]:
    total = _dec(version.total_excl_inflation) if version else None
    reasons: dict[str, str] = {}
    out: dict[str, Any] = {"total_excl_inflation": _f(total)}

    # building m2
    barea = _dec(project.building_area_m2)
    if barea and barea > 0 and total is not None:
        out["cost_per_building_m2"] = _indicator(total / barea, available=True)
    else:
        out["cost_per_building_m2"] = _indicator(None, available=False, reason="surface bâtiment manquante" if not (barea and barea > 0) else "total version indisponible")

    farea = _dec(project.floor_area_m2)
    if farea and farea > 0 and total is not None:
        out["cost_per_floor_m2"] = _indicator(total / farea, available=True)
    else:
        out["cost_per_floor_m2"] = _indicator(None, available=False, reason="surface plancher manquante" if not (farea and farea > 0) else "total version indisponible")

    # housing
    hab = _dec(getattr(project.housing_detail, "total_habitable_area_m2", None))
    units = getattr(project.housing_detail, "housing_units_count", None)
    if project.typology == "LOGEMENT":
        if hab and hab > 0 and total is not None:
            out["cost_per_habitable_m2"] = _indicator(total / hab, available=True)
        else:
            out["cost_per_habitable_m2"] = _indicator(None, available=False, reason="surface habitable manquante" if not (hab and hab > 0) else "total version indisponible")
        if units and units > 0 and total is not None:
            out["cost_per_housing_unit"] = _indicator(total / Decimal(units), available=True)
        else:
            out["cost_per_housing_unit"] = _indicator(None, available=False, reason="nombre de logements manquant" if not (units and units > 0) else "total version indisponible")
        out["cost_per_seat"] = _indicator(None, available=False, reason="non applicable (typologie LOGEMENT)")
    elif project.typology == "SALLE_DE_CULTE":
        seats = getattr(project.worship_detail, "seating_capacity", None)
        out["cost_per_habitable_m2"] = _indicator(None, available=False, reason="non applicable (typologie SALLE_DE_CULTE)")
        out["cost_per_housing_unit"] = _indicator(None, available=False, reason="non applicable (typologie SALLE_DE_CULTE)")
        if seats and seats > 0 and total is not None:
            out["cost_per_seat"] = _indicator(total / Decimal(seats), available=True)
        else:
            out["cost_per_seat"] = _indicator(None, available=False, reason="capacité (places) manquante" if not (seats and seats > 0) else "total version indisponible")
    else:
        out["cost_per_habitable_m2"] = _indicator(None, available=False, reason="typologie non supportée")
        out["cost_per_housing_unit"] = _indicator(None, available=False, reason="typologie non supportée")
        out["cost_per_seat"] = _indicator(None, available=False, reason="typologie non supportée")

    return out


async def compare_versions(
    db: AsyncSession,
    *,
    project_id: int,
    reference_version_id: int | None = None,
    current_version_id: int | None = None,
    level: int = 2,
    thresholds: dict[str, Decimal] | None = None,
) -> dict[str, Any]:
    thresholds = thresholds or DEFAULT_THRESHOLDS
    project = await _get_project(db, project_id)
    if not project:
        raise ValueError("Projet introuvable")

    ref = await _get_version_with_project(db, reference_version_id) if reference_version_id else await get_baseline_version(db, project_id)
    cur = await _get_version_with_project(db, current_version_id) if current_version_id else None
    if cur is None:
        # latest version (by number/id)
        stmt = select(ChiffrageVersion).where(ChiffrageVersion.project_id == project_id).order_by(ChiffrageVersion.version_number.desc(), ChiffrageVersion.id.desc())
        cur = (await db.execute(stmt)).scalars().first()

    warnings: list[str] = []
    if ref is None:
        warnings.append("Aucune baseline/version de référence définie.")
    if cur is None:
        warnings.append("Aucune version disponible pour ce projet.")

    # checks
    def version_info(v: ChiffrageVersion | None) -> dict[str, Any] | None:
        if not v:
            return None
        return {"id": v.id, "version_number": v.version_number, "label": v.label, "status": v.status, "is_baseline": v.is_baseline, "currency_code": v.currency_code}

    comparable = True
    reason = None
    if ref and cur:
        if ref.project_id != project_id or cur.project_id != project_id:
            comparable = False
            reason = "Versions n'appartenant pas au même projet."
        if (ref.currency_code or project.currency_code) != (cur.currency_code or project.currency_code):
            comparable = False
            reason = "Devises différentes (conversion non autorisée sans taux fiable)."
        if not await _version_has_lines(db, ref.id):
            comparable = False
            reason = "Version de référence non matérialisée (lignes absentes)."
        if not await _version_has_lines(db, cur.id):
            comparable = False
            reason = "Version courante non matérialisée (lignes absentes)."

    rows: list[dict[str, Any]] = []
    top_deltas: list[dict[str, Any]] = []

    if comparable and ref and cur:
        ref_lines = await _load_aggregate_lines(db, ref.id)
        cur_lines = await _load_aggregate_lines(db, cur.id)
        # keep requested level and L1
        ref_map = {_line_key(l): l for l in ref_lines if l.level == level or l.level == 1}
        cur_map = {_line_key(l): l for l in cur_lines if l.level == level or l.level == 1}
        keys = list(dict.fromkeys([*_ref_map_keys(ref_map), *_ref_map_keys(cur_map)]))

        for k in keys:
            rl = ref_map.get(k)
            cl = cur_map.get(k)
            sample = cl or rl
            if sample is None:
                continue
            row_reason = None
            row_comparable = True
            if (rl and rl.unit_code or "") != (cl and cl.unit_code or "") and (rl and cl):
                # amounts still comparable in currency; quantities/pu may not be
                row_reason = "Unités différentes (quantités non comparables)."
            comp = _compare_amounts(_dec(rl.amount_excl_inflation) if rl else None, _dec(cl.amount_excl_inflation) if cl else None, thresholds, comparable=row_comparable, reason=row_reason)
            change_type = "modified"
            if rl is None and cl is not None:
                change_type = "added"
            elif rl is not None and cl is None:
                change_type = "removed"
            elif comp["delta_amount"] == 0:
                change_type = "unchanged"
            rows.append({
                "key": "|".join([str(k[0]), k[1], k[2], k[3]]),
                "level": sample.level,
                "area_code": sample.area_code,
                "element_code": sample.element_code,
                "subelement_code": sample.subelement_code,
                "label": _line_label(sample),
                "change_type": change_type,
                "unit_code_reference": rl.unit_code if rl else None,
                "unit_code_current": cl.unit_code if cl else None,
                **comp,
            })

        # sort: biggest absolute delta first, then level
        rows_sorted = sorted(rows, key=lambda r: (r["level"], -(abs(r["delta_amount"]) if r["delta_amount"] is not None else -1)))
        rows = rows_sorted
        top_deltas = sorted([r for r in rows if r["is_comparable"] and r["delta_amount"] is not None and r["level"] == level], key=lambda r: abs(r["delta_amount"]), reverse=True)[:10]

    l5_rows: list[dict[str, Any]] = []
    if comparable and ref and cur:
        ref_l5 = await _load_l5_lines(db, ref.id)
        cur_l5 = await _load_l5_lines(db, cur.id)
        ref_groups: dict[tuple, list[ChiffrageLine]] = {}
        cur_groups: dict[tuple, list[ChiffrageLine]] = {}
        for l in ref_l5:
            ref_groups.setdefault(_l5_key(l), []).append(l)
        for l in cur_l5:
            cur_groups.setdefault(_l5_key(l), []).append(l)
        keys_l5 = list(dict.fromkeys([*ref_groups.keys(), *cur_groups.keys()]))

        for k in keys_l5:
            rlist = list(ref_groups.get(k, []))
            clist = list(cur_groups.get(k, []))
            n = max(len(rlist), len(clist))
            for i in range(n):
                rl = rlist[i] if i < len(rlist) else None
                cl = clist[i] if i < len(clist) else None
                sample = cl or rl
                if sample is None:
                    continue
                unit_ref = (rl.unit_code or "").strip() if rl else ""
                unit_cur = (cl.unit_code or "").strip() if cl else ""
                same_unit = (unit_ref.lower() == unit_cur.lower()) if (rl and cl) else True
                qty_reason = None
                pu_reason = None
                qty_comparable = same_unit
                pu_comparable = same_unit
                if rl and cl and not same_unit:
                    qty_reason = "Unités incompatibles (quantités non comparables)."
                    pu_reason = "Unités incompatibles (prix unitaires non comparables)."
                # if one side missing quantity/pu, keep comparable=True but delta becomes None via _compare_number
                qty = _compare_number(_dec(rl.quantity) if rl else None, _dec(cl.quantity) if cl else None, comparable=qty_comparable, reason=qty_reason)
                pu = _compare_number(_dec(rl.unit_cost) if rl else None, _dec(cl.unit_cost) if cl else None, comparable=pu_comparable, reason=pu_reason)
                amt = _compare_amounts(_dec(rl.amount_excl_inflation) if rl else None, _dec(cl.amount_excl_inflation) if cl else None, thresholds, comparable=True)
                change_type = "modified"
                if rl is None and cl is not None:
                    change_type = "added"
                elif rl is not None and cl is None:
                    change_type = "removed"
                else:
                    changed = False
                    if qty["delta"] not in (None, 0, 0.0):
                        changed = True
                    if pu["delta"] not in (None, 0, 0.0):
                        changed = True
                    if amt["delta_amount"] not in (None, 0, 0.0):
                        changed = True
                    if not changed:
                        change_type = "unchanged"
                notes = []
                if qty_reason:
                    notes.append(qty_reason)
                if not same_unit and rl and cl and qty_reason is None:
                    notes.append("Unités incompatibles.")
                # surface missing data
                if rl and cl:
                    if rl.quantity is None or cl.quantity is None:
                        notes.append("Quantité absente sur une version.")
                    if rl.unit_cost is None or cl.unit_cost is None:
                        notes.append("Prix unitaire absent sur une version.")
                l5_rows.append({
                    "key": "|".join(k),
                    "level": 5,
                    "area_code": sample.area_code,
                    "element_code": sample.element_code,
                    "subelement_code": sample.subelement_code,
                    "ratio_code": sample.ratio_code,
                    "label": _line_label(sample),
                    "option_phase": sample.option_phase,
                    "change_type": change_type,
                    "unit_code_reference": rl.unit_code if rl else None,
                    "unit_code_current": cl.unit_code if cl else None,
                    "quantity_reference": qty["reference"],
                    "quantity_current": qty["current"],
                    "quantity_delta": qty["delta"],
                    "quantity_delta_percent": qty["delta_percent"],
                    "quantity_comparable": qty["is_comparable"],
                    "unit_cost_reference": pu["reference"],
                    "unit_cost_current": pu["current"],
                    "unit_cost_delta": pu["delta"],
                    "unit_cost_delta_percent": pu["delta_percent"],
                    "unit_cost_comparable": pu["is_comparable"],
                    "amount_reference": amt["reference_amount"],
                    "amount_current": amt["current_amount"],
                    "amount_delta": amt["delta_amount"],
                    "amount_delta_percent": amt["delta_percent"],
                    "incomparability_reason": " ".join(dict.fromkeys(notes)) or None,
                })

    total_comp = None
    if comparable and ref and cur:
        total_comp = _compare_amounts(_dec(ref.total_excl_inflation), _dec(cur.total_excl_inflation), thresholds, comparable=True)
    elif ref and cur:
        total_comp = _compare_amounts(_dec(ref.total_excl_inflation), _dec(cur.total_excl_inflation), thresholds, comparable=False, reason=reason)

    return {
        "project": {"id": project.id, "name": project.name, "typology": project.typology, "currency_code": project.currency_code},
        "reference_version": version_info(ref),
        "current_version": version_info(cur),
        "is_comparable": comparable,
        "incomparability_reason": reason,
        "warnings": warnings,
        "thresholds": {"warning_pct": float(thresholds["warning_pct"]), "critical_pct": float(thresholds["critical_pct"])},
        "total": total_comp,
        "rows": rows,
        "top_deltas": top_deltas,
        "l5_rows": l5_rows,
    }


def _ref_map_keys(m: dict) -> list[tuple]:
    # preserve insertion order by level/code
    return list(m.keys())

async def project_analytics(db: AsyncSession, *, project_id: int) -> dict[str, Any]:
    project = await _get_project(db, project_id)
    if not project:
        raise ValueError("Projet introuvable")
    baseline = await get_baseline_version(db, project_id)
    # current = latest version
    stmt = select(ChiffrageVersion).where(ChiffrageVersion.project_id == project_id).order_by(ChiffrageVersion.version_number.desc(), ChiffrageVersion.id.desc())
    current = (await db.execute(stmt)).scalars().first()
    versions = list((await db.execute(select(ChiffrageVersion).where(ChiffrageVersion.project_id == project_id).order_by(ChiffrageVersion.version_number.desc(), ChiffrageVersion.id.desc()))).scalars().all())

    def vinfo(v):
        if not v: return None
        return {"id": v.id, "version_number": v.version_number, "label": v.label, "status": v.status, "is_baseline": v.is_baseline, "currency_code": v.currency_code,
                "total_excl_inflation": _f(_dec(v.total_excl_inflation)), "total_inflation": _f(_dec(v.total_inflation)), "total_incl_inflation": _f(_dec(v.total_incl_inflation))}

    result = {
        "project": {"id": project.id, "name": project.name, "typology": project.typology, "currency_code": project.currency_code},
        "baseline": vinfo(baseline),
        "current": vinfo(current),
        "versions": [vinfo(v) for v in versions],
        "indicators": _project_indicators(project, current),
        "warnings": [],
    }
    # deltas baseline vs current
    if baseline and current and baseline.id != current.id:
        cmp = await compare_versions(db, project_id=project_id, reference_version_id=baseline.id, current_version_id=current.id, level=2)
        result["baseline_vs_current"] = {"total": cmp.get("total"), "top_deltas": cmp.get("top_deltas", [])[:10], "is_comparable": cmp.get("is_comparable"), "incomparability_reason": cmp.get("incomparability_reason")}
    elif baseline and current:
        result["baseline_vs_current"] = {"total": _compare_amounts(_dec(baseline.total_excl_inflation), _dec(current.total_excl_inflation), DEFAULT_THRESHOLDS, comparable=True), "top_deltas": [], "is_comparable": True, "incomparability_reason": None}
    else:
        result["baseline_vs_current"] = None
        if not baseline: result["warnings"].append("Aucune baseline définie.")
        if not current: result["warnings"].append("Aucune version disponible.")

    # by phase/option and by area/element/subelement from L5 of current version
    by_phase = []
    by_area = []
    by_element = []
    by_subelement = []
    alerts = []
    if current and await _version_has_lines(db, current.id):
        l5 = await _load_l5_lines(db, current.id)
        phase_map = {}
        area_map = {}
        elem_map = {}
        sub_map = {}
        total = Decimal("0")
        for l in l5:
            amt = _dec(l.amount_excl_inflation) or Decimal("0")
            total += amt
            phase = (l.option_phase or "Sans phase").strip() or "Sans phase"
            p = phase_map.setdefault(phase, {"phase": phase, "amount": Decimal("0"), "is_option": bool(l.is_option)})
            p["amount"] += amt
            ak = (l.area_code or "Sans area").strip() or "Sans area"
            a = area_map.setdefault(ak, {"area_code": l.area_code, "amount": Decimal("0")})
            a["amount"] += amt
            ek = ((l.area_code or ""), (l.element_code or ""))
            e = elem_map.setdefault(ek, {"area_code": l.area_code, "element_code": l.element_code, "amount": Decimal("0")})
            e["amount"] += amt
            sk = ((l.area_code or ""), (l.element_code or ""), (l.subelement_code or ""))
            se = sub_map.setdefault(sk, {"area_code": l.area_code, "element_code": l.element_code, "subelement_code": l.subelement_code, "amount": Decimal("0")})
            se["amount"] += amt
        by_phase = [{"phase": k, "amount": _f(v["amount"]), "share_percent": _f((v["amount"]/total*100).quantize(Decimal("0.01"))) if total else None, "is_option": v["is_option"]} for k,v in sorted(phase_map.items(), key=lambda x: x[1]["amount"], reverse=True)]
        by_area = [{"area_code": v["area_code"], "amount": _f(v["amount"]), "share_percent": _f((v["amount"]/total*100).quantize(Decimal("0.01"))) if total else None} for v in sorted(area_map.values(), key=lambda x: x["amount"], reverse=True)]
        by_element = [{"area_code": v["area_code"], "element_code": v["element_code"], "amount": _f(v["amount"]), "share_percent": _f((v["amount"]/total*100).quantize(Decimal("0.01"))) if total else None} for v in sorted(elem_map.values(), key=lambda x: x["amount"], reverse=True)]
        by_subelement = [{"area_code": v["area_code"], "element_code": v["element_code"], "subelement_code": v["subelement_code"], "amount": _f(v["amount"]), "share_percent": _f((v["amount"]/total*100).quantize(Decimal("0.01"))) if total else None} for v in sorted(sub_map.values(), key=lambda x: x["amount"], reverse=True)]
        # alerts: top contributors
        for row in by_area[:5]:
            if row["share_percent"] is not None and row["share_percent"] >= 20:
                alerts.append({"type":"contributor","severity":"warning","message":f"Area {row['area_code'] or 'N/A'} représente {row['share_percent']}% du total."})
        for row in by_element[:5]:
            if row["share_percent"] is not None and row["share_percent"] >= 15:
                alerts.append({"type":"contributor","severity":"info","message":f"Element {row.get('area_code') or ''}/{row.get('element_code') or ''} représente {row['share_percent']}% du total."})
        if baseline and current and result.get("baseline_vs_current") and result["baseline_vs_current"].get("total"):
            pct = result["baseline_vs_current"]["total"].get("delta_percent")
            if pct is not None and abs(pct) >= 15:
                alerts.append({"type":"drift","severity":"critical","message":f"Dérive globale vs baseline: {pct}%."})
            elif pct is not None and abs(pct) >= 5:
                alerts.append({"type":"drift","severity":"warning","message":f"Dérive globale vs baseline: {pct}%."})
    else:
        if current:
            result["warnings"].append("Version courante sans lignes matérialisées.")

    # standards comparison summary (available standards for typology)
    standards_summary = []
    try:
        from app.services import chiffrage_standards as std_svc
        sets = await std_svc.list_standard_sets(db, typology=project.typology)
        for sset in sets[:10]:
            if current:
                try:
                    cmpstd = await std_svc.compare_version_to_standard(db, version_id=current.id, standard_id=sset.id, level=2)
                    standards_summary.append({"standard_id": sset.id, "name": sset.name, "currency_code": sset.currency_code, "is_comparable": cmpstd.get("is_comparable"), "incomparability_reason": cmpstd.get("incomparability_reason"), "total": cmpstd.get("total")})
                except Exception as e:
                    standards_summary.append({"standard_id": sset.id, "name": sset.name, "is_comparable": False, "incomparability_reason": str(e), "total": None})
            else:
                standards_summary.append({"standard_id": sset.id, "name": sset.name, "currency_code": sset.currency_code, "is_comparable": None, "incomparability_reason": "Aucune version courante", "total": None})
    except Exception:
        pass

    result["by_phase_option"] = by_phase
    result["by_area"] = by_area
    result["by_element"] = by_element
    result["by_subelement"] = by_subelement
    result["standards_summary"] = standards_summary
    result["alerts"] = alerts
    return result



async def compare_projects(
    db: AsyncSession,
    *,
    project_ids: list[int],
    version_ids: list[int] | None = None,
    level: int = 2,
    thresholds: dict[str, Decimal] | None = None,
) -> dict[str, Any]:
    thresholds = thresholds or DEFAULT_THRESHOLDS
    if len(project_ids) < 2:
        raise ValueError("Sélectionnez au moins 2 projets à comparer.")

    projects: list[ChiffrageProject] = []
    for pid in project_ids:
        p = await _get_project(db, pid)
        if not p:
            raise ValueError(f"Projet introuvable: {pid}")
        projects.append(p)

    # resolve versions
    versions: list[ChiffrageVersion | None] = []
    version_map = {vid: vid for vid in (version_ids or [])}
    for i, p in enumerate(projects):
        v = None
        wanted = (version_ids[i] if version_ids and i < len(version_ids) else None)
        if wanted:
            v = await _get_version_with_project(db, wanted)
            if not v or v.project_id != p.id:
                raise ValueError(f"Version {wanted} invalide pour le projet {p.id}.")
        else:
            # default baseline else latest
            v = await get_baseline_version(db, p.id)
            if not v:
                stmt = select(ChiffrageVersion).where(ChiffrageVersion.project_id == p.id).order_by(ChiffrageVersion.version_number.desc(), ChiffrageVersion.id.desc())
                v = (await db.execute(stmt)).scalars().first()
        versions.append(v)

    typologies = {p.typology for p in projects}
    currencies = {(v.currency_code or p.currency_code) for p, v in zip(projects, versions) if v or p}
    comparable_typology = len(typologies) == 1
    comparable_currency = len(currencies) == 1
    global_warnings: list[str] = []
    if not comparable_typology:
        global_warnings.append("Typologies différentes: seuls les indicateurs explicitement compatibles sont comparables.")
    if not comparable_currency:
        global_warnings.append("Devises différentes: comparaison monétaire non fiable sans taux de conversion.")

    # build per-project cards
    cards = []
    for p, v in zip(projects, versions):
        has_lines = await _version_has_lines(db, v.id) if v else False
        cards.append({
            "project": {"id": p.id, "name": p.name, "typology": p.typology, "currency_code": p.currency_code},
            "version": ({"id": v.id, "version_number": v.version_number, "label": v.label, "status": v.status, "is_baseline": v.is_baseline, "currency_code": v.currency_code} if v else None),
            "has_materialized_lines": has_lines,
            "indicators": _project_indicators(p, v),
            "warnings": ([] if v else ["Aucune version disponible."]) + ([] if has_lines or not v else ["Version sans lignes matérialisées."]),
        })

    # analytical comparison table (only when same typology and same currency and all have lines)
    rows: list[dict[str, Any]] = []
    has_lines_list = []
    for v in versions:
        has_lines_list.append((await _version_has_lines(db, v.id)) if v else False)
    matrix_comparable = comparable_typology and comparable_currency and all((v is not None and hl) for v, hl in zip(versions, has_lines_list))
    matrix_reason = None
    if not matrix_comparable:
        if not comparable_typology:
            matrix_reason = "Typologies incompatibles pour une comparaison analytique détaillée."
        elif not comparable_currency:
            matrix_reason = "Devises différentes (conversion non autorisée)."
        else:
            matrix_reason = "Au moins un projet n'a pas de version matérialisée."

    if matrix_comparable:
        # reference = first project
        ref_v = versions[0]
        assert ref_v is not None
        ref_lines = await _load_aggregate_lines(db, ref_v.id)
        ref_map = { _line_key(l): l for l in ref_lines if l.level == level }
        # collect union keys
        all_maps = [ref_map]
        for v in versions[1:]:
            assert v is not None
            lines = await _load_aggregate_lines(db, v.id)
            all_maps.append({_line_key(l): l for l in lines if l.level == level})
        keys = []
        seen = set()
        for m in all_maps:
            for k in m.keys():
                if k not in seen:
                    seen.add(k); keys.append(k)
        for k in keys:
            sample = next((m.get(k) for m in all_maps if m.get(k) is not None), None)
            if sample is None:
                continue
            ref_line = ref_map.get(k)
            ref_amount = _dec(ref_line.amount_excl_inflation) if ref_line else None
            cells = []
            for idx, (p, v, m) in enumerate(zip(projects, versions, all_maps)):
                line = m.get(k)
                amount = _dec(line.amount_excl_inflation) if line else None
                comp = _compare_amounts(ref_amount, amount, thresholds, comparable=True)
                # first column is reference itself
                if idx == 0:
                    comp["delta_amount"] = 0.0 if ref_amount is not None else None
                    comp["delta_percent"] = 0.0 if ref_amount is not None else None
                    comp["severity"] = "ok" if ref_amount is not None else None
                cells.append({
                    "project_id": p.id,
                    "version_id": v.id if v else None,
                    "amount": _f(amount),
                    **{k2: comp[k2] for k2 in ["delta_amount", "delta_percent", "severity", "is_comparable", "incomparability_reason"]},
                })
            rows.append({
                "key": "|".join([str(k[0]), k[1], k[2], k[3]]),
                "level": sample.level,
                "area_code": sample.area_code,
                "element_code": sample.element_code,
                "subelement_code": sample.subelement_code,
                "label": _line_label(sample),
                "reference_amount": _f(ref_amount),
                "cells": cells,
            })

    return {
        "is_comparable": matrix_comparable,
        "incomparability_reason": matrix_reason,
        "warnings": global_warnings,
        "thresholds": {"warning_pct": float(thresholds["warning_pct"]), "critical_pct": float(thresholds["critical_pct"])},
        "reference_project_id": projects[0].id,
        "cards": cards,
        "rows": rows,
    }
