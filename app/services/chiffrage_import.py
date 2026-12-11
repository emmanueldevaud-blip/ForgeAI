from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chiffrage import (
    ChiffrageBudget,
    ChiffrageImportBatch,
    ChiffrageImportStagedRow,
    ChiffrageLine,
    ChiffrageNomenclatureNode,
    ChiffrageProject,
    ChiffrageVersion,
)

MAX_IMPORT_BYTES = 25 * 1024 * 1024
ALLOWED_EXTENSIONS = {".xlsx"}


def _storage_root() -> Path:
    # Decision 6: data/chiffrage/imports/ (reuse local data path, no .env change)
    root = Path("data") / "chiffrage" / "imports"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _norm_header(v: Any) -> str:
    return str(v or "").strip().lower()


def _to_text(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v).strip()
    return s or None


def _to_decimal_text(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, (int, Decimal)):
        return str(v)
    if isinstance(v, float):
        # avoid binary float noise
        return str(Decimal(str(v)))
    s = str(v).strip().replace(" ", "").replace("\u00a0", "")
    if not s:
        return None
    # accept comma decimal
    if s.count(",") == 1 and s.count(".") == 0:
        s = s.replace(",", ".")
    try:
        Decimal(s)
        return s
    except (InvalidOperation, ValueError):
        return None


def _cell_formula_and_cached(formula_cell: Any, cached_cell: Any) -> tuple[str | None, str | None, str | None, str, list[str], list[str]]:
    """Return (formula_origin, cached_value_text, imported_value, resolution_status, anomaly_codes, anomaly_messages)."""
    codes: list[str] = []
    msgs: list[str] = []
    formula_origin = None
    cached_text = None
    imported = None
    status = "resolved"

    # openpyxl returns formula string (starting with =) in formula_cell.value when data_only=False
    fval = formula_cell.value
    cval = cached_cell.value

    if isinstance(fval, str) and fval.startswith("="):
        formula_origin = fval
        cached_text = _to_decimal_text(cval) if cval is not None else _to_text(cval)
        if cval is None or (isinstance(cval, str) and not cval.strip()):
            status = "unresolved_formula"
            imported = None
            codes.append("FORMULA_NO_CACHED_VALUE")
            msgs.append("Formule sans valeur calculée en cache: valeur non importée (jamais remplacée par 0).")
        else:
            # prefer numeric cached
            imported = _to_decimal_text(cval)
            if imported is None:
                # keep raw text cached value
                imported = _to_text(cval)
            status = "resolved"
    else:
        # direct value
        if fval is None:
            status = "missing"
            imported = None
            cached_text = None
        else:
            imported = _to_decimal_text(fval)
            if imported is None:
                imported = _to_text(fval)
            cached_text = imported
            status = "resolved" if imported is not None else "invalid_format"
            if status == "invalid_format":
                codes.append("INVALID_NUMERIC")
                msgs.append("Valeur numérique invalide.")

    return formula_origin, cached_text, imported, status, codes, msgs


def _detect_sheet_name(workbook) -> str | None:
    names = workbook.sheetnames
    # prefer exact Budget Details
    for n in names:
        if n.strip().lower() == "budget details":
            return n
    # fallback: contains budget details and not explications
    for n in names:
        low = n.lower()
        if "budget" in low and "detail" in low and "explication" not in low:
            return n
    return None


def _map_headers(header_row: list[Any]) -> dict[str, int]:
    idx: dict[str, int] = {}
    for i, v in enumerate(header_row):
        k = _norm_header(v)
        if k:
            idx[k] = i
    aliases = {
        "lvl.": "lvl", "lvl": "lvl",
        "ar.": "ar", "ar": "ar",
        "el.": "el", "el": "el",
        "se.": "se", "se": "se",
        "code ratio": "ratio_code",
        "description de l'article": "label",
        "option": "option",
        "quantité": "quantity", "quantite": "quantity",
        "udm base": "unit",
        "coût unitaire": "unit_cost", "cout unitaire": "unit_cost",
        "total sans inflation": "total",
        "inflation": "inflation",
        "total avec inflation": "total_inflation",
        "commentaires": "comment",
    }
    mapped: dict[str, int] = {}
    for raw, i in idx.items():
        key = aliases.get(raw)
        if key:
            mapped[key] = i
    return mapped


def _is_excluded_sheet(name: str) -> bool:
    low = name.lower()
    return "explication" in low or low in {"ratios", "articles", "tab_ratios", "tab_article"}


async def analyze_chiffrage_import(
    db: AsyncSession,
    *,
    project: ChiffrageProject,
    budget: ChiffrageBudget,
    file: UploadFile,
    user_id: int | None,
) -> ChiffrageImportBatch:
    filename = (file.filename or "").strip()
    if not filename:
        raise ValueError("Nom de fichier manquant.")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Format invalide. Seuls les fichiers .xlsx sont acceptés.")

    content = await file.read()
    if not content:
        raise ValueError("Fichier vide.")
    if len(content) > MAX_IMPORT_BYTES:
        raise ValueError("Fichier trop volumineux (max 25 Mo).")

    file_hash = _sha256_bytes(content)

    # duplicate detection (informational, blocking duplicate validation later by status/hash)
    existing_hash = (await db.execute(
        select(ChiffrageImportBatch).where(
            ChiffrageImportBatch.budget_id == budget.id,
            ChiffrageImportBatch.file_hash_sha256 == file_hash,
            ChiffrageImportBatch.status.in_(["analyzed", "validated", "integrated"]),
        ).order_by(ChiffrageImportBatch.id.desc())
    )).scalars().first()

    # store source file
    root = _storage_root()
    batch_ref = uuid.uuid4().hex
    safe_name = "".join(c for c in Path(filename).name if c.isalnum() or c in ("-", "_", ".", " ")).strip() or "import.xlsx"
    storage_dir = root / str(project.id) / str(budget.id)
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_path = storage_dir / f"{batch_ref}_{safe_name}"
    stored_path.write_bytes(content)

    # parse workbook
    try:
        from openpyxl import load_workbook
        wb_formulas = load_workbook(filename=str(stored_path), read_only=False, data_only=False)
        wb_cached = load_workbook(filename=str(stored_path), read_only=False, data_only=True)
    except Exception as exc:
        try:
            stored_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise ValueError(f"Fichier Excel invalide ou illisible: {exc}")

    sheet_name = _detect_sheet_name(wb_formulas)
    if not sheet_name or sheet_name not in wb_formulas.sheetnames or _is_excluded_sheet(sheet_name):
        raise ValueError("Feuille 'Budget Details' / Tab_Chiffrage introuvable. Import refusé.")

    ws_f = wb_formulas[sheet_name]
    ws_c = wb_cached[sheet_name] if sheet_name in wb_cached.sheetnames else ws_f

    # find header row (first row containing Lvl and Code ratio/Description)
    header_row_idx = None
    headers_map: dict[str, int] = {}
    for i, row in enumerate(ws_f.iter_rows(min_row=1, max_row=30, values_only=True), start=1):
        mapped = _map_headers(list(row))
        if "lvl" in mapped and ("label" in mapped or "ratio_code" in mapped) and ("ar" in mapped or "el" in mapped):
            header_row_idx = i
            headers_map = mapped
            break
    if not header_row_idx:
        raise ValueError("Structure Tab_Chiffrage invalide: en-têtes requis introuvables (Lvl/Ar/El/Se/Code ratio/Description).")

    batch = ChiffrageImportBatch(
        reference=batch_ref,
        project_id=project.id,
        budget_id=budget.id,
        file_name=filename,
        file_storage_path=str(stored_path),
        file_hash_sha256=file_hash,
        file_size=len(content),
        mime_type=file.content_type,
        source_sheet=sheet_name,
        status="analyzed",
        uploaded_by=user_id,
        anomaly_summary={"duplicate_hash_detected": bool(existing_hash), "duplicate_batch_id": existing_hash.id if existing_hash else None},
    )
    db.add(batch)
    await db.flush()

    rows_total = 0
    rows_level5 = 0
    rows_importable = 0
    rows_warning = 0
    rows_blocking = 0
    rows_unresolved_formula = 0
    rows_missing_hierarchy = 0

    max_col = max(headers_map.values()) + 1
    current_ar = current_el = current_se = None
    for row_idx in range(header_row_idx + 1, ws_f.max_row + 1):
        f_row = [ws_f.cell(row=row_idx, column=c + 1) for c in range(max_col)]
        c_row = [ws_c.cell(row=row_idx, column=c + 1) for c in range(max_col)]
        # skip fully empty
        if all((cell.value is None or str(cell.value).strip() == "") for cell in f_row):
            continue
        rows_total += 1

        def gv(key: str):
            pos = headers_map.get(key)
            return f_row[pos] if pos is not None and pos < len(f_row) else None

        def gcv(key: str):
            pos = headers_map.get(key)
            return c_row[pos] if pos is not None and pos < len(c_row) else None

        lvl_cell_f = gv("lvl")
        lvl_cell_c = gcv("lvl")
        lvl_raw = lvl_cell_c.value if (lvl_cell_c is not None and lvl_cell_c.value is not None) else (lvl_cell_f.value if lvl_cell_f is not None else None)
        try:
            level = int(float(lvl_raw)) if lvl_raw is not None and str(lvl_raw).strip() != "" else None
        except Exception:
            level = None
        area_raw = _to_text(gv("ar").value) if gv("ar") is not None else None
        element_raw = _to_text(gv("el").value) if gv("el") is not None else None
        subelement_raw = _to_text(gv("se").value) if gv("se") is not None else None
        if area_raw:
            current_ar = area_raw
            current_el = None
            current_se = None
        if element_raw:
            current_el = element_raw
            current_se = None
        if subelement_raw:
            current_se = subelement_raw
        # propagate hierarchy for L5/detail rows
        if level in (2, 3, 4, 5):
            area = current_ar
            element = current_el
            subelement = current_se
        else:
            area = area_raw or current_ar
            element = element_raw or current_el
            subelement = subelement_raw or current_se
        ratio_code = _to_text(gv("ratio_code").value) if gv("ratio_code") is not None else None
        label = _to_text(gv("label").value) if gv("label") is not None else None
        option_phase = _to_text(gv("option").value) if gv("option") is not None else None
        unit = _to_text(gv("unit").value) if gv("unit") is not None else None

        qty_cell_f = gv("quantity")
        qty_cell_c = gcv("quantity")
        formula_origin = computed_cached = imported_value = None
        resolution_status = "missing"
        anomaly_codes: list[str] = []
        anomaly_messages: list[str] = []
        if qty_cell_f is not None:
            formula_origin, computed_cached, imported_value, resolution_status, anomaly_codes, anomaly_messages = _cell_formula_and_cached(qty_cell_f, qty_cell_c)

        unit_cost = _to_decimal_text(gcv("unit_cost").value if gcv("unit_cost") is not None else (gv("unit_cost").value if gv("unit_cost") is not None else None))
        total_raw = _to_decimal_text(gcv("total").value if gcv("total") is not None else (gv("total").value if gv("total") is not None else None))
        inflation_raw = _to_decimal_text(gcv("inflation").value if gcv("inflation") is not None else (gv("inflation").value if gv("inflation") is not None else None))
        total_inflation_raw = _to_decimal_text(gcv("total_inflation").value if gcv("total_inflation") is not None else (gv("total_inflation").value if gv("total_inflation") is not None else None))

        is_blocking = False
        if level == 5:
            rows_level5 += 1
            # hierarchy checks
            if not (area or element or subelement):
                anomaly_codes.append("MISSING_HIERARCHY")
                anomaly_messages.append("Ligne L5 sans rattachement hiérarchique (Ar/El/Se).")
                is_blocking = True
                rows_missing_hierarchy += 1
            if not (ratio_code or label):
                anomaly_codes.append("MISSING_LABEL_OR_RATIO")
                anomaly_messages.append("Ligne L5 sans code ratio ni libellé.")
                is_blocking = True
            if resolution_status == "unresolved_formula":
                rows_unresolved_formula += 1
                is_blocking = True
            if resolution_status == "invalid_format":
                is_blocking = True
            if not is_blocking:
                rows_importable += 1
        else:
            # aggregate rows are kept for traceability but not importable as L5 data
            if level is None and (ratio_code or label or total_raw):
                anomaly_codes.append("UNKNOWN_LEVEL")
                anomaly_messages.append("Niveau hiérarchique absent/illisible.")

        if anomaly_codes and not is_blocking:
            rows_warning += 1
        if is_blocking:
            rows_blocking += 1

        raw_payload = {
            "row_number": row_idx,
            "Lvl.": lvl_raw,
            "Ar.": area,
            "El.": element,
            "Se.": subelement,
            "Code ratio": ratio_code,
            "Description": label,
            "Option": option_phase,
            "Quantite": _to_text(gv("quantity").value) if gv("quantity") is not None else None,
            "UdM": unit,
            "PU": _to_text(gv("unit_cost").value) if gv("unit_cost") is not None else None,
            "Total": total_raw,
            "Inflation": inflation_raw,
            "TotalInflation": total_inflation_raw,
        }
        fingerprint = hashlib.sha256(json.dumps(raw_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()

        db.add(ChiffrageImportStagedRow(
            batch_id=batch.id,
            row_number=row_idx,
            level=level,
            area_code=area,
            element_code=element,
            subelement_code=subelement,
            ratio_code=ratio_code,
            label_raw=label,
            option_phase=option_phase,
            quantity_raw=_to_text(gv("quantity").value) if gv("quantity") is not None else None,
            unit_raw=unit,
            unit_cost_raw=_to_text(gv("unit_cost").value) if gv("unit_cost") is not None else None,
            formula_origin=formula_origin,
            computed_value_in_file=computed_cached,
            imported_value=imported_value,
            resolution_status=resolution_status,
            total_raw=total_raw,
            inflation_raw=inflation_raw,
            total_inflation_raw=total_inflation_raw,
            fingerprint=fingerprint,
            anomaly_codes=anomaly_codes or None,
            anomaly_messages=anomaly_messages or None,
            is_blocking=is_blocking,
            raw_payload=raw_payload,
        ))

    batch.rows_total = rows_total
    batch.rows_level5 = rows_level5
    batch.rows_importable = rows_importable
    batch.rows_warning = rows_warning
    batch.rows_blocking = rows_blocking
    batch.rows_unresolved_formula = rows_unresolved_formula
    batch.rows_missing_hierarchy = rows_missing_hierarchy
    batch.anomaly_summary = {
        **(batch.anomaly_summary or {}),
        "sheet": sheet_name,
        "header_row": header_row_idx,
        "columns": sorted(headers_map.keys()),
        "duplicate_hash_detected": bool(existing_hash),
        "duplicate_batch_id": existing_hash.id if existing_hash else None,
    }

    await db.commit()
    await db.refresh(batch)
    return batch


async def get_import_batch(db: AsyncSession, batch_id: int) -> ChiffrageImportBatch | None:
    stmt = select(ChiffrageImportBatch).where(ChiffrageImportBatch.id == batch_id)
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_import_batches(db: AsyncSession, *, project_id: int | None = None, budget_id: int | None = None) -> list[ChiffrageImportBatch]:
    stmt = select(ChiffrageImportBatch).order_by(ChiffrageImportBatch.uploaded_at.desc(), ChiffrageImportBatch.id.desc())
    if project_id is not None:
        stmt = stmt.where(ChiffrageImportBatch.project_id == project_id)
    if budget_id is not None:
        stmt = stmt.where(ChiffrageImportBatch.budget_id == budget_id)
    return list((await db.execute(stmt)).scalars().all())


async def list_staged_rows(db: AsyncSession, batch_id: int, *, level: int | None = None, anomalies_only: bool = False, limit: int = 500) -> list[ChiffrageImportStagedRow]:
    stmt = select(ChiffrageImportStagedRow).where(ChiffrageImportStagedRow.batch_id == batch_id).order_by(ChiffrageImportStagedRow.row_number.asc())
    if level is not None:
        stmt = stmt.where(ChiffrageImportStagedRow.level == level)
    if anomalies_only:
        stmt = stmt.where(ChiffrageImportStagedRow.anomaly_codes.is_not(None))
    stmt = stmt.limit(limit)
    return list((await db.execute(stmt)).scalars().all())


async def _next_version_number(db: AsyncSession, budget_id: int) -> int:
    res = await db.execute(select(func.max(ChiffrageVersion.version_number)).where(ChiffrageVersion.budget_id == budget_id))
    current = res.scalar_one_or_none()
    return int(current or 0) + 1


def _to_decimal(value: str | None) -> Decimal | None:
    if value is None:
        return None
    s = str(value).strip().replace(" ", "").replace("\u00a0", "")
    if not s:
        return None
    if s.count(",") == 1 and s.count(".") == 0:
        s = s.replace(",", ".")
    try:
        return Decimal(s)
    except (InvalidOperation, ValueError):
        return None


def _q(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return value.quantize(Decimal("0.01"))


def _q4(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return value.quantize(Decimal("0.0001"))


def _norm_code(v: str | None) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _area_key(code: str | None) -> str | None:
    code = _norm_code(code)
    if not code:
        return None
    if "-" in code:
        return code.split("-", 1)[0].strip() or code
    return code


def _element_key(code: str | None) -> str | None:
    return _norm_code(code)


def _sub_key(code: str | None) -> str | None:
    code = _norm_code(code)
    if not code:
        return None
    if "-" in code:
        head = code.split("-", 1)[0].strip()
        if head:
            return head
    return code


async def _load_nomenclature_maps(db: AsyncSession) -> dict[str, dict]:
    rows = list((await db.execute(select(ChiffrageNomenclatureNode))).scalars().all())
    by_full = {n.full_code: n for n in rows}
    areas: dict[str, list] = {}
    elements: dict[str, list] = {}
    subs: dict[str, list] = {}
    for n in rows:
        if n.level == 2:
            areas.setdefault(n.code, []).append(n)
        elif n.level == 3:
            elements.setdefault(n.code, []).append(n)
        elif n.level == 4:
            parts = (n.full_code or "").split(":")
            if len(parts) == 3:
                subs.setdefault((parts[1], n.code), []).append(n)
            subs.setdefault(("ANY", n.code), []).append(n)
    return {"by_full": by_full, "areas": areas, "elements": elements, "subs": subs}


def _resolve_nodes(area_code: str | None, element_code: str | None, subelement_code: str | None, nom: dict) -> tuple[object | None, object | None, object | None, list[str]]:
    anomalies: list[str] = []
    area_node = element_node = sub_node = None
    ak = _area_key(area_code)
    ek = _element_key(element_code)
    sk = _sub_key(subelement_code)
    if ak:
        matches = nom["areas"].get(ak, [])
        if len(matches) == 1:
            area_node = matches[0]
        elif len(matches) > 1:
            anomalies.append("AMBIGUOUS_AREA")
        else:
            anomalies.append("UNKNOWN_AREA")
    if ek:
        matches = nom["elements"].get(ek, [])
        if len(matches) == 1:
            element_node = matches[0]
        elif len(matches) > 1:
            anomalies.append("AMBIGUOUS_ELEMENT")
        else:
            anomalies.append("UNKNOWN_ELEMENT")
    if sk and ek:
        matches = nom["subs"].get((ek, sk), [])
        if len(matches) == 1:
            sub_node = matches[0]
        elif len(matches) > 1:
            anomalies.append("AMBIGUOUS_SUBELEMENT")
        else:
            generic = nom["subs"].get(("ANY", sk), [])
            if len(generic) == 1:
                sub_node = generic[0]
            elif len(generic) > 1:
                anomalies.append("AMBIGUOUS_SUBELEMENT")
            else:
                anomalies.append("UNKNOWN_SUBELEMENT")
    elif sk:
        generic = nom["subs"].get(("ANY", sk), [])
        if len(generic) == 1:
            sub_node = generic[0]
        elif len(generic) > 1:
            anomalies.append("AMBIGUOUS_SUBELEMENT")
        else:
            anomalies.append("UNKNOWN_SUBELEMENT")
    if sub_node is not None and element_node is not None:
        parts = (sub_node.full_code or "").split(":")
        if len(parts) == 3 and parts[1] != element_node.code:
            anomalies.append("AREA_ELEMENT_SUBELEMENT_MISMATCH")
            sub_node = None
    return area_node, element_node, sub_node, anomalies


async def materialize_import_batch(db: AsyncSession, *, batch: ChiffrageImportBatch) -> dict[str, Any]:
    """Matérialise les lignes L5 + agrégats L1-L4 pour la version liée au batch.
    Idempotent: si des lignes existent déjà pour la version, ne duplique pas.
    AUCUN commit ici: l'appelant contrôle la transaction."""
    version = (await db.execute(select(ChiffrageVersion).where(ChiffrageVersion.import_batch_id == batch.id))).scalar_one_or_none()
    if not version:
        raise ValueError("Aucune version liée à ce lot d'import. Valider l'import d'abord.")
    if version.status == "validated":
        raise ValueError("Version validée immuable: matérialisation interdite.")

    existing_count = (await db.execute(select(func.count()).select_from(ChiffrageLine).where(ChiffrageLine.version_id == version.id))).scalar_one() or 0
    if existing_count > 0:
        return {"version_id": version.id, "created": False, "lines_total": int(existing_count), "l5_count": 0, "aggregate_count": 0, "anomalies": []}

    rows = list((await db.execute(
        select(ChiffrageImportStagedRow).where(ChiffrageImportStagedRow.batch_id == batch.id).order_by(ChiffrageImportStagedRow.row_number.asc())
    )).scalars().all())

    nom = await _load_nomenclature_maps(db)
    l5_lines: list[ChiffrageLine] = []
    anomalies: list[dict[str, Any]] = []

    for r in rows:
        if r.level != 5:
            continue
        area_node, element_node, sub_node, map_anomalies = _resolve_nodes(r.area_code, r.element_code, r.subelement_code, nom)
        line_anomalies = list(r.anomaly_codes or [])
        line_anomalies.extend(map_anomalies)
        if not (r.area_code or r.element_code or r.subelement_code):
            line_anomalies.append("MISSING_HIERARCHY")

        qty = _to_decimal(r.imported_value)
        unit_cost = _to_decimal(r.unit_cost_raw)
        src_amount = _to_decimal(r.total_raw)
        src_infl = _to_decimal(r.inflation_raw)
        src_total_infl = _to_decimal(r.total_inflation_raw)
        amount = src_amount
        infl = src_infl
        amount_infl = src_total_infl
        if amount is None and qty is not None and unit_cost is not None:
            amount = _q(qty * unit_cost)
            line_anomalies.append("AMOUNT_COMPUTED_FROM_QTY_PU")
        if amount_infl is None and amount is not None and infl is not None:
            amount_infl = _q(amount + infl)
        if r.resolution_status == "unresolved_formula" and qty is None:
            line_anomalies.append("UNRESOLVED_FORMULA_QTY")

        opt = (r.option_phase or "").strip()
        is_option = bool(opt and opt.lower() not in {"sans option", "sans options", "aucune", "none"})

        line = ChiffrageLine(
            version_id=version.id,
            budget_id=version.budget_id,
            project_id=version.project_id,
            import_batch_id=batch.id,
            staged_row_id=r.id,
            nomenclature_node_id=(sub_node.id if sub_node else (element_node.id if element_node else (area_node.id if area_node else None))),
            level=5,
            sort_order=r.row_number,
            area_code=_norm_code(r.area_code),
            element_code=_norm_code(r.element_code),
            subelement_code=_norm_code(r.subelement_code),
            ratio_code=_norm_code(r.ratio_code),
            label=r.label_raw,
            option_phase=_norm_code(r.option_phase),
            is_option=is_option,
            quantity=_q4(qty) if qty is not None else None,
            quantity_formula=r.formula_origin,
            quantity_resolution_status=r.resolution_status,
            unit_code=_norm_code(r.unit_raw),
            unit_cost=_q4(unit_cost) if unit_cost is not None else None,
            amount_excl_inflation=_q(amount) if amount is not None else None,
            inflation_amount=_q(infl) if infl is not None else None,
            amount_incl_inflation=_q(amount_infl) if amount_infl is not None else None,
            source_quantity=r.quantity_raw,
            source_unit_cost=r.unit_cost_raw,
            source_amount_excl_inflation=r.total_raw,
            source_inflation_amount=r.inflation_raw,
            source_amount_incl_inflation=r.total_inflation_raw,
            is_computed=False,
            source_row_number=r.row_number,
            anomaly_flags=list(dict.fromkeys(line_anomalies)) or None,
            comment=None,
        )
        l5_lines.append(line)
        if line.anomaly_flags:
            anomalies.append({"row_number": r.row_number, "codes": line.anomaly_flags})

    from collections import defaultdict

    def add_sum(bucket, key, line: ChiffrageLine):
        b = bucket[key]
        b["amount"] = (b["amount"] or Decimal("0")) + (line.amount_excl_inflation or Decimal("0"))
        b["infl"] = (b["infl"] or Decimal("0")) + (line.inflation_amount or Decimal("0"))
        b["amount_infl"] = (b["amount_infl"] or Decimal("0")) + (line.amount_incl_inflation or Decimal("0"))
        b["has_amount"] = b["has_amount"] or (line.amount_excl_inflation is not None)
        b["has_infl"] = b["has_infl"] or (line.inflation_amount is not None)
        b["has_amount_infl"] = b["has_amount_infl"] or (line.amount_incl_inflation is not None)
        if line.quantity is not None:
            unit = (line.unit_code or "").strip().lower()
            if b["qty_unit"] is None:
                b["qty_unit"] = unit
                b["qty"] = (b["qty"] or Decimal("0")) + line.quantity
            elif b["qty_unit"] == unit:
                b["qty"] = (b["qty"] or Decimal("0")) + line.quantity
            else:
                b["qty_incompatible"] = True
        b["count"] += 1

    def new_bucket():
        return {"amount": Decimal("0"), "infl": Decimal("0"), "amount_infl": Decimal("0"), "has_amount": False, "has_infl": False, "has_amount_infl": False, "qty": Decimal("0"), "qty_unit": None, "qty_incompatible": False, "count": 0}

    l4 = defaultdict(new_bucket)
    l3 = defaultdict(new_bucket)
    l2 = defaultdict(new_bucket)
    l1 = defaultdict(new_bucket)
    for line in l5_lines:
        ak = _area_key(line.area_code) or "__NO_AREA__"
        ek = _element_key(line.element_code) or "__NO_EL__"
        sk = _sub_key(line.subelement_code) or "__NO_SE__"
        add_sum(l4, (ak, ek, sk), line)
        add_sum(l3, (ak, ek), line)
        add_sum(l2, (ak,), line)
        add_sum(l1, ("TOTAL",), line)

    aggregate_lines: list[ChiffrageLine] = []
    l2_line_by_key: dict[str, ChiffrageLine] = {}
    l3_line_by_key: dict[tuple[str, str], ChiffrageLine] = {}
    l4_line_by_key: dict[tuple[str, str, str], ChiffrageLine] = {}

    def sort_key_area(k): return (k[0] == "__NO_AREA__", k[0])
    def sort_key_el(k): return (k[0] == "__NO_AREA__", k[0], k[1] == "__NO_EL__", k[1])
    def sort_key_se(k): return (k[0] == "__NO_AREA__", k[0], k[1] == "__NO_EL__", k[1], k[2] == "__NO_SE__", k[2])

    order = 0
    for (ak,) in sorted(l2.keys(), key=sort_key_area):
        b = l2[(ak,)]
        area_node = nom["areas"].get(ak, [None])[0] if ak != "__NO_AREA__" else None
        label = area_node.label_fr if area_node else (f"Area {ak}" if ak != "__NO_AREA__" else "Area non renseignée")
        line = ChiffrageLine(version_id=version.id, budget_id=version.budget_id, project_id=version.project_id, import_batch_id=batch.id,
            nomenclature_node_id=getattr(area_node, "id", None), level=2, sort_order=order,
            area_code=None if ak == "__NO_AREA__" else ak, label=label, is_computed=True,
            quantity=_q4(b["qty"]) if not b["qty_incompatible"] and b["qty_unit"] else None,
            unit_code=b["qty_unit"] if not b["qty_incompatible"] and b["qty_unit"] else None,
            amount_excl_inflation=_q(b["amount"]) if b["has_amount"] else None,
            inflation_amount=_q(b["infl"]) if b["has_infl"] else None,
            amount_incl_inflation=_q(b["amount_infl"]) if b["has_amount_infl"] else None,
            anomaly_flags=["INCOMPATIBLE_UNITS_QTY_SUM"] if b["qty_incompatible"] else None)
        aggregate_lines.append(line); l2_line_by_key[ak] = line; order += 1

    for (ak, ek) in sorted(l3.keys(), key=sort_key_el):
        b = l3[(ak, ek)]
        el_node = nom["elements"].get(ek, [None])[0] if ek != "__NO_EL__" else None
        label = el_node.label_fr if el_node else (f"Élément {ek}" if ek != "__NO_EL__" else "Élément non renseigné")
        line = ChiffrageLine(version_id=version.id, budget_id=version.budget_id, project_id=version.project_id, import_batch_id=batch.id,
            nomenclature_node_id=getattr(el_node, "id", None), level=3, sort_order=order,
            area_code=None if ak == "__NO_AREA__" else ak, element_code=None if ek == "__NO_EL__" else ek,
            label=label, is_computed=True,
            quantity=_q4(b["qty"]) if not b["qty_incompatible"] and b["qty_unit"] else None,
            unit_code=b["qty_unit"] if not b["qty_incompatible"] and b["qty_unit"] else None,
            amount_excl_inflation=_q(b["amount"]) if b["has_amount"] else None,
            inflation_amount=_q(b["infl"]) if b["has_infl"] else None,
            amount_incl_inflation=_q(b["amount_infl"]) if b["has_amount_infl"] else None,
            anomaly_flags=["INCOMPATIBLE_UNITS_QTY_SUM"] if b["qty_incompatible"] else None)
        aggregate_lines.append(line); l3_line_by_key[(ak, ek)] = line; order += 1

    for (ak, ek, sk) in sorted(l4.keys(), key=sort_key_se):
        b = l4[(ak, ek, sk)]
        sub_node = None
        if sk != "__NO_SE__" and ek != "__NO_EL__":
            matches = nom["subs"].get((ek, sk), [])
            sub_node = matches[0] if len(matches) == 1 else None
        label = sub_node.label_fr if sub_node else (f"Sous-élément {sk}" if sk != "__NO_SE__" else "Sous-élément non renseigné")
        line = ChiffrageLine(version_id=version.id, budget_id=version.budget_id, project_id=version.project_id, import_batch_id=batch.id,
            nomenclature_node_id=getattr(sub_node, "id", None), level=4, sort_order=order,
            area_code=None if ak == "__NO_AREA__" else ak, element_code=None if ek == "__NO_EL__" else ek,
            subelement_code=None if sk == "__NO_SE__" else sk,
            label=label, is_computed=True,
            quantity=_q4(b["qty"]) if not b["qty_incompatible"] and b["qty_unit"] else None,
            unit_code=b["qty_unit"] if not b["qty_incompatible"] and b["qty_unit"] else None,
            amount_excl_inflation=_q(b["amount"]) if b["has_amount"] else None,
            inflation_amount=_q(b["infl"]) if b["has_infl"] else None,
            amount_incl_inflation=_q(b["amount_infl"]) if b["has_amount_infl"] else None,
            anomaly_flags=["INCOMPATIBLE_UNITS_QTY_SUM"] if b["qty_incompatible"] else None)
        aggregate_lines.append(line); l4_line_by_key[(ak, ek, sk)] = line; order += 1

    l1b = l1[("TOTAL",)] if ("TOTAL",) in l1 else new_bucket()
    l1_line = ChiffrageLine(version_id=version.id, budget_id=version.budget_id, project_id=version.project_id, import_batch_id=batch.id,
        level=1, sort_order=-1, label="TOTAL", is_computed=True,
        amount_excl_inflation=_q(l1b["amount"]) if l1b["has_amount"] else None,
        inflation_amount=_q(l1b["infl"]) if l1b["has_infl"] else None,
        amount_incl_inflation=_q(l1b["amount_infl"]) if l1b["has_amount_infl"] else None)
    aggregate_lines.insert(0, l1_line)

    db.add_all(aggregate_lines)
    db.add_all(l5_lines)
    await db.flush()

    l1_id = l1_line.id
    for ak, line in l2_line_by_key.items():
        line.parent_line_id = l1_id
    for (ak, ek), line in l3_line_by_key.items():
        parent = l2_line_by_key.get(ak)
        line.parent_line_id = parent.id if parent else l1_id
    for (ak, ek, sk), line in l4_line_by_key.items():
        parent = l3_line_by_key.get((ak, ek)) or l2_line_by_key.get(ak)
        line.parent_line_id = parent.id if parent else l1_id
    for line in l5_lines:
        ak = _area_key(line.area_code) or "__NO_AREA__"
        ek = _element_key(line.element_code) or "__NO_EL__"
        sk = _sub_key(line.subelement_code) or "__NO_SE__"
        parent = l4_line_by_key.get((ak, ek, sk)) or l3_line_by_key.get((ak, ek)) or l2_line_by_key.get(ak)
        line.parent_line_id = parent.id if parent else l1_id

    version.total_excl_inflation = l1_line.amount_excl_inflation
    version.total_inflation = l1_line.inflation_amount
    version.total_incl_inflation = l1_line.amount_incl_inflation

    return {"version_id": version.id, "created": True, "lines_total": len(aggregate_lines) + len(l5_lines), "l5_count": len(l5_lines), "aggregate_count": len(aggregate_lines), "anomalies": anomalies[:200]}


async def validate_import_batch(db: AsyncSession, *, batch: ChiffrageImportBatch, user_id: int | None) -> ChiffrageVersion:
    # Recheck status / double validation
    if batch.status in {"validated", "integrated"}:
        existing = (await db.execute(select(ChiffrageVersion).where(ChiffrageVersion.import_batch_id == batch.id))).scalar_one_or_none()
        if existing:
            await materialize_import_batch(db, batch=batch)
            await db.commit()
            await db.refresh(existing)
            return existing
        raise ValueError("Ce lot d'import est déjà validé.")

    blocking_count = (await db.execute(
        select(func.count()).select_from(ChiffrageImportStagedRow).where(
            ChiffrageImportStagedRow.batch_id == batch.id,
            ChiffrageImportStagedRow.is_blocking.is_(True),
            ChiffrageImportStagedRow.level == 5,
        )
    )).scalar_one() or 0
    if blocking_count > 0:
        raise ValueError(f"Validation impossible: {blocking_count} ligne(s) L5 en anomalie bloquante.")

    budget = (await db.execute(select(ChiffrageBudget).where(ChiffrageBudget.id == batch.budget_id))).scalar_one_or_none()
    if not budget:
        raise ValueError("Budget introuvable pour ce lot d'import.")
    if budget.project_id != batch.project_id:
        raise ValueError("Incohérence projet/budget sur le lot d'import.")

    version_number = await _next_version_number(db, batch.budget_id)
    version = ChiffrageVersion(
        budget_id=batch.budget_id,
        project_id=batch.project_id,
        version_number=version_number,
        label=f"Import {batch.file_name} v{version_number}",
        source_type="excel_import",
        import_batch_id=batch.id,
        status="draft",
        is_baseline=False,
        currency_code="EUR",
        comment=f"Créé depuis import {batch.reference}",
        created_by=user_id,
    )
    db.add(version)
    batch.status = "integrated"
    batch.validated_at = datetime.now(timezone.utc)
    await db.flush()

    await materialize_import_batch(db, batch=batch)

    await db.commit()
    await db.refresh(version)
    return version


async def get_version(db: AsyncSession, version_id: int) -> ChiffrageVersion | None:
    return (await db.execute(select(ChiffrageVersion).where(ChiffrageVersion.id == version_id))).scalar_one_or_none()


async def list_versions(db: AsyncSession, *, budget_id: int) -> list[ChiffrageVersion]:
    stmt = select(ChiffrageVersion).where(ChiffrageVersion.budget_id == budget_id).order_by(ChiffrageVersion.version_number.desc(), ChiffrageVersion.id.desc())
    return list((await db.execute(stmt)).scalars().all())


async def list_version_lines(
    db: AsyncSession,
    *,
    version_id: int,
    level: int | None = None,
    parent_line_id: int | None = None,
    anomalies_only: bool = False,
    limit: int = 2000,
) -> list[ChiffrageLine]:
    stmt = select(ChiffrageLine).where(ChiffrageLine.version_id == version_id).order_by(ChiffrageLine.level.asc(), ChiffrageLine.sort_order.asc(), ChiffrageLine.id.asc())
    if level is not None:
        stmt = stmt.where(ChiffrageLine.level == level)
    if parent_line_id is not None:
        stmt = stmt.where(ChiffrageLine.parent_line_id == parent_line_id)
    if anomalies_only:
        stmt = stmt.where(ChiffrageLine.anomaly_flags.is_not(None))
    stmt = stmt.limit(limit)
    return list((await db.execute(stmt)).scalars().all())
