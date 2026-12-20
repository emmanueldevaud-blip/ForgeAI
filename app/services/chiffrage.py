from pathlib import Path
import hashlib
import math
from decimal import Decimal
from datetime import datetime, date, timedelta, timezone
from fastapi import UploadFile
from openpyxl import load_workbook
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.chiffrage import (
    ChiffrageBudget,
    ChiffrageNomenclatureNode,
    ChiffrageProject,
    ChiffrageProjectHousing,
    ChiffrageProjectWorship,
    ChiffrageVersion,
    ChiffrageBudgetDetail,
    ChiffrageBudgetEdeDetail,
    ChiffrageStandardArticleCost,
    ChiffrageCatalogueArticle,
    ChiffrageRatio,
    ChiffrageRatioLine,
    ChiffrageArticleUnitConversion,
    ChiffrageCostDetail,
)
from app.schemas.chiffrage import BudgetCreate, BudgetUpdate, ProjectCreate, ProjectUpdate

ACTIVE_TYPOLOGIES = {"LOGEMENT", "SALLE_DE_CULTE"}


def _normalize_typology(value: str) -> str:
    v = (value or "").strip().upper()
    if v not in ACTIVE_TYPOLOGIES:
        raise ValueError("Typologie non supportée. Typologies actives: LOGEMENT, SALLE_DE_CULTE.")
    return v


def _apply_project_fields(project: ChiffrageProject, data: dict) -> None:
    for field in [
        "reference", "name", "typology", "building_id", "site_id", "location_country",
        "location_region", "location_city", "location_number", "site_name", "reference_year", "study_phase",
        "project_category", "land_area_m2", "building_area_m2", "floor_area_m2", "seats_count",
        "currency_code", "description", "status",
    ]:
        if field in data:
            setattr(project, field, data[field])


def _sync_typology_detail(project: ChiffrageProject, housing_detail: dict | None, worship_detail: dict | None) -> None:
    """Sync 1-1 typology detail without lazy-loading unloaded relationships."""
    if project.typology == "LOGEMENT":
        # Remove worship detail if present in identity map
        if "worship_detail" in project.__dict__:
            project.worship_detail = None
        existing = project.__dict__.get("housing_detail")
        detail = existing or ChiffrageProjectHousing()
        payload = housing_detail or {}
        for k in ["housing_units_count", "total_habitable_area_m2", "buildings_count", "housing_type"]:
            if k in payload:
                setattr(detail, k, payload[k])
        project.housing_detail = detail
    elif project.typology == "SALLE_DE_CULTE":
        if "housing_detail" in project.__dict__:
            project.housing_detail = None
        existing = project.__dict__.get("worship_detail")
        detail = existing or ChiffrageProjectWorship()
        payload = worship_detail or {}
        for k in ["seating_capacity", "main_hall_area_m2", "annex_areas_m2"]:
            if k in payload:
                setattr(detail, k, payload[k])
        project.worship_detail = detail
    else:
        raise ValueError("Typologie non supportée.")


async def _ensure_unique_reference(db: AsyncSession, reference: str | None, exclude_id: int | None = None) -> None:
    if not reference:
        return
    q = select(ChiffrageProject.id).where(ChiffrageProject.reference == reference)
    if exclude_id is not None:
        q = q.where(ChiffrageProject.id != exclude_id)
    res = await db.execute(q)
    if res.scalar_one_or_none() is not None:
        raise ValueError("La référence projet existe déjà.")


async def project_has_budget_or_version(db: AsyncSession, project_id: int) -> bool:
    bq = select(func.count()).select_from(ChiffrageBudget).where(ChiffrageBudget.project_id == project_id)
    vq = select(func.count()).select_from(ChiffrageVersion).where(ChiffrageVersion.project_id == project_id)
    b = (await db.execute(bq)).scalar_one() or 0
    v = (await db.execute(vq)).scalar_one() or 0
    return (b + v) > 0


async def list_projects(
    db: AsyncSession,
    *,
    q: str | None = None,
    typology: str | None = None,
    status: str | None = None,
    reference_year: int | None = None,
    study_phase: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[ChiffrageProject], int]:
    stmt = select(ChiffrageProject).options(
        selectinload(ChiffrageProject.housing_detail),
        selectinload(ChiffrageProject.worship_detail),
    )
    count_stmt = select(func.count()).select_from(ChiffrageProject)

    filters = []
    if q:
        like = f"%{q.strip()}%"
        filters.append(or_(ChiffrageProject.name.ilike(like), ChiffrageProject.reference.ilike(like), ChiffrageProject.location_city.ilike(like)))
    if typology:
        filters.append(ChiffrageProject.typology == _normalize_typology(typology))
    if status:
        filters.append(ChiffrageProject.status == status)
    if reference_year is not None:
        filters.append(ChiffrageProject.reference_year == reference_year)
    if study_phase:
        filters.append(ChiffrageProject.study_phase == study_phase)

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = (await db.execute(count_stmt)).scalar_one() or 0
    stmt = stmt.order_by(ChiffrageProject.updated_at.desc(), ChiffrageProject.id.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().unique().all()
    return list(items), int(total)


async def get_project(db: AsyncSession, project_id: int) -> ChiffrageProject | None:
    stmt = (
        select(ChiffrageProject)
        .where(ChiffrageProject.id == project_id)
        .options(
            selectinload(ChiffrageProject.housing_detail),
            selectinload(ChiffrageProject.worship_detail),
            selectinload(ChiffrageProject.budgets).selectinload(ChiffrageBudget.versions),
        )
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_project(db: AsyncSession, payload: ProjectCreate, user_id: int | None) -> ChiffrageProject:
    data = payload.model_dump()
    data["typology"] = _normalize_typology(data["typology"])
    await _ensure_unique_reference(db, data.get("reference"))

    housing_detail = data.pop("housing_detail", None)
    worship_detail = data.pop("worship_detail", None)
    project = ChiffrageProject(created_by=user_id, updated_by=user_id)
    _apply_project_fields(project, data)
    db.add(project)
    await db.flush()  # get project.id

    # Only keep detail matching typology
    if project.typology == "LOGEMENT":
        _sync_typology_detail(project, housing_detail, None)
    else:
        _sync_typology_detail(project, None, worship_detail)

    await db.commit()
    return await get_project(db, project.id)  # type: ignore[return-value]


async def update_project(db: AsyncSession, project: ChiffrageProject, payload: ProjectUpdate, user_id: int | None) -> ChiffrageProject:
    data = payload.model_dump(exclude_unset=True)
    if "reference" in data:
        await _ensure_unique_reference(db, data.get("reference"), exclude_id=project.id)

    new_typology = data.get("typology")
    if new_typology is not None:
        new_typology = _normalize_typology(new_typology)
        if new_typology != project.typology:
            if await project_has_budget_or_version(db, project.id):
                raise ValueError("Le changement de typologie est interdit dès qu'un budget ou une version existe.")
            project.typology = new_typology
        data["typology"] = new_typology

    housing_detail = data.pop("housing_detail", None)
    worship_detail = data.pop("worship_detail", None)
    _apply_project_fields(project, data)
    project.updated_by = user_id

    # Sync details: if typology changed or detail provided, keep consistent.
    if project.typology == "LOGEMENT":
        _sync_typology_detail(project, housing_detail, None)
    else:
        _sync_typology_detail(project, None, worship_detail)

    await db.commit()
    return await get_project(db, project.id)  # type: ignore[return-value]


async def set_project_archived(db: AsyncSession, project: ChiffrageProject, archived: bool, user_id: int | None) -> ChiffrageProject:
    project.status = "archived" if archived else "active"
    project.updated_by = user_id
    await db.commit()
    return await get_project(db, project.id)  # type: ignore[return-value]


async def get_budget(db: AsyncSession, budget_id: int) -> ChiffrageBudget | None:
    stmt = select(ChiffrageBudget).where(ChiffrageBudget.id == budget_id).options(selectinload(ChiffrageBudget.versions))
    return (await db.execute(stmt)).scalar_one_or_none()


async def list_budgets(db: AsyncSession, project_id: int) -> list[ChiffrageBudget]:
    stmt = (
        select(ChiffrageBudget)
        .where(ChiffrageBudget.project_id == project_id)
        .options(selectinload(ChiffrageBudget.versions))
        .order_by(ChiffrageBudget.created_at.desc(), ChiffrageBudget.id.desc())
    )
    return list((await db.execute(stmt)).scalars().unique().all())


async def create_budget(db: AsyncSession, project: ChiffrageProject, payload: BudgetCreate, user_id: int | None) -> ChiffrageBudget:
    budget = ChiffrageBudget(
        project_id=project.id,
        name=payload.name.strip(),
        phase=payload.phase,
        status=payload.status,
        notes=payload.notes,
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(budget)
    await db.commit()
    return await get_budget(db, budget.id)  # type: ignore[return-value]


async def update_budget(db: AsyncSession, budget: ChiffrageBudget, payload: BudgetUpdate, user_id: int | None) -> ChiffrageBudget:
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        budget.name = data["name"].strip()
    if "phase" in data:
        budget.phase = data["phase"]
    if "status" in data and data["status"] is not None:
        budget.status = data["status"]
    if "notes" in data:
        budget.notes = data["notes"]
    budget.updated_by = user_id
    await db.commit()
    return await get_budget(db, budget.id)  # type: ignore[return-value]


def project_counts(project: ChiffrageProject) -> dict:
    budgets = list(project.budgets or [])
    versions = [v for b in budgets for v in (b.versions or [])]
    return {
        "budgets_count": len(budgets),
        "versions_count": len(versions),
        "has_baseline": any(bool(v.is_baseline) for v in versions),
    }


async def list_nomenclature_nodes(
    db: AsyncSession,
    *,
    level: int | None = None,
    parent_id: int | None = None,
    typology_scope: str | None = None,
    active_only: bool = False,
    search: str | None = None,
) -> list[ChiffrageNomenclatureNode]:
    stmt = select(ChiffrageNomenclatureNode).order_by(ChiffrageNomenclatureNode.level.asc(), ChiffrageNomenclatureNode.sort_order.asc(), ChiffrageNomenclatureNode.code.asc())
    if level is not None:
        stmt = stmt.where(ChiffrageNomenclatureNode.level == level)
    if parent_id is not None:
        stmt = stmt.where(ChiffrageNomenclatureNode.parent_id == parent_id)
    if typology_scope:
        stmt = stmt.where(ChiffrageNomenclatureNode.typology_scope == typology_scope)
    if active_only:
        stmt = stmt.where(ChiffrageNomenclatureNode.is_active.is_(True))
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where((ChiffrageNomenclatureNode.code.ilike(like)) | (ChiffrageNomenclatureNode.label_fr.ilike(like)) | (ChiffrageNomenclatureNode.full_code.ilike(like)))
    return list((await db.execute(stmt)).scalars().all())



def _to_int(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        return int(float(str(v).strip().replace(" ", "")))
    except Exception:
        return None

def _to_datetime(v):
    if v is None or str(v).strip() == "":
        return None
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    try:
        # try common formats
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y"):
            try:
                return datetime.strptime(str(v).strip(), fmt)
            except Exception:
                pass
    except Exception:
        pass
    return None

def _to_decimal(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        from decimal import Decimal
        return Decimal(str(v).strip().replace(" ", "").replace(",", "."))
    except Exception:
        return None

def _map_project_status(v):
    s = str(v or "").strip().lower()
    if s in {"active", "actif", "en cours", "open", "ouvert", "unapproved", "non approuvé", "non approuve"}:
        return "active"
    if s in {"closed", "cancelled", "canceled", "annulé", "annule", "archived", "archivé"}:
        return "archived"
    return "active" if not s else "archived"

def _norm_str(v):
    if v is None:
        return None
    s = str(v).strip()
    return s or None

def _values_equal(old, new):
    if old is None and new is None:
        return True
    if isinstance(old, Decimal) or isinstance(new, Decimal):
        try:
            from decimal import Decimal as D
            o = D(str(old)) if old is not None else None
            n = D(str(new)) if new is not None else None
            return o == n
        except Exception:
            return str(old) == str(new)
    if isinstance(old, int) or isinstance(new, int):
        try:
            return (int(old) if old is not None else None) == (int(new) if new is not None else None)
        except Exception:
            return str(old) == str(new)
    return str(old or "").strip() == str(new or "").strip()

PROJECT_IMPORT_FIELDS = [
    ("reference", "Project No."),
    ("name", "Project"),
    ("location_country", "Geo Name"),
    ("location_number", "Location Number"),
    ("project_category", "Project Category Local Description"),
    ("building_area_m2", "Building Area"),
    ("land_area_m2", "Property Area"),
    ("seats_count", "Seats"),
    ("status", "Project Status"),
]

def _parse_projects_excel_content(content: bytes):
    from io import BytesIO
    wb = load_workbook(filename=BytesIO(content), read_only=False, data_only=True)
    ws = wb[wb.sheetnames[0]]
    headers = {}
    header_row = None
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=10, values_only=True), start=1):
        vals = [str(v).strip().lower() if v is not None else "" for v in row]
        if any("project no" in v for v in vals) and any(v == "project" or "project name" in v for v in vals):
            header_row = i
            for idx, v in enumerate(vals):
                headers[v] = idx
            break
    if not header_row:
        raise ValueError("En-tête introuvable (attendu: Project No., Project, ...).")

    def gv(row, *names):
        for name in names:
            key = name.lower()
            if key in headers:
                idx = headers[key]
                return row[idx] if idx < len(row) else None
        return None

    rows = []
    errors = []
    for i, row in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
        if not row or all(v is None or str(v).strip() == "" for v in row):
            continue
        project_no = gv(row, "Project No.", "Project No", "No", "No.")
        name = gv(row, "Project", "Project Name", "Nom")
        if name is None or str(name).strip() == "":
            continue
        reference = _norm_str(project_no)
        if reference is not None:
            try:
                if float(reference) == int(float(reference)) and "." in reference:
                    reference = str(int(float(reference)))
            except Exception:
                pass
        data = {
            "reference": reference,
            "name": str(name).strip(),
            "typology": "SALLE_DE_CULTE",
            "location_country": _norm_str(gv(row, "Geo Name", "Geo", "Pays")),
            "location_number": _norm_str(gv(row, "Location Number", "Location No", "Location")),
            "project_category": _norm_str(gv(row, "Project Category Local Description", "Project Category", "Category")),
            "building_area_m2": _to_decimal(gv(row, "Building Area", "Building area")),
            "land_area_m2": _to_decimal(gv(row, "Property Area", "Property area")),
            "seats_count": _to_int(gv(row, "Seats", "Seating")),
            "status": _map_project_status(gv(row, "Project Status", "Status")),
            "currency_code": "EUR",
        }
        rows.append({"row_num": i, "data": data})
    return rows, errors

def _serialize_value(v):
    if v is None:
        return None
    if isinstance(v, Decimal):
        s = format(v, 'f')
        if '.' in s:
            s = s.rstrip('0').rstrip('.')
        return s
    return v

async def preview_projects_import_from_excel(db: AsyncSession, *, file: UploadFile):
    content = await file.read()
    if not content:
        raise ValueError("Fichier vide.")
    rows, errors = _parse_projects_excel_content(content)

    existing = (await db.execute(select(ChiffrageProject))).scalars().all()
    by_ref = {}
    by_name = {}
    for p in existing:
        if p.reference:
            by_ref[str(p.reference).strip().lower()] = p
        if p.name:
            by_name[str(p.name).strip().lower()] = p

    result_rows = []
    summary = {"create": 0, "update": 0, "unchanged": 0, "duplicates_in_file": 0, "errors": len(errors)}
    seen_refs = set()
    seen_names = set()

    for item in rows:
        data = item["data"]
        ref_key = str(data.get("reference") or "").strip().lower()
        name_key = str(data.get("name") or "").strip().lower()

        duplicate_in_file = False
        if ref_key and ref_key in seen_refs:
            duplicate_in_file = True
        if not ref_key and name_key and name_key in seen_names:
            duplicate_in_file = True
        if ref_key:
            seen_refs.add(ref_key)
        if name_key:
            seen_names.add(name_key)
        if duplicate_in_file:
            summary["duplicates_in_file"] += 1

        existing_proj = by_ref.get(ref_key) if ref_key else None
        if existing_proj is None:
            existing_proj = by_name.get(name_key)

        if existing_proj is None:
            summary["create"] += 1
            result_rows.append({
                "row_num": item["row_num"],
                "action": "create",
                "duplicate_in_file": duplicate_in_file,
                "existing_id": None,
                "existing_name": None,
                "data": {k: _serialize_value(v) for k, v in data.items()},
                "changes": [],
            })
            continue

        changes = []
        for field, label in PROJECT_IMPORT_FIELDS:
            new_val = data.get(field)
            old_val = getattr(existing_proj, field, None)
            if field in {"building_area_m2", "land_area_m2"}:
                equal = _values_equal(old_val, new_val)
            elif field == "seats_count":
                equal = (int(old_val) if old_val is not None else None) == (int(new_val) if new_val is not None else None)
            else:
                equal = (str(old_val).strip() if old_val is not None else None) == (str(new_val).strip() if new_val is not None else None)
                if (old_val is None or str(old_val).strip() == "") and (new_val is None or str(new_val).strip() == ""):
                    equal = True
            if not equal:
                changes.append({
                    "field": field,
                    "label": label,
                    "old": _serialize_value(old_val),
                    "new": _serialize_value(new_val),
                })

        if changes:
            summary["update"] += 1
            result_rows.append({
                "row_num": item["row_num"],
                "action": "update",
                "duplicate_in_file": duplicate_in_file,
                "existing_id": existing_proj.id,
                "existing_name": existing_proj.name,
                "data": {k: _serialize_value(v) for k, v in data.items()},
                "changes": changes,
            })
        else:
            summary["unchanged"] += 1

    return {
        "source_file": file.filename,
        "total_rows": len(rows),
        "summary": summary,
        "rows": result_rows,
        "errors": errors[:50],
    }

async def apply_projects_import(db: AsyncSession, *, payload: dict, user_id: int | None = None):
    creates = payload.get("creates") or []
    updates = payload.get("updates") or []
    created = updated = skipped = 0
    errors = []

    for item in creates:
        data = dict(item or {})
        name = (data.get("name") or "").strip()
        if not name:
            skipped += 1
            continue
        reference = _norm_str(data.get("reference"))
        existing = None
        if reference:
            existing = (await db.execute(select(ChiffrageProject).where(ChiffrageProject.reference == reference))).scalar_one_or_none()
        if existing is None:
            existing = (await db.execute(select(ChiffrageProject).where(func.lower(ChiffrageProject.name) == name.lower()))).scalar_one_or_none()
        if existing:
            skipped += 1
            continue
        try:
            obj = ChiffrageProject(created_by=user_id, updated_by=user_id)
            _apply_project_fields(obj, {
                "reference": reference,
                "name": name,
                "typology": "SALLE_DE_CULTE",
                "location_country": _norm_str(data.get("location_country")),
                "location_number": _norm_str(data.get("location_number")),
                "project_category": _norm_str(data.get("project_category")),
                "building_area_m2": _to_decimal(data.get("building_area_m2")),
                "land_area_m2": _to_decimal(data.get("land_area_m2")),
                "seats_count": _to_int(data.get("seats_count")),
                "status": _map_project_status(data.get("status")),
                "currency_code": "EUR",
            })
            db.add(obj)
            await db.flush()
            created += 1
        except Exception as e:
            errors.append(f"Création {reference or name}: {e}")

    for item in updates:
        item = item or {}
        project_id = item.get("id")
        fields = item.get("fields") or {}
        if not project_id or not isinstance(fields, dict) or not fields:
            skipped += 1
            continue
        try:
            project = (await db.execute(select(ChiffrageProject).where(ChiffrageProject.id == int(project_id)))).scalar_one_or_none()
            if not project:
                errors.append(f"Mise à jour id={project_id}: projet introuvable")
                continue
            allowed = {"reference","name","location_country","location_number","project_category","building_area_m2","land_area_m2","seats_count","status"}
            clean = {}
            for k, v in fields.items():
                if k not in allowed:
                    continue
                if k in {"building_area_m2","land_area_m2"}:
                    clean[k] = _to_decimal(v)
                elif k == "seats_count":
                    clean[k] = _to_int(v)
                elif k == "status":
                    clean[k] = _map_project_status(v)
                else:
                    clean[k] = _norm_str(v)
            if not clean:
                skipped += 1
                continue
            _apply_project_fields(project, clean)
            project.updated_by = user_id
            updated += 1
        except Exception as e:
            errors.append(f"Mise à jour id={project_id}: {e}")

    await db.commit()
    return {"created": created, "updated": updated, "skipped": skipped, "errors": errors[:50], "total_errors": len(errors)}

async def import_projects_from_excel(db: AsyncSession, *, file: UploadFile, user_id: int | None = None):
    preview = await preview_projects_import_from_excel(db, file=file)
    creates = [r["data"] for r in preview["rows"] if r["action"] == "create"]
    updates = []
    for r in preview["rows"]:
        if r["action"] == "update":
            updates.append({"id": r["existing_id"], "fields": {c["field"]: c["new"] for c in r["changes"]}})
    result = await apply_projects_import(db, payload={"creates": creates, "updates": updates}, user_id=user_id)
    result["source_file"] = preview.get("source_file")
    result["unchanged"] = preview["summary"]["unchanged"]
    return result


# -------------------------
# Budget details (PT - Budget details.xlsx)
# -------------------------

BUDGET_DETAIL_COLUMNS = [
    "Project No.",
    "Project Name",
    "Project Dim. Code",
    "Project Dimension Name",
    "Item Description",
    "Quantity",
    "Base UOM Code",
    "Unit Price",
    "Material Total",
]

def _norm_budget_detail_header(value):
    return str(value or "").strip().lower().replace("  ", " ")

def _budget_detail_row_hash(row: dict) -> str:
    parts = [
        _norm_str(row.get("project_no")) or "",
        _norm_str(row.get("project_dim_code")) or "",
        _norm_str(row.get("item_description")) or "",
        "" if row.get("quantity") is None else str(row.get("quantity")),
        _norm_str(row.get("base_uom_code")) or "",
        "" if row.get("unit_price") is None else str(row.get("unit_price")),
        "" if row.get("material_total") is None else str(row.get("material_total")),
    ]
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def _parse_budget_details_xlsx(file_path: Path):
    wb = load_workbook(file_path, read_only=False, data_only=True)
    ws = wb[wb.sheetnames[0]]
    headers = {}
    header_row_idx = None
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=10, values_only=True), start=1):
        values = [_norm_budget_detail_header(v) for v in row]
        if "project no." in values and "project dim. code" in values:
            for idx, v in enumerate(values):
                if v:
                    headers[v] = idx
            header_row_idx = i
            break
    if not headers:
        raise ValueError("En-têtes budget non trouvés (Project No., Project Dim. Code...)")

    def _get(row, name):
        idx = headers.get(_norm_budget_detail_header(name))
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    rows = []
    errors = []
    seen_hashes = set()
    for i, row in enumerate(ws.iter_rows(min_row=(header_row_idx or 1) + 1, values_only=True), start=(header_row_idx or 1) + 1):
        if row is None or all(v is None or str(v).strip() == "" for v in row):
            continue
        try:
            data = {
                "project_no": _norm_str(_get(row, "Project No.")),
                "project_name": _norm_str(_get(row, "Project Name")),
                "project_dim_code": _norm_str(_get(row, "Project Dim. Code")),
                "project_dimension_name": _norm_str(_get(row, "Project Dimension Name")),
                "item_description": _norm_str(_get(row, "Item Description")),
                "quantity": _to_decimal(_get(row, "Quantity")),
                "base_uom_code": _norm_str(_get(row, "Base UOM Code")),
                "unit_price": _to_decimal(_get(row, "Unit Price")),
                "material_total": _to_decimal(_get(row, "Material Total")),
            }
            # skip totally empty key rows
            if not data["project_no"] and not data["project_dim_code"] and not data["item_description"]:
                continue
            rh = _budget_detail_row_hash(data)
            duplicate_in_file = rh in seen_hashes
            seen_hashes.add(rh)
            rows.append({"row_number": i, "row_hash": rh, "duplicate_in_file": duplicate_in_file, "data": data})
        except Exception as e:
            errors.append(f"Ligne {i}: {e}")
    return rows, errors


async def preview_budget_details_import_from_excel(db: AsyncSession, *, file: UploadFile):
    from io import BytesIO
    import tempfile, os
    suffix = Path(file.filename or "budget.xlsx").suffix or ".xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        rows, parse_errors = _parse_budget_details_xlsx(tmp_path)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass

    hashes = [r["row_hash"] for r in rows]
    existing_hashes = set()
    # batch query to avoid huge IN clauses
    chunk_size = 5000
    for i in range(0, len(hashes), chunk_size):
        chunk = hashes[i:i+chunk_size]
        if not chunk:
            continue
        res = await db.execute(select(ChiffrageBudgetDetail.row_hash).where(ChiffrageBudgetDetail.row_hash.in_(chunk)))
        existing_hashes.update(res.scalars().all())

    seen = set()
    to_create = 0
    duplicates_in_file = 0
    existing = 0
    sample_new = []
    for r in rows:
        if r["duplicate_in_file"]:
            duplicates_in_file += 1
            continue
        seen.add(r["row_hash"])
        if r["row_hash"] in existing_hashes:
            existing += 1
        else:
            to_create += 1
            if len(sample_new) < 20:
                sample_new.append(r["data"])

    return {
        "source_file": file.filename,
        "total_rows": len(rows),
        "summary": {
            "to_create": to_create,
            "existing": existing,
            "duplicates_in_file": duplicates_in_file,
            "parse_errors": len(parse_errors),
        },
        "errors": parse_errors[:50],
        "sample_new": sample_new,
    }


async def apply_budget_details_import(db: AsyncSession, *, file: UploadFile, user_id: int | None = None):
    import tempfile, os
    suffix = Path(file.filename or "budget.xlsx").suffix or ".xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        rows, parse_errors = _parse_budget_details_xlsx(tmp_path)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass

    source_file = file.filename
    unique_rows = []
    seen = set()
    duplicates_in_file = 0
    for r in rows:
        rh = r["row_hash"]
        if rh in seen:
            duplicates_in_file += 1
            continue
        seen.add(rh)
        unique_rows.append(r)

    hashes = [r["row_hash"] for r in unique_rows]
    existing_hashes = set()
    chunk_size = 5000
    for i in range(0, len(hashes), chunk_size):
        chunk = hashes[i:i+chunk_size]
        if not chunk:
            continue
        res = await db.execute(select(ChiffrageBudgetDetail.row_hash).where(ChiffrageBudgetDetail.row_hash.in_(chunk)))
        existing_hashes.update(res.scalars().all())

    created = 0
    skipped = 0
    errors = list(parse_errors[:50])
    batch = []
    batch_size = 1000
    for r in unique_rows:
        rh = r["row_hash"]
        if rh in existing_hashes:
            skipped += 1
            continue
        data = r["data"]
        try:
            batch.append(ChiffrageBudgetDetail(
                project_no=_norm_str(data.get("project_no")),
                project_name=_norm_str(data.get("project_name")),
                project_dim_code=_norm_str(data.get("project_dim_code")),
                project_dimension_name=_norm_str(data.get("project_dimension_name")),
                item_description=_norm_str(data.get("item_description")),
                quantity=_to_decimal(data.get("quantity")),
                base_uom_code=_norm_str(data.get("base_uom_code")),
                unit_price=_to_decimal(data.get("unit_price")),
                material_total=_to_decimal(data.get("material_total")),
                row_hash=rh,
                source_file=source_file,
            ))
            created += 1
            if len(batch) >= batch_size:
                db.add_all(batch)
                await db.flush()
                batch = []
        except Exception as e:
            errors.append(str(e))
    if batch:
        db.add_all(batch)
    await db.commit()
    return {"created": created, "skipped": skipped, "duplicates_in_file": duplicates_in_file, "errors": errors[:50], "total_errors": len(errors), "source_file": source_file, "total_rows": len(rows)}


async def list_budget_details(
    db: AsyncSession,
    *,
    q: str | None = None,
    project_no: str | None = None,
    project_name: str | None = None,
    project_dim_code: str | None = None,
    page: int = 1,
    page_size: int = 100,
):
    stmt = select(ChiffrageBudgetDetail)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            ChiffrageBudgetDetail.project_no.ilike(like),
            ChiffrageBudgetDetail.project_name.ilike(like),
            ChiffrageBudgetDetail.project_dim_code.ilike(like),
            ChiffrageBudgetDetail.project_dimension_name.ilike(like),
            ChiffrageBudgetDetail.item_description.ilike(like),
        ))
    if project_no:
        stmt = stmt.where(ChiffrageBudgetDetail.project_no.ilike(f"%{project_no.strip()}%"))
    if project_name:
        stmt = stmt.where(ChiffrageBudgetDetail.project_name.ilike(f"%{project_name.strip()}%"))
    if project_dim_code:
        stmt = stmt.where(ChiffrageBudgetDetail.project_dim_code.ilike(f"%{project_dim_code.strip()}%"))

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    stmt = stmt.order_by(ChiffrageBudgetDetail.project_no.asc(), ChiffrageBudgetDetail.project_dim_code.asc(), ChiffrageBudgetDetail.id.asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().all()
    return items, int(total)

async def list_budget_detail_projects(
    db: AsyncSession,
    *,
    q: str | None = None,
    project_no: str | None = None,
    project_name: str | None = None,
    project_dim_code: str | None = None,
    page: int = 1,
    page_size: int = 20,
):
    filters = []
    if q:
        like = f"%{q.strip()}%"
        filters.append(or_(
            ChiffrageBudgetDetail.project_no.ilike(like),
            ChiffrageBudgetDetail.project_name.ilike(like),
            ChiffrageBudgetDetail.project_dim_code.ilike(like),
            ChiffrageBudgetDetail.project_dimension_name.ilike(like),
            ChiffrageBudgetDetail.item_description.ilike(like),
        ))
    if project_no:
        filters.append(ChiffrageBudgetDetail.project_no.ilike(f"%{project_no.strip()}%"))
    if project_name:
        filters.append(ChiffrageBudgetDetail.project_name.ilike(f"%{project_name.strip()}%"))
    if project_dim_code:
        filters.append(ChiffrageBudgetDetail.project_dim_code.ilike(f"%{project_dim_code.strip()}%"))

    base = select(
        ChiffrageBudgetDetail.project_no.label("project_no"),
        func.max(ChiffrageBudgetDetail.project_name).label("project_name"),
        func.count(ChiffrageBudgetDetail.id).label("lines_count"),
        func.coalesce(func.sum(ChiffrageBudgetDetail.material_total), 0).label("material_total"),
    ).group_by(ChiffrageBudgetDetail.project_no)
    if filters:
        base = base.where(and_(*filters))
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    stmt = base.order_by(ChiffrageBudgetDetail.project_no.asc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(stmt)).all()
    items = [
        {
            "project_no": r.project_no,
            "project_name": r.project_name,
            "lines_count": int(r.lines_count or 0),
            "material_total": float(r.material_total or 0),
        }
        for r in rows
    ]
    return items, int(total)


async def import_budget_details_from_excel(db: AsyncSession, *, file: UploadFile, user_id: int | None = None):
    return await apply_budget_details_import(db, file=file, user_id=user_id)


# -------------------------
# Budget EDE details (FRAxxxx_D-002_CHIFFRAGE.xlsx - sheet Budget Details)
# -------------------------

def _budget_ede_row_hash(row: dict) -> str:
    parts = [
        _norm_str(row.get("project_no")) or "",
        _norm_str(row.get("project_dim_code")) or "",
        _norm_str(row.get("item_description")) or "",
        "" if row.get("quantity") is None else str(row.get("quantity")),
        _norm_str(row.get("base_uom_code")) or "",
        "" if row.get("unit_price") is None else str(row.get("unit_price")),
        "" if row.get("material_total") is None else str(row.get("material_total")),
    ]
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_budget_ede_xlsx(file_path: Path, *, project_no: str | None, project_name: str | None):
    wb = load_workbook(file_path, read_only=False, data_only=True)

    def _find_headers(candidate):
        hdrs = {}
        hdr_row = None
        for i, row in enumerate(candidate.iter_rows(min_row=1, max_row=15, values_only=True), start=1):
            values = [_norm_budget_detail_header(v) for v in row]
            has_desc = ("description de l'article" in values) or ("item description" in values)
            has_qty = ("quantity" in values) or ("quantite" in values) or ("quantité" in values)
            if has_desc and has_qty:
                for idx, v in enumerate(values):
                    if v:
                        hdrs[v] = idx
                hdr_row = i
                break
        return hdrs, hdr_row

    # Prefer exact "Budget Details" sheet, then other matching sheets (skip "Explications")
    candidates = []
    for name in wb.sheetnames:
        low = (name or "").strip().lower()
        if low == "budget details":
            candidates.insert(0, name)
        elif "budget" in low and "explication" not in low:
            candidates.append(name)
    # fallback: any sheet
    for name in wb.sheetnames:
        if name not in candidates:
            candidates.append(name)

    ws = None
    header_row_idx = None
    headers = {}
    for name in candidates:
        candidate = wb[name]
        hdrs, hdr_row = _find_headers(candidate)
        if hdrs:
            ws = candidate
            headers = hdrs
            header_row_idx = hdr_row
            # if this sheet actually has quantity data rows, use it
            has_qty = False
            for row in candidate.iter_rows(min_row=(hdr_row or 1) + 1, max_row=(hdr_row or 1) + 200, values_only=True):
                if row is None:
                    continue
                # quick check quantity column
                qty_idx = hdrs.get("quantity")
                if qty_idx is None:
                    qty_idx = hdrs.get("quantite")
                if qty_idx is None:
                    for k in ("quantité", "quantitǸ"):
                        if k in hdrs:
                            qty_idx = hdrs.get(k)
                            break
                if qty_idx is not None and qty_idx < len(row):
                    v = row[qty_idx]
                    if v is not None and str(v).strip() != "":
                        has_qty = True
                        break
            if has_qty:
                break
            # keep as fallback but continue looking for a better sheet
            # (ws/headers/header_row_idx already set)

    if not headers:
        # fallback: first sheet with any quantity-like header
        for name in wb.sheetnames:
            candidate = wb[name]
            for i, row in enumerate(candidate.iter_rows(min_row=1, max_row=15, values_only=True), start=1):
                values = [_norm_budget_detail_header(v) for v in row]
                if any(v in ("quantitǸ", "quantite", "quantité", "quantity") for v in values):
                    for idx, v in enumerate(values):
                        if v:
                            headers[v] = idx
                    header_row_idx = i
                    ws = candidate
                    break
            if headers:
                break
    if not headers:
        raise ValueError("En-têtes Budget EDE non trouvés (Description de l'article, Quantité...)")

    def _get(row, *names):
        for name in names:
            idx = headers.get(_norm_budget_detail_header(name))
            if idx is not None and idx < len(row):
                return row[idx]
        return None

    # Optional dimension name mapping from "Project Dimensions" sheet
    dim_name_map = {}
    for name in wb.sheetnames:
        if _norm_budget_detail_header(name) in ("project dimensions", "dimensions du projet", "dimensions projet"):
            ws_dim = wb[name]
            dim_headers = {}
            dim_header_row = None
            for i, row in enumerate(ws_dim.iter_rows(min_row=1, max_row=10, values_only=True), start=1):
                vals = [_norm_budget_detail_header(v) for v in row]
                if "project dimension code" in vals or "code dimension projet" in vals or "proj. dim. code" in vals:
                    for idx, v in enumerate(vals):
                        if v:
                            dim_headers[v] = idx
                    dim_header_row = i
                    break
            if dim_header_row:
                code_idx = dim_headers.get("project dimension code")
                if code_idx is None:
                    code_idx = dim_headers.get("code dimension projet")
                if code_idx is None:
                    code_idx = dim_headers.get("proj. dim. code")
                name_idx = dim_headers.get("project dimension name")
                if name_idx is None:
                    name_idx = dim_headers.get("project dimension local name")
                if name_idx is None:
                    name_idx = dim_headers.get("nom dimension projet")
                sub_idx = dim_headers.get("subelement name")
                if code_idx is not None and (name_idx is not None or sub_idx is not None):
                    for row in ws_dim.iter_rows(min_row=dim_header_row + 1, values_only=True):
                        if row is None:
                            continue
                        code = row[code_idx] if code_idx < len(row) else None
                        code_s = _norm_str(code)
                        if not code_s:
                            continue
                        nm = None
                        if sub_idx is not None and sub_idx < len(row):
                            nm = _norm_str(row[sub_idx])
                        if not nm and name_idx is not None and name_idx < len(row):
                            raw = _norm_str(row[name_idx])
                            if raw:
                                nm = raw.split(chr(92))[-1].strip() or raw
                        if nm:
                            dim_name_map[code_s] = nm
            break

    rows = []
    errors = []
    seen_hashes = set()
    for i, row in enumerate(ws.iter_rows(min_row=(header_row_idx or 1) + 1, values_only=True), start=(header_row_idx or 1) + 1):
        if row is None or all(v is None or str(v).strip() == "" for v in row):
            continue
        try:
            qty_raw = _get(row, "Quantité", "Quantite", "Quantity")
            quantity = _to_decimal(qty_raw)
            # keep only rows with a non-zero quantity
            if quantity is None or quantity == 0:
                continue
            data = {
                "project_no": _norm_str(project_no),
                "project_name": _norm_str(project_name),
                "project_dim_code": _norm_str(_get(row, "Proj. Dimension", "Project Dim. Code")),
                "project_dimension_name": _norm_str(_get(row, "Project Dimension Name")) or dim_name_map.get(_norm_str(_get(row, "Proj. Dimension", "Project Dim. Code")) or ""),
                "item_description": _norm_str(_get(row, "Description de l'article", "Item Description")),
                "quantity": quantity,
                "base_uom_code": _norm_str(_get(row, "UdM base", "Base UOM Code", "UOM")),
                "unit_price": _to_decimal(_get(row, "Coût unitaire", "Cout unitaire", "Unit Price")),
                "material_total": _to_decimal(_get(row, "Total avec inflation", "Total matériaux (USD)", "Total materiaux (USD)", "Material Total", "Total sans inflation")),
            }
            if not data["project_dim_code"] and not data["item_description"]:
                continue
            rh = _budget_ede_row_hash(data)
            duplicate_in_file = rh in seen_hashes
            seen_hashes.add(rh)
            rows.append({"row_number": i, "row_hash": rh, "duplicate_in_file": duplicate_in_file, "data": data})
        except Exception as e:
            errors.append(f"Ligne {i}: {e}")
    return rows, errors


async def preview_budget_ede_details_import_from_excel(db: AsyncSession, *, file: UploadFile, project_id: int):
    project = await db.get(ChiffrageProject, project_id)
    if not project:
        raise ValueError("Projet introuvable")
    import tempfile, os
    suffix = Path(file.filename or "budget_ede.xlsx").suffix or ".xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        rows, parse_errors = _parse_budget_ede_xlsx(tmp_path, project_no=project.reference, project_name=project.name)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass

    hashes = [r["row_hash"] for r in rows]
    existing_hashes = set()
    chunk_size = 5000
    for i in range(0, len(hashes), chunk_size):
        chunk = hashes[i:i+chunk_size]
        if not chunk:
            continue
        res = await db.execute(select(ChiffrageBudgetEdeDetail.row_hash).where(ChiffrageBudgetEdeDetail.row_hash.in_(chunk)))
        existing_hashes.update(res.scalars().all())

    to_create = 0
    duplicates_in_file = 0
    existing = 0
    sample_new = []
    for r in rows:
        if r["duplicate_in_file"]:
            duplicates_in_file += 1
            continue
        if r["row_hash"] in existing_hashes:
            existing += 1
        else:
            to_create += 1
            if len(sample_new) < 20:
                sample_new.append(r["data"])

    return {
        "source_file": file.filename,
        "project": {"id": project.id, "reference": project.reference, "name": project.name},
        "total_rows": len(rows),
        "summary": {
            "to_create": to_create,
            "existing": existing,
            "duplicates_in_file": duplicates_in_file,
            "parse_errors": len(parse_errors),
        },
        "errors": parse_errors[:50],
        "sample_new": sample_new,
    }


async def apply_budget_ede_details_import(db: AsyncSession, *, file: UploadFile, project_id: int, user_id: int | None = None):
    project = await db.get(ChiffrageProject, project_id)
    if not project:
        raise ValueError("Projet introuvable")
    import tempfile, os
    suffix = Path(file.filename or "budget_ede.xlsx").suffix or ".xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        rows, parse_errors = _parse_budget_ede_xlsx(tmp_path, project_no=project.reference, project_name=project.name)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass

    source_file = file.filename
    unique_rows = []
    seen = set()
    duplicates_in_file = 0
    for r in rows:
        rh = r["row_hash"]
        if rh in seen:
            duplicates_in_file += 1
            continue
        seen.add(rh)
        unique_rows.append(r)

    hashes = [r["row_hash"] for r in unique_rows]
    existing_hashes = set()
    chunk_size = 5000
    for i in range(0, len(hashes), chunk_size):
        chunk = hashes[i:i+chunk_size]
        if not chunk:
            continue
        res = await db.execute(select(ChiffrageBudgetEdeDetail.row_hash).where(ChiffrageBudgetEdeDetail.row_hash.in_(chunk)))
        existing_hashes.update(res.scalars().all())

    created = 0
    skipped = 0
    errors = list(parse_errors[:50])
    batch = []
    batch_size = 1000
    for r in unique_rows:
        rh = r["row_hash"]
        if rh in existing_hashes:
            skipped += 1
            continue
        data = r["data"]
        try:
            batch.append(ChiffrageBudgetEdeDetail(
                project_no=_norm_str(data.get("project_no")),
                project_name=_norm_str(data.get("project_name")),
                project_dim_code=_norm_str(data.get("project_dim_code")),
                project_dimension_name=_norm_str(data.get("project_dimension_name")),
                item_description=_norm_str(data.get("item_description")),
                quantity=_to_decimal(data.get("quantity")),
                base_uom_code=_norm_str(data.get("base_uom_code")),
                unit_price=_to_decimal(data.get("unit_price")),
                material_total=_to_decimal(data.get("material_total")),
                row_hash=rh,
                source_file=source_file,
            ))
            created += 1
            if len(batch) >= batch_size:
                db.add_all(batch)
                await db.flush()
                batch = []
        except Exception as e:
            errors.append(str(e))
    if batch:
        db.add_all(batch)
    await db.commit()
    return {"created": created, "skipped": skipped, "duplicates_in_file": duplicates_in_file, "errors": errors[:50], "total_errors": len(errors), "source_file": source_file, "total_rows": len(rows), "project": {"id": project.id, "reference": project.reference, "name": project.name}}


async def list_budget_ede_details(
    db: AsyncSession,
    *,
    q: str | None = None,
    project_no: str | None = None,
    project_name: str | None = None,
    project_dim_code: str | None = None,
    page: int = 1,
    page_size: int = 100,
):
    stmt = select(ChiffrageBudgetEdeDetail)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            ChiffrageBudgetEdeDetail.project_no.ilike(like),
            ChiffrageBudgetEdeDetail.project_name.ilike(like),
            ChiffrageBudgetEdeDetail.project_dim_code.ilike(like),
            ChiffrageBudgetEdeDetail.project_dimension_name.ilike(like),
            ChiffrageBudgetEdeDetail.item_description.ilike(like),
        ))
    if project_no:
        stmt = stmt.where(ChiffrageBudgetEdeDetail.project_no.ilike(f"%{project_no.strip()}%"))
    if project_name:
        stmt = stmt.where(ChiffrageBudgetEdeDetail.project_name.ilike(f"%{project_name.strip()}%"))
    if project_dim_code:
        stmt = stmt.where(ChiffrageBudgetEdeDetail.project_dim_code.ilike(f"%{project_dim_code.strip()}%"))

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    stmt = stmt.order_by(ChiffrageBudgetEdeDetail.project_no.asc(), ChiffrageBudgetEdeDetail.project_dim_code.asc(), ChiffrageBudgetEdeDetail.id.asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().all()
    return items, int(total)

async def list_budget_ede_detail_projects(
    db: AsyncSession,
    *,
    q: str | None = None,
    project_no: str | None = None,
    project_name: str | None = None,
    project_dim_code: str | None = None,
    page: int = 1,
    page_size: int = 20,
):
    filters = []
    if q:
        like = f"%{q.strip()}%"
        filters.append(or_(
            ChiffrageBudgetEdeDetail.project_no.ilike(like),
            ChiffrageBudgetEdeDetail.project_name.ilike(like),
            ChiffrageBudgetEdeDetail.project_dim_code.ilike(like),
            ChiffrageBudgetEdeDetail.project_dimension_name.ilike(like),
            ChiffrageBudgetEdeDetail.item_description.ilike(like),
        ))
    if project_no:
        filters.append(ChiffrageBudgetEdeDetail.project_no.ilike(f"%{project_no.strip()}%"))
    if project_name:
        filters.append(ChiffrageBudgetEdeDetail.project_name.ilike(f"%{project_name.strip()}%"))
    if project_dim_code:
        filters.append(ChiffrageBudgetEdeDetail.project_dim_code.ilike(f"%{project_dim_code.strip()}%"))
    base = select(
        ChiffrageBudgetEdeDetail.project_no.label("project_no"),
        func.max(ChiffrageBudgetEdeDetail.project_name).label("project_name"),
        func.count(ChiffrageBudgetEdeDetail.id).label("lines_count"),
        func.coalesce(func.sum(ChiffrageBudgetEdeDetail.material_total), 0).label("material_total"),
    ).group_by(ChiffrageBudgetEdeDetail.project_no)
    if filters:
        base = base.where(and_(*filters))
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    stmt = base.order_by(ChiffrageBudgetEdeDetail.project_no.asc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(stmt)).all()
    items = [{"project_no": r.project_no, "project_name": r.project_name, "lines_count": int(r.lines_count or 0), "material_total": float(r.material_total or 0)} for r in rows]
    return items, int(total)


async def import_budget_ede_details_from_excel(db: AsyncSession, *, file: UploadFile, project_id: int, user_id: int | None = None):
    return await apply_budget_ede_details_import(db, file=file, project_id=project_id, user_id=user_id)


async def get_budget_ede_vs_pmc_analysis(
    db: AsyncSession,
    *,
    q: str | None = None,
    project_no: str | None = None,
    location_country: str | None = None,
    status: str | None = None,
    typology: str | None = None,
    project_category: str | None = None,
    min_overrun_pct: float | None = None,
):
    """Compare Budget EDE (reference) vs Budget PMC vs Cout reel PMC by project + project_dim_code.
    Only projects present in all 3 sources are returned.
    """
    def _norm_key(v):
        return (str(v).strip() if v is not None and str(v).strip() else "")

    def _f(v):
        try:
            return float(v) if v is not None else 0.0
        except Exception:
            return 0.0

    # --- Budget EDE ---
    ede_stmt = select(
        ChiffrageBudgetEdeDetail.project_no,
        func.max(ChiffrageBudgetEdeDetail.project_name).label('project_name'),
        ChiffrageBudgetEdeDetail.project_dim_code,
        func.max(ChiffrageBudgetEdeDetail.project_dimension_name).label('project_dimension_name'),
        func.coalesce(func.sum(ChiffrageBudgetEdeDetail.material_total), 0).label('total'),
    ).group_by(ChiffrageBudgetEdeDetail.project_no, ChiffrageBudgetEdeDetail.project_dim_code)
    if q:
        like = f"%{q.strip()}%"
        ede_stmt = ede_stmt.where(or_(
            ChiffrageBudgetEdeDetail.project_no.ilike(like),
            ChiffrageBudgetEdeDetail.project_name.ilike(like),
            ChiffrageBudgetEdeDetail.project_dim_code.ilike(like),
            ChiffrageBudgetEdeDetail.project_dimension_name.ilike(like),
            ChiffrageBudgetEdeDetail.item_description.ilike(like),
        ))
    if project_no:
        ede_stmt = ede_stmt.where(ChiffrageBudgetEdeDetail.project_no.ilike(f"%{project_no.strip()}%"))
    ede_rows = (await db.execute(ede_stmt)).all()

    # --- Budget PMC ---
    pmc_stmt = select(
        ChiffrageBudgetDetail.project_no,
        func.max(ChiffrageBudgetDetail.project_name).label('project_name'),
        ChiffrageBudgetDetail.project_dim_code,
        func.max(ChiffrageBudgetDetail.project_dimension_name).label('project_dimension_name'),
        func.coalesce(func.sum(ChiffrageBudgetDetail.material_total), 0).label('total'),
    ).group_by(ChiffrageBudgetDetail.project_no, ChiffrageBudgetDetail.project_dim_code)
    if q:
        like = f"%{q.strip()}%"
        pmc_stmt = pmc_stmt.where(or_(
            ChiffrageBudgetDetail.project_no.ilike(like),
            ChiffrageBudgetDetail.project_name.ilike(like),
            ChiffrageBudgetDetail.project_dim_code.ilike(like),
            ChiffrageBudgetDetail.project_dimension_name.ilike(like),
            ChiffrageBudgetDetail.item_description.ilike(like),
        ))
    if project_no:
        pmc_stmt = pmc_stmt.where(ChiffrageBudgetDetail.project_no.ilike(f"%{project_no.strip()}%"))
    pmc_rows = (await db.execute(pmc_stmt)).all()

    # --- Cost real PMC ---
    cost_stmt = select(
        ChiffrageCostDetail.project_number.label('project_no'),
        ChiffrageCostDetail.proj_dim_code.label('project_dim_code'),
        func.coalesce(func.sum(ChiffrageCostDetail.extended_cost), 0).label('total'),
    ).group_by(ChiffrageCostDetail.project_number, ChiffrageCostDetail.proj_dim_code)
    if q:
        like = f"%{q.strip()}%"
        cost_stmt = cost_stmt.where(or_(
            ChiffrageCostDetail.project_number.ilike(like),
            ChiffrageCostDetail.proj_dim_code.ilike(like),
            ChiffrageCostDetail.transaction_description.ilike(like),
            ChiffrageCostDetail.cost_type.ilike(like),
        ))
    if project_no:
        cost_stmt = cost_stmt.where(ChiffrageCostDetail.project_number.ilike(f"%{project_no.strip()}%"))
    cost_rows = (await db.execute(cost_stmt)).all()

    # Build maps
    projects = {}
    def _ensure_project(pno, pname=None):
        key = _norm_key(pno)
        if not key:
            return None
        if key not in projects:
            projects[key] = {
                'project_no': _norm_key(pno),
                'project_name': _norm_key(pname) or None,
                'lines': {},  # dim_code -> line
                'has_ede': False,
                'has_pmc': False,
                'has_cost': False,
            }
        if pname and not projects[key]['project_name']:
            projects[key]['project_name'] = _norm_key(pname) or None
        return projects[key]

    def _ensure_line(proj, dim_code, dim_name=None):
        dkey = _norm_key(dim_code) or '(sans code)'
        if dkey not in proj['lines']:
            proj['lines'][dkey] = {
                'project_dim_code': _norm_key(dim_code) or None,
                'project_dimension_name': _norm_key(dim_name) or None,
                'ede': 0.0, 'pmc': 0.0, 'cost': 0.0,
            }
        line = proj['lines'][dkey]
        if dim_name and not line['project_dimension_name']:
            line['project_dimension_name'] = _norm_key(dim_name) or None
        return line

    for r in ede_rows:
        proj = _ensure_project(r.project_no, r.project_name)
        if not proj: continue
        proj['has_ede'] = True
        line = _ensure_line(proj, r.project_dim_code, r.project_dimension_name)
        line['ede'] += _f(r.total)

    for r in pmc_rows:
        proj = _ensure_project(r.project_no, r.project_name)
        if not proj: continue
        proj['has_pmc'] = True
        line = _ensure_line(proj, r.project_dim_code, r.project_dimension_name)
        line['pmc'] += _f(r.total)

    for r in cost_rows:
        proj = _ensure_project(r.project_no, None)
        if not proj: continue
        proj['has_cost'] = True
        line = _ensure_line(proj, r.project_dim_code, None)
        line['cost'] += _f(r.total)

    def _pct(delta, ref):
        if ref == 0:
            return None if delta == 0 else None
        return (delta / ref) * 100.0

    # Fetch project surfaces (for m2 pricing)
    project_refs = [k for k, v in projects.items() if (v['has_ede'] and v['has_pmc'] and v['has_cost'])]
    project_meta = {}
    if project_refs:
        # chunk to avoid large IN
        for i in range(0, len(project_refs), 1000):
            chunk = project_refs[i:i+1000]
            pres = await db.execute(
                select(
                    ChiffrageProject.reference,
                    ChiffrageProject.name,
                    ChiffrageProject.building_area_m2,
                    ChiffrageProject.land_area_m2,
                    ChiffrageProject.seats_count,
                    ChiffrageProject.location_country,
                    ChiffrageProject.status,
                    ChiffrageProject.typology,
                    ChiffrageProject.project_category,
                )
                .where(ChiffrageProject.reference.in_(chunk))
            )
            for pref, pname, building_area, land_area, seats_count, loc_country, pstatus, ptypology, pcategory in pres.all():
                k = _norm_key(pref)
                if k:
                    project_meta[k] = {
                        'name': _norm_key(pname) or None,
                        'building_area_m2': _f(building_area) if building_area is not None else None,
                        'land_area_m2': _f(land_area) if land_area is not None else None,
                        'seats_count': _f(seats_count) if seats_count is not None else None,
                        'location_country': _norm_key(loc_country) or None,
                        'status': _norm_key(pstatus) or None,
                        'typology': _norm_key(ptypology) or None,
                        'project_category': _norm_key(pcategory) or None,
                    }

    def _surface_for_dim(dim_code, meta):
        code = _norm_key(dim_code)
        if code.startswith('60'):
            return ('building_area_m2', (meta or {}).get('building_area_m2'))
        if code.startswith('20'):
            return ('land_area_m2', (meta or {}).get('land_area_m2'))
        return (None, None)

    def _per_m2(amount, surface):
        if surface is None or surface == 0:
            return None
        return round(_f(amount) / surface, 2)

    # Keep only projects present in all 3 sources
    result_items = []
    for key, proj in projects.items():
        if not (proj['has_ede'] and proj['has_pmc'] and proj['has_cost']):
            continue
        meta = project_meta.get(key, {})
        if not proj['project_name'] and meta.get('name'):
            proj['project_name'] = meta.get('name')

        lines = []
        totals = {'ede': 0.0, 'pmc': 0.0, 'cost': 0.0}
        for dkey in sorted(proj['lines'].keys(), key=lambda x: (x == '(sans code)', x)):
            l = proj['lines'][dkey]
            ede = l['ede']; pmc = l['pmc']; cost = l['cost']
            delta_pmc = pmc - ede
            delta_cost = cost - ede
            surface_type, surface_m2 = _surface_for_dim(l['project_dim_code'], meta)
            lines.append({
                'project_dim_code': l['project_dim_code'],
                'project_dimension_name': l['project_dimension_name'],
                'ede': round(ede, 2),
                'pmc': round(pmc, 2),
                'cost': round(cost, 2),
                'delta_pmc': round(delta_pmc, 2),
                'delta_pmc_pct': round(_pct(delta_pmc, ede), 2) if ede != 0 else None,
                'delta_cost': round(delta_cost, 2),
                'delta_cost_pct': round(_pct(delta_cost, ede), 2) if ede != 0 else None,
                'surface_type': surface_type,
                'surface_m2': round(surface_m2, 2) if surface_m2 is not None else None,
                'ede_m2': _per_m2(ede, surface_m2),
                'pmc_m2': _per_m2(pmc, surface_m2),
                'cost_m2': _per_m2(cost, surface_m2),
                'delta_pmc_m2': _per_m2(delta_pmc, surface_m2),
                'delta_cost_m2': _per_m2(delta_cost, surface_m2),
            })
            totals['ede'] += ede; totals['pmc'] += pmc; totals['cost'] += cost

        t_ede = totals['ede']; t_pmc = totals['pmc']; t_cost = totals['cost']
        t_delta_pmc = t_pmc - t_ede
        t_delta_cost = t_cost - t_ede
        item = {
            'project_no': proj['project_no'],
            'project_name': proj['project_name'],
            'building_area_m2': round(meta['building_area_m2'], 2) if meta.get('building_area_m2') is not None else None,
            'land_area_m2': round(meta['land_area_m2'], 2) if meta.get('land_area_m2') is not None else None,
            'seats_count': round(meta['seats_count'], 2) if meta.get('seats_count') is not None else None,
            'location_country': meta.get('location_country'),
            'status': meta.get('status'),
            'typology': meta.get('typology'),
            'project_category': meta.get('project_category'),
            'totals': {
                'ede': round(t_ede, 2),
                'pmc': round(t_pmc, 2),
                'cost': round(t_cost, 2),
                'delta_pmc': round(t_delta_pmc, 2),
                'delta_pmc_pct': round(_pct(t_delta_pmc, t_ede), 2) if t_ede != 0 else None,
                'delta_cost': round(t_delta_cost, 2),
                'delta_cost_pct': round(_pct(t_delta_cost, t_ede), 2) if t_ede != 0 else None,
            },
            'lines': lines,
        }
        # apply project meta filters
        if location_country and (item.get('location_country') or '').lower() != location_country.strip().lower():
            continue
        if status and (item.get('status') or '').lower() != status.strip().lower():
            continue
        if typology and (item.get('typology') or '').lower() != typology.strip().lower():
            continue
        if project_category and project_category.strip().lower() not in (item.get('project_category') or '').lower():
            continue
        if min_overrun_pct is not None:
            pct = item['totals'].get('delta_cost_pct')
            if pct is None or pct < float(min_overrun_pct):
                # also accept if pmc overrun passes
                pct2 = item['totals'].get('delta_pmc_pct')
                if pct2 is None or pct2 < float(min_overrun_pct):
                    continue
        result_items.append(item)

    # sort by project_no
    def _sort_key(x):
        v = x.get('project_no') or ''
        try:
            return (0, int(float(v)))
        except Exception:
            return (1, v.lower())
    result_items.sort(key=_sort_key)

    return {
        'items': result_items,
        'summary': {
            'projects': len(result_items),
            'lines': sum(len(x['lines']) for x in result_items),
        }
    }


# -------------------------
# Cost details (PT - Cost details.xlsx)
# -------------------------

def _cost_detail_row_hash(row: dict) -> str:
    parts = [
        _norm_str(row.get("project_number")) or "",
        _norm_str(row.get("proj_dim_code")) or "",
        _norm_str(row.get("source_corp_code")) or "",
        _norm_str(row.get("transaction_description")) or "",
        "" if row.get("extended_cost") is None else str(row.get("extended_cost")),
        row.get("document_date").isoformat() if row.get("document_date") else "",
        row.get("posting_date").isoformat() if row.get("posting_date") else "",
        _norm_str(row.get("cost_type")) or "",
        _norm_str(row.get("source_trans_no")) or "",
        _norm_str(row.get("transaction_type")) or "",
        _norm_str(row.get("trans_no")) or "",
        _norm_str(row.get("tag_sequence_number")) or "",
        _norm_str(row.get("project_code")) or "",
    ]
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _parse_cost_details_xlsx(file_path: Path):
    wb = load_workbook(file_path, read_only=False, data_only=True)
    ws = wb[wb.sheetnames[0]]
    headers = {}
    header_row_idx = None
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=10, values_only=True), start=1):
        values = [_norm_budget_detail_header(v) for v in row]
        if "project number" in values and "proj. dim. code" in values:
            for idx, v in enumerate(values):
                if v:
                    headers[v] = idx
            header_row_idx = i
            break
    if not headers:
        raise ValueError("En-têtes coût réel non trouvés (Project Number, Proj. Dim. Code...)")

    def _get(row, name):
        idx = headers.get(_norm_budget_detail_header(name))
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    rows = []
    errors = []
    seen_hashes = set()
    for i, row in enumerate(ws.iter_rows(min_row=(header_row_idx or 1) + 1, values_only=True), start=(header_row_idx or 1) + 1):
        if row is None or all(v is None or str(v).strip() == "" for v in row):
            continue
        try:
            data = {
                "project_number": _norm_str(_get(row, "Project Number")),
                "proj_dim_code": _norm_str(_get(row, "Proj. Dim. Code")),
                "source_corp_code": _norm_str(_get(row, "Source Corp. Code")),
                "item_code": _norm_str(_get(row, "Item Code")),
                "transaction_description": _norm_str(_get(row, "Transaction Description")),
                "quantity": _to_decimal(_get(row, "Quantity")),
                "unit_cost": _to_decimal(_get(row, "Unit Cost")),
                "extended_cost": _to_decimal(_get(row, "Extended Cost")),
                "base_uom": _norm_str(_get(row, "Base UOM")),
                "document_date": _to_datetime(_get(row, "Document Date")),
                "posting_date": _to_datetime(_get(row, "Posting Date")),
                "cost_type": _norm_str(_get(row, "Cost Type")),
                "source_trans_no": _norm_str(_get(row, "Source Trans. No.")),
                "transaction_type": _norm_str(_get(row, "Transaction Type")),
                "trans_no": _norm_str(_get(row, "Trans. No.")),
                "tag_sequence_number": _norm_str(_get(row, "Tag Sequence Number")),
                "project_code": _norm_str(_get(row, "Project Code")) or _norm_str(_get(row, "Project Name")),
                "item_description": _norm_str(_get(row, "Item Description")),
                "item_name": _norm_str(_get(row, "Item")),
            }
            if not data["project_number"] and not data["proj_dim_code"] and not data["transaction_description"]:
                continue
            rh = _cost_detail_row_hash(data)
            duplicate_in_file = rh in seen_hashes
            seen_hashes.add(rh)
            rows.append({"row_number": i, "row_hash": rh, "duplicate_in_file": duplicate_in_file, "data": data})
        except Exception as e:
            errors.append(f"Ligne {i}: {e}")
    return rows, errors


async def preview_cost_details_import_from_excel(db: AsyncSession, *, file: UploadFile):
    import tempfile, os
    suffix = Path(file.filename or "cost.xlsx").suffix or ".xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        rows, parse_errors = _parse_cost_details_xlsx(tmp_path)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass

    hashes = [r["row_hash"] for r in rows]
    existing_hashes = set()
    chunk_size = 5000
    for i in range(0, len(hashes), chunk_size):
        chunk = hashes[i:i+chunk_size]
        if not chunk:
            continue
        res = await db.execute(select(ChiffrageCostDetail.row_hash).where(ChiffrageCostDetail.row_hash.in_(chunk)))
        existing_hashes.update(res.scalars().all())

    to_create = 0
    duplicates_in_file = 0
    existing = 0
    to_update = 0
    sample_new = []
    for r in rows:
        if r["duplicate_in_file"]:
            duplicates_in_file += 1
            continue
        if r["row_hash"] in existing_hashes:
            existing += 1
            d = r["data"]
            if d.get("item_code") or d.get("item_description") or d.get("item_name"):
                to_update += 1
        else:
            to_create += 1
            if len(sample_new) < 20:
                d = dict(r["data"])
                # serialize datetimes for JSON preview
                for k in ("document_date", "posting_date"):
                    if d.get(k):
                        d[k] = d[k].isoformat()
                sample_new.append(d)

    return {
        "source_file": file.filename,
        "total_rows": len(rows),
        "summary": {
            "to_create": to_create,
            "existing": existing,
            "to_update": to_update,
            "duplicates_in_file": duplicates_in_file,
            "parse_errors": len(parse_errors),
        },
        "errors": parse_errors[:50],
        "sample_new": sample_new,
    }


async def apply_cost_details_import(db: AsyncSession, *, file: UploadFile, user_id: int | None = None):
    import tempfile, os
    suffix = Path(file.filename or "cost.xlsx").suffix or ".xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = Path(tmp.name)
    try:
        rows, parse_errors = _parse_cost_details_xlsx(tmp_path)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass

    source_file = file.filename
    unique_rows = []
    seen = set()
    duplicates_in_file = 0
    for r in rows:
        rh = r["row_hash"]
        if rh in seen:
            duplicates_in_file += 1
            continue
        seen.add(rh)
        unique_rows.append(r)

    hashes = [r["row_hash"] for r in unique_rows]
    existing_hashes = set()
    chunk_size = 5000
    for i in range(0, len(hashes), chunk_size):
        chunk = hashes[i:i+chunk_size]
        if not chunk:
            continue
        res = await db.execute(select(ChiffrageCostDetail.row_hash).where(ChiffrageCostDetail.row_hash.in_(chunk)))
        existing_hashes.update(res.scalars().all())

    created = 0
    skipped = 0
    updated_existing = 0
    errors = list(parse_errors[:50])
    batch = []
    batch_size = 1000
    # build lookup for existing rows that may need item fields filled
    existing_rows_to_update = []
    for r in unique_rows:
        rh = r["row_hash"]
        if rh in existing_hashes:
            data = r["data"]
            if data.get("item_code") or data.get("item_description") or data.get("item_name") or data.get("base_uom") or data.get("project_code") or data.get("quantity") is not None or data.get("unit_cost") is not None:
                existing_rows_to_update.append(r)
            else:
                skipped += 1
            continue
        data = r["data"]
        try:
            batch.append(ChiffrageCostDetail(
                project_number=_norm_str(data.get("project_number")),
                proj_dim_code=_norm_str(data.get("proj_dim_code")),
                source_corp_code=_norm_str(data.get("source_corp_code")),
                item_code=_norm_str(data.get("item_code")),
                transaction_description=_norm_str(data.get("transaction_description")),
                quantity=_to_decimal(data.get("quantity")),
                unit_cost=_to_decimal(data.get("unit_cost")),
                extended_cost=_to_decimal(data.get("extended_cost")),
                base_uom=_norm_str(data.get("base_uom")),
                document_date=data.get("document_date"),
                posting_date=data.get("posting_date"),
                cost_type=_norm_str(data.get("cost_type")),
                source_trans_no=_norm_str(data.get("source_trans_no")),
                transaction_type=_norm_str(data.get("transaction_type")),
                trans_no=_norm_str(data.get("trans_no")),
                tag_sequence_number=_norm_str(data.get("tag_sequence_number")),
                project_code=_norm_str(data.get("project_code")),
                item_description=_norm_str(data.get("item_description")),
                item_name=_norm_str(data.get("item_name")),
                row_hash=rh,
                source_file=source_file,
            ))
            created += 1
            if len(batch) >= batch_size:
                db.add_all(batch)
                await db.flush()
                batch = []
        except Exception as e:
            errors.append(str(e))
    if batch:
        db.add_all(batch)

    # update existing rows with new item fields when missing
    for r in existing_rows_to_update:
        rh = r["row_hash"]
        data = r["data"]
        res = await db.execute(select(ChiffrageCostDetail).where(ChiffrageCostDetail.row_hash == rh))
        obj = res.scalar_one_or_none()
        if not obj:
            skipped += 1
            continue
        changed = False
        for attr in ("item_code", "item_description", "item_name", "base_uom", "project_code"):
            val = _norm_str(data.get(attr))
            if val and not getattr(obj, attr):
                setattr(obj, attr, val)
                changed = True
        for attr in ("quantity", "unit_cost"):
            val = _to_decimal(data.get(attr))
            if val is not None and getattr(obj, attr) is None:
                setattr(obj, attr, val)
                changed = True
        if changed:
            updated_existing += 1
        else:
            skipped += 1

    await db.commit()
    return {"created": created, "skipped": skipped, "updated_existing": updated_existing, "duplicates_in_file": duplicates_in_file, "errors": errors[:50], "total_errors": len(errors), "source_file": source_file, "total_rows": len(rows)}


async def list_cost_details(
    db: AsyncSession,
    *,
    q: str | None = None,
    project_number: str | None = None,
    proj_dim_code: str | None = None,
    cost_type: str | None = None,
    page: int = 1,
    page_size: int = 100,
):
    stmt = select(ChiffrageCostDetail)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            ChiffrageCostDetail.project_number.ilike(like),
            ChiffrageCostDetail.proj_dim_code.ilike(like),
            ChiffrageCostDetail.transaction_description.ilike(like),
            ChiffrageCostDetail.cost_type.ilike(like),
            ChiffrageCostDetail.item_code.ilike(like),
            ChiffrageCostDetail.item_description.ilike(like),
            ChiffrageCostDetail.item_name.ilike(like),
            ChiffrageCostDetail.source_trans_no.ilike(like),
            ChiffrageCostDetail.trans_no.ilike(like),
        ))
    if project_number:
        stmt = stmt.where(ChiffrageCostDetail.project_number.ilike(f"%{project_number.strip()}%"))
    if proj_dim_code:
        stmt = stmt.where(ChiffrageCostDetail.proj_dim_code.ilike(f"%{proj_dim_code.strip()}%"))
    if cost_type:
        stmt = stmt.where(ChiffrageCostDetail.cost_type.ilike(f"%{cost_type.strip()}%"))

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    stmt = stmt.order_by(ChiffrageCostDetail.project_number.asc(), ChiffrageCostDetail.posting_date.desc(), ChiffrageCostDetail.id.asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().all()
    return items, int(total)



async def list_cost_detail_projects(
    db: AsyncSession,
    *,
    q: str | None = None,
    project_number: str | None = None,
    proj_dim_code: str | None = None,
    cost_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
):
    filters = []
    if q:
        like = f"%{q.strip()}%"
        filters.append(or_(
            ChiffrageCostDetail.project_number.ilike(like),
            ChiffrageCostDetail.project_code.ilike(like),
            ChiffrageCostDetail.proj_dim_code.ilike(like),
            ChiffrageCostDetail.item_description.ilike(like),
            ChiffrageCostDetail.transaction_description.ilike(like),
            ChiffrageCostDetail.source_trans_no.ilike(like),
        ))
    if project_number:
        filters.append(ChiffrageCostDetail.project_number.ilike(f"%{project_number.strip()}%"))
    if proj_dim_code:
        filters.append(ChiffrageCostDetail.proj_dim_code.ilike(f"%{proj_dim_code.strip()}%"))
    if cost_type:
        filters.append(ChiffrageCostDetail.cost_type.ilike(f"%{cost_type.strip()}%"))
    base = select(
        ChiffrageCostDetail.project_number.label("project_no"),
        func.max(ChiffrageCostDetail.project_code).label("project_name"),
        func.count(ChiffrageCostDetail.id).label("lines_count"),
        func.coalesce(func.sum(ChiffrageCostDetail.extended_cost), 0).label("material_total"),
    ).group_by(ChiffrageCostDetail.project_number)
    if filters:
        base = base.where(and_(*filters))
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar_one()
    stmt = base.order_by(ChiffrageCostDetail.project_number.asc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(stmt)).all()
    items = [{"project_no": r.project_no, "project_name": r.project_name, "lines_count": int(r.lines_count or 0), "material_total": float(r.material_total or 0)} for r in rows]
    return items, int(total)

async def import_cost_details_from_excel(db: AsyncSession, *, file: UploadFile, user_id: int | None = None):
    return await apply_cost_details_import(db, file=file, user_id=user_id)


# ----------------------------
# Standard article costs (Article Cost tab)
# ----------------------------

STD_ARTICLE_TERRITORIES = [
    ("FRA", "EUR"),
    ("GLP", "EUR"),
    ("GUF", "EUR"),
    ("IDF", "EUR"),
    ("MTQ", "EUR"),
    ("MYT", "EUR"),
    ("MUS", "MUR"),
    ("REU", "EUR"),
    ("SYC", "SCR"),
]


def _std_num(v, decimals: int | None = None):
    if v is None:
        return None
    if isinstance(v, (int, float, Decimal)):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return None
        n = float(v)
    else:
        txt = str(v).strip().replace("\xa0", "").replace(" ", "")
        if not txt:
            return None
        txt = txt.replace(",", ".")
        try:
            n = float(txt)
        except Exception:
            return None
    if decimals is not None:
        n = round(n, decimals)
    return n


def _std_date(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    txt = str(v).strip()
    if not txt:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(txt, fmt)
        except Exception:
            pass
    return None


def _std_text(v):
    if v is None:
        return None
    txt = str(v).strip()
    return txt or None


def _std_article_row_hash(data: dict) -> str:
    parts = []
    for k in [
        "code", "designation", "item_name_en", "category", "unit", "pu_fra",
        "pu_glp", "pu_glp_date", "pu_glp_var", "eff_glp",
        "pu_guf", "pu_guf_date", "pu_guf_var", "eff_guf",
        "pu_idf", "pu_idf_date", "pu_idf_var", "eff_idf",
        "pu_mtq", "pu_mtq_date", "pu_mtq_var", "eff_mtq",
        "pu_myt", "pu_myt_date", "pu_myt_var", "eff_myt",
        "pu_mus", "pu_mus_date", "pu_mus_var", "eff_mus",
        "pu_reu", "pu_reu_date", "pu_reu_var", "eff_reu",
        "pu_syc", "pu_syc_date", "pu_syc_var", "eff_syc",
        "eff_fra", "remark",
    ]:
        v = data.get(k)
        if isinstance(v, datetime):
            v = v.date().isoformat()
        elif isinstance(v, float):
            v = round(v, 6)
        parts.append("" if v is None else str(v))
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _parse_standard_article_costs_workbook(file_bytes: bytes, source_file: str) -> tuple[list[dict], dict]:
    from openpyxl import load_workbook
    from io import BytesIO

    wb = load_workbook(BytesIO(file_bytes), data_only=True)
    sheet_name = "Articles" if "Articles" in wb.sheetnames else wb.sheetnames[0]
    ws = wb[sheet_name]

    # find header row (row containing "Code" and "D?signation article")
    header_row_idx = None
    headers = {}
    for row in ws.iter_rows(min_row=1, max_row=10):
        values = {}
        for idx, cell in enumerate(row, start=1):
            val = _std_text(cell.value)
            if val:
                values[idx] = val
        normalized = {k: v.strip().lower() for k, v in values.items()}
        if any(v == "code" for v in normalized.values()) and any("d?signation" in v or "designation" in v for v in normalized.values()):
            header_row_idx = row[0].row
            headers = values
            break
    if not header_row_idx:
        # fallback: row 2
        header_row_idx = 2
        for idx, cell in enumerate(list(ws.iter_rows(min_row=2, max_row=2))[0], start=1):
            val = _std_text(cell.value)
            if val:
                headers[idx] = val

    # map columns
    col = {}
    for idx, name in headers.items():
        n = name.strip().lower()
        col[n] = idx
    import unicodedata
    def _norm_name(x):
        x = str(x).strip().lower()
        x = unicodedata.normalize('NFD', x)
        x = ''.join(ch for ch in x if unicodedata.category(ch) != 'Mn')
        return x
    col_norm = {_norm_name(k): v for k, v in col.items()}
    def c(*names):
        for name in names:
            key = name.lower()
            v = col.get(key)
            if v:
                return v
            v = col_norm.get(_norm_name(name))
            if v:
                return v
        return None

    col_code = c("code")
    col_des = c("d?signation article", "designation article", "designation")
    col_item = c("item")
    col_cat = c("cat?gorie", "categorie", "category")
    col_unit = c("unit?", "unite", "unit")
    col_pu_fra = c("pu-fra")
    col_eff_fra = c("fra")
    col_remark = c("remarque", "remark")

    terr_cols = {}
    for t, _cur in STD_ARTICLE_TERRITORIES:
        tl = t.lower()
        terr_cols[t] = {
            "pu": c(f"pu-{tl}"),
            "date": c(f"pu-{tl} date"),
            "var": c(f"pu-{tl} var"),
            "eff": c(tl),  # effective columns 32-40 are named FRA/GLP/...
        }

    rows = []
    skipped = 0
    categories = set()
    for row in ws.iter_rows(min_row=header_row_idx + 1):
        get = lambda idx: row[idx-1].value if idx and idx-1 < len(row) else None
        code = _std_text(get(col_code))
        designation = _std_text(get(col_des))
        item_name_en = _std_text(get(col_item))
        category = _std_text(get(col_cat))
        unit = _std_text(get(col_unit))
        pu_fra = _std_num(get(col_pu_fra), 4)
        eff_fra = _std_num(get(col_eff_fra), 4)
        remark = _std_text(get(col_remark))

        # skip empty rows
        if not any([code, designation, item_name_en, category, unit, pu_fra]):
            continue
        # skip rows that look like repeated header
        if (designation or '').strip().lower() in {'d?signation article', 'designation article'}:
            continue

        data = {
            "code": code,
            "designation": designation,
            "item_name_en": item_name_en,
            "category": category,
            "unit": unit,
            "pu_fra": pu_fra,
            "eff_fra": eff_fra if eff_fra is not None else pu_fra,
            "remark": remark,
        }
        for t, _cur in STD_ARTICLE_TERRITORIES:
            tc = terr_cols[t]
            pu = _std_num(get(tc["pu"]), 4)
            eff = _std_num(get(tc["eff"]), 4)
            if t == "FRA":
                # FRA is the reference: keep pu_fra/eff_fra only (no local date/var columns in model)
                if pu is not None:
                    data["pu_fra"] = pu
                data["eff_fra"] = eff if eff is not None else data.get("pu_fra")
            else:
                data[f"pu_{t.lower()}"] = pu
                data[f"pu_{t.lower()}_date"] = _std_date(get(tc["date"]))
                data[f"pu_{t.lower()}_var"] = _std_num(get(tc["var"]), 6)
                data[f"eff_{t.lower()}"] = eff

        # if effective missing but PU exists, fallback
        for t, _ in STD_ARTICLE_TERRITORIES:
            k = f"eff_{t.lower()}"
            if data.get(k) is None:
                pu = data.get("pu_fra") if t == "FRA" else data.get(f"pu_{t.lower()}")
                if pu is not None:
                    data[k] = pu

        data["row_hash"] = _std_article_row_hash(data)
        data["source_file"] = source_file
        rows.append(data)
        if category:
            categories.add(category)

    meta = {
        "source_file": source_file,
        "sheet_name": sheet_name,
        "total_rows": len(rows),
        "skipped_rows": skipped,
        "categories": sorted(categories),
        "territories": [t for t,_ in STD_ARTICLE_TERRITORIES],
    }
    return rows, meta


async def list_standard_article_costs(
    db: AsyncSession,
    *,
    q: str | None = None,
    category: str | None = None,
    page: int = 1,
    page_size: int = 100,
):
    stmt = select(ChiffrageStandardArticleCost)
    count_stmt = select(func.count()).select_from(ChiffrageStandardArticleCost)
    if q and q.strip():
        like = f"%{q.strip()}%"
        cond = or_(
            ChiffrageStandardArticleCost.code.ilike(like),
            ChiffrageStandardArticleCost.designation.ilike(like),
            ChiffrageStandardArticleCost.item_name_en.ilike(like),
            ChiffrageStandardArticleCost.category.ilike(like),
            ChiffrageStandardArticleCost.remark.ilike(like),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if category and category.strip():
        stmt = stmt.where(ChiffrageStandardArticleCost.category == category.strip())
        count_stmt = count_stmt.where(ChiffrageStandardArticleCost.category == category.strip())

    total = (await db.execute(count_stmt)).scalar_one() or 0
    stmt = stmt.order_by(ChiffrageStandardArticleCost.category.asc(), ChiffrageStandardArticleCost.designation.asc(), ChiffrageStandardArticleCost.id.asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().all()
    return items, total


async def preview_import_standard_article_costs(db: AsyncSession, *, file_bytes: bytes, source_file: str) -> dict:
    rows, meta = _parse_standard_article_costs_workbook(file_bytes, source_file)
    hashes = [r["row_hash"] for r in rows]
    existing = set()
    for i in range(0, len(hashes), 1000):
        chunk = hashes[i:i+1000]
        res = await db.execute(select(ChiffrageStandardArticleCost.row_hash).where(ChiffrageStandardArticleCost.row_hash.in_(chunk)))
        existing.update(res.scalars().all())
    new_rows = [r for r in rows if r["row_hash"] not in existing]
    sample_rows = []
    for r in new_rows[:20]:
        sample_rows.append({
            "code": r.get("code"),
            "designation": r.get("designation"),
            "category": r.get("category"),
            "unit": r.get("unit"),
            "pu_fra": r.get("pu_fra"),
        })
    return {
        **meta,
        "importable_rows": len(rows),
        "existing_rows": len(rows) - len(new_rows),
        "new_rows": len(new_rows),
        "sample_rows": sample_rows,
    }


async def apply_import_standard_article_costs(db: AsyncSession, *, file_bytes: bytes, source_file: str, actor_user_id: int | None) -> dict:
    rows, meta = _parse_standard_article_costs_workbook(file_bytes, source_file)
    hashes = [r["row_hash"] for r in rows]
    existing = set()
    for i in range(0, len(hashes), 1000):
        chunk = hashes[i:i+1000]
        res = await db.execute(select(ChiffrageStandardArticleCost.row_hash).where(ChiffrageStandardArticleCost.row_hash.in_(chunk)))
        existing.update(res.scalars().all())

    to_create = [r for r in rows if r["row_hash"] not in existing]
    for r in to_create:
        obj = ChiffrageStandardArticleCost(**r)
        db.add(obj)

    if to_create:
        await db.flush()

    await db.commit()
    return {
        "source_file": source_file,
        "sheet_name": meta.get("sheet_name"),
        "total_rows": len(rows),
        "imported_rows": len(to_create),
        "skipped_existing_rows": len(rows) - len(to_create),
        "categories": meta.get("categories", []),
    }


# ----------------------------
# Catalogue articles (base article)
# ----------------------------

def _cat_text(v):
    if v is None:
        return None
    txt = str(v).strip()
    return txt or None


def _cat_num(v, decimals: int | None = None):
    if v is None:
        return None
    if isinstance(v, (int, float, Decimal)):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return None
        n = float(v)
    else:
        txt = str(v).strip().replace('\xa0', '').replace(' ', '')
        if not txt:
            return None
        txt = txt.replace(',', '.')
        try:
            n = float(txt)
        except Exception:
            return None
    if decimals is not None:
        n = round(n, decimals)
    return n


def _cat_date(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    txt = str(v).strip()
    if not txt:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(txt[:19], fmt)
        except Exception:
            pass
    return None


def _cat_image_name(v):
    if v is None:
        return None
    txt = str(v).strip()
    if not txt:
        return None
    # value may be JSON like {"fileName":"...","...":...}
    if txt.startswith('{') and 'fileName' in txt:
        try:
            import json as _json
            obj = _json.loads(txt)
            fn = obj.get('fileName') or obj.get('filename')
            if fn:
                return str(fn).strip() or None
        except Exception:
            pass
    # fallback: return short text
    return txt[:500] if len(txt) <= 500 else None


def _catalogue_row_hash(data: dict) -> str:
    parts = []
    for k in [
        'category','code_std','code_hub','image_name','title','manufacturer','product_ref',
        'supplier','supplier_ref','supplier_description','base_unit','base_unit_price',
        'base_unit_conversion','purchase_unit','purchase_unit_price','last_invoice_date',
        'updated_date','remark','quoting_tool','territory','last_purchase_price','item_type','path',
    ]:
        v = data.get(k)
        if isinstance(v, datetime):
            v = v.date().isoformat()
        elif isinstance(v, float):
            v = round(v, 6)
        parts.append('' if v is None else str(v))
    return hashlib.sha256('|'.join(parts).encode('utf-8')).hexdigest()


def _parse_catalogue_articles_workbook(file_bytes: bytes, source_file: str) -> tuple[list[dict], dict]:
    from openpyxl import load_workbook
    from io import BytesIO
    import unicodedata

    wb = load_workbook(BytesIO(file_bytes), data_only=True)
    ws = wb[wb.sheetnames[0]]

    # find header row
    header_row_idx = None
    headers = {}
    for row in ws.iter_rows(min_row=1, max_row=10):
        values = {}
        for idx, cell in enumerate(row, start=1):
            val = _cat_text(cell.value)
            if val:
                values[idx] = val
        normalized = {k: v.strip().lower() for k, v in values.items()}
        if any('code std' in v or v == 'code_std' for v in normalized.values()) or any('categorie' in v or v == 'category' for v in normalized.values()):
            header_row_idx = row[0].row
            headers = values
            break
    if not header_row_idx:
        header_row_idx = 1
        for idx, cell in enumerate(list(ws.iter_rows(min_row=1, max_row=1))[0], start=1):
            val = _cat_text(cell.value)
            if val:
                headers[idx] = val

    def _norm_name(x):
        x = str(x).strip().lower()
        x = unicodedata.normalize('NFD', x)
        x = ''.join(ch for ch in x if unicodedata.category(ch) != 'Mn')
        x = ' '.join(x.split())
        return x

    col_norm = {_norm_name(v): k for k, v in headers.items()}

    def c(*names):
        for name in names:
            k = col_norm.get(_norm_name(name))
            if k:
                return k
        return None

    col_category = c('Categorie', 'Category')
    col_code_std = c('Code STD')
    col_code_hub = c('Code  article HuB', 'Code article HuB', 'Code article HUB')
    col_image = c('Image')
    col_title = c('Title', 'Titre')
    col_manufacturer = c('Fabricant')
    col_product_ref = c('Reference produit', 'Référence produit')
    col_supplier = c('Fournisseur')
    col_supplier_ref = c('Reference fournisseur', 'Référence fournisseur')
    col_supplier_desc = c('Description fournisseur')
    col_base_unit = c('Unite de base', 'Unité de base')
    col_base_unit_price = c('Prix par unite de base', 'Prix par unité de base')
    col_base_conv = c('Conversion en unite de base 1', 'Conversion en unité de base 1')
    col_purchase_unit = c("Unite d'achat", "Unité d'achat")
    col_purchase_price = c("Prix par unite d'achat", "Prix par unité d'achat")
    col_last_invoice = c('Date derniere facture', 'Date dernière facture')
    col_updated = c('Date de mise a jour', 'Date de mise à jour')
    col_remark = c('Remarque')
    col_quoting_tool = c('Outil de chiffrage')
    col_territory = c('Territoire')
    col_last_purchase = c("Dernier prix d'achat")
    col_item_type = c('Item Type')
    col_path = c('Path')

    rows = []
    categories = set()
    territories = set()
    suppliers = set()
    for row in ws.iter_rows(min_row=header_row_idx + 1):
        get = lambda idx: row[idx-1].value if idx and idx-1 < len(row) else None
        category = _cat_text(get(col_category))
        code_std = _cat_text(get(col_code_std))
        code_hub = _cat_text(get(col_code_hub))
        image_name = _cat_image_name(get(col_image))
        title = _cat_text(get(col_title))
        manufacturer = _cat_text(get(col_manufacturer))
        product_ref = _cat_text(get(col_product_ref))
        supplier = _cat_text(get(col_supplier))
        supplier_ref = _cat_text(get(col_supplier_ref))
        supplier_description = _cat_text(get(col_supplier_desc))
        base_unit = _cat_text(get(col_base_unit))
        base_unit_price = _cat_num(get(col_base_unit_price), 4)
        base_unit_conversion = _cat_num(get(col_base_conv), 6)
        purchase_unit = _cat_text(get(col_purchase_unit))
        purchase_unit_price = _cat_num(get(col_purchase_price), 4)
        last_invoice_date = _cat_date(get(col_last_invoice))
        updated_date = _cat_date(get(col_updated))
        remark = _cat_text(get(col_remark))
        quoting_tool = _cat_text(get(col_quoting_tool))
        territory = _cat_text(get(col_territory))
        last_purchase_price = _cat_num(get(col_last_purchase), 4)
        item_type = _cat_text(get(col_item_type))
        path = _cat_text(get(col_path))

        if not any([category, code_std, code_hub, title, supplier, product_ref]):
            continue

        data = {
            'category': category,
            'code_std': code_std,
            'code_hub': code_hub,
            'image_name': image_name,
            'title': title,
            'manufacturer': manufacturer,
            'product_ref': product_ref,
            'supplier': supplier,
            'supplier_ref': supplier_ref,
            'supplier_description': supplier_description,
            'base_unit': base_unit,
            'base_unit_price': base_unit_price,
            'base_unit_conversion': base_unit_conversion,
            'purchase_unit': purchase_unit,
            'purchase_unit_price': purchase_unit_price,
            'last_invoice_date': last_invoice_date,
            'updated_date': updated_date,
            'remark': remark,
            'quoting_tool': quoting_tool,
            'territory': territory,
            'last_purchase_price': last_purchase_price,
            'item_type': item_type,
            'path': path,
            'source_file': source_file,
        }
        data['row_hash'] = _catalogue_row_hash(data)
        rows.append(data)
        if category: categories.add(category)
        if territory: territories.add(territory)
        if supplier: suppliers.add(supplier)

    meta = {
        'source_file': source_file,
        'sheet_name': ws.title,
        'total_rows': len(rows),
        'skipped_rows': 0,
        'categories': sorted(categories),
        'territories': sorted(territories),
        'suppliers': sorted(suppliers),
    }
    return rows, meta


async def list_catalogue_articles(
    db: AsyncSession,
    *,
    q: str | None = None,
    category: str | None = None,
    territory: str | None = None,
    supplier: str | None = None,
    page: int = 1,
    page_size: int = 100,
):
    stmt = select(ChiffrageCatalogueArticle)
    count_stmt = select(func.count()).select_from(ChiffrageCatalogueArticle)
    if q and q.strip():
        like = f"%{q.strip()}%"
        cond = or_(
            ChiffrageCatalogueArticle.code_std.ilike(like),
            ChiffrageCatalogueArticle.code_hub.ilike(like),
            ChiffrageCatalogueArticle.title.ilike(like),
            ChiffrageCatalogueArticle.category.ilike(like),
            ChiffrageCatalogueArticle.manufacturer.ilike(like),
            ChiffrageCatalogueArticle.supplier.ilike(like),
            ChiffrageCatalogueArticle.product_ref.ilike(like),
            ChiffrageCatalogueArticle.supplier_ref.ilike(like),
            ChiffrageCatalogueArticle.remark.ilike(like),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)
    if category and category.strip():
        stmt = stmt.where(ChiffrageCatalogueArticle.category == category.strip())
        count_stmt = count_stmt.where(ChiffrageCatalogueArticle.category == category.strip())
    if territory and territory.strip():
        stmt = stmt.where(ChiffrageCatalogueArticle.territory == territory.strip())
        count_stmt = count_stmt.where(ChiffrageCatalogueArticle.territory == territory.strip())
    if supplier and supplier.strip():
        stmt = stmt.where(ChiffrageCatalogueArticle.supplier == supplier.strip())
        count_stmt = count_stmt.where(ChiffrageCatalogueArticle.supplier == supplier.strip())

    total = (await db.execute(count_stmt)).scalar_one() or 0
    stmt = stmt.order_by(ChiffrageCatalogueArticle.category.asc(), ChiffrageCatalogueArticle.title.asc(), ChiffrageCatalogueArticle.id.asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().all()
    return items, total


async def preview_import_catalogue_articles(db: AsyncSession, *, file_bytes: bytes, source_file: str) -> dict:
    rows, meta = _parse_catalogue_articles_workbook(file_bytes, source_file)
    hashes = [r['row_hash'] for r in rows]
    existing = set()
    for i in range(0, len(hashes), 1000):
        chunk = hashes[i:i+1000]
        res = await db.execute(select(ChiffrageCatalogueArticle.row_hash).where(ChiffrageCatalogueArticle.row_hash.in_(chunk)))
        existing.update(res.scalars().all())
    new_rows = [r for r in rows if r['row_hash'] not in existing]
    sample_rows = []
    for r in new_rows[:20]:
        sample_rows.append({
            'code_std': r.get('code_std'),
            'code_hub': r.get('code_hub'),
            'title': r.get('title'),
            'category': r.get('category'),
            'supplier': r.get('supplier'),
            'base_unit_price': r.get('base_unit_price'),
        })
    return {
        **meta,
        'importable_rows': len(rows),
        'existing_rows': len(rows) - len(new_rows),
        'new_rows': len(new_rows),
        'sample_rows': sample_rows,
    }


async def apply_import_catalogue_articles(db: AsyncSession, *, file_bytes: bytes, source_file: str, actor_user_id: int | None) -> dict:
    rows, meta = _parse_catalogue_articles_workbook(file_bytes, source_file)
    hashes = [r['row_hash'] for r in rows]
    existing = set()
    for i in range(0, len(hashes), 1000):
        chunk = hashes[i:i+1000]
        res = await db.execute(select(ChiffrageCatalogueArticle.row_hash).where(ChiffrageCatalogueArticle.row_hash.in_(chunk)))
        existing.update(res.scalars().all())

    to_create = [r for r in rows if r['row_hash'] not in existing]
    for r in to_create:
        db.add(ChiffrageCatalogueArticle(**r))
    if to_create:
        await db.flush()
    await db.commit()
    return {
        'source_file': source_file,
        'sheet_name': meta.get('sheet_name'),
        'total_rows': len(rows),
        'imported_rows': len(to_create),
        'skipped_existing_rows': len(rows) - len(to_create),
        'categories': meta.get('categories', []),
        'territories': meta.get('territories', []),
        'suppliers': meta.get('suppliers', []),
    }


# ----------------------------
# Article analysis (Article Cost vs Catalogue vs Cout reel)
# ----------------------------

import re
import unicodedata as _unicodedata


def _norm_match_text(v: str | None) -> str:
    if not v:
        return ''
    s = str(v).strip().lower()
    s = _unicodedata.normalize('NFD', s)
    s = ''.join(ch for ch in s if _unicodedata.category(ch) != 'Mn')
    s = re.sub(r"[^a-z0-9]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _tokens(v: str | None) -> set[str]:
    n = _norm_match_text(v)
    if not n:
        return set()
    stop = {'de','du','des','le','la','les','et','a','au','aux','en','pour','avec','sans','sur','sous','type','mm','cm','m','kg','u','un','une'}
    out = set()
    for t in n.split():
        if len(t) < 2:
            continue
        if t in stop:
            continue
        out.add(t)
    return out


def _token_score(a: str | None, b: str | None) -> float:
    ta = _tokens(a)
    tb = _tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    if inter == 0:
        return 0.0
    # containment / overlap score
    contain = inter / max(1, min(len(ta), len(tb)))
    jacc = inter / max(1, len(ta | tb))
    return max(contain * 0.85, jacc)


def _contains_code(haystack: str, code: str) -> bool:
    if not haystack or not code:
        return False
    # word-ish boundary match
    pattern = r'(?<![a-z0-9])' + re.escape(code) + r'(?![a-z0-9])'
    return re.search(pattern, haystack) is not None


def _norm_territory_label(v: str | None) -> str:
    t = (v or '').strip()
    if not t:
        return ''
    low = t.lower()
    low_norm = low
    for a, b in [('\u00e9','e'),('\u00e8','e'),('\u00ea','e'),('\u00e0','a'),('\u00ee','i'),('\u00f4','o'),('\u00fb','u'),('\u00e7','c')]:
        low_norm = low_norm.replace(a, b)
    if 'france' in low_norm and 'guadeloupe' in low_norm:
        return 'France/Guadeloupe'
    mapping = {
        'fra': 'France', 'fr': 'France', 'france': 'France', 'metropole': 'France',
        'glp': 'Guadeloupe', 'guadeloupe': 'Guadeloupe',
        'guf': 'Guyane', 'guyane': 'Guyane',
        'mtq': 'Martinique', 'martinique': 'Martinique',
        'reu': 'Reunion', 'reunion': 'Reunion', 'la reunion': 'Reunion',
        'mayotte': 'Mayotte', 'myt': 'Mayotte',
        'mu': 'Maurice', 'mus': 'Maurice', 'maurice': 'Maurice', 'mauritius': 'Maurice', 'ile maurice': 'Maurice',
        'sc': 'Seychelles', 'syc': 'Seychelles', 'seychelles': 'Seychelles', 'seychelle': 'Seychelles',
    }
    return mapping.get(low_norm, mapping.get(low, t))


# --- Currency conversion (annual rates, EUR base) ---
_DEFAULT_EUR_RATES = {
    'MUR': 50.406924,  # 1 EUR = x MUR (Mauritius rupee)
    'SCR': 15.521525,  # 1 EUR = x SCR (Seychelles rupee)
}
_TERRITORY_CURRENCY = {
    'maurice': 'MUR', 'mauritius': 'MUR', 'mur': 'MUR', 'ile maurice': 'MUR',
    'seychelles': 'SCR', 'seychelle': 'SCR', 'scr': 'SCR',
    'france': 'EUR', 'guadeloupe': 'EUR', 'martinique': 'EUR', 'guyane': 'EUR',
    'reunion': 'EUR', 'la reunion': 'EUR', 'mayotte': 'EUR', 'saint-martin': 'EUR', 'saint martin': 'EUR',
}
_FX_CACHE = {'rates': dict(_DEFAULT_EUR_RATES), 'fetched_at': None, 'year': None}


def _territory_currency(territory: str | None) -> str:
    t = (territory or '').strip().lower()
    for a, b in [('\u00e9','e'),('\u00e8','e'),('\u00ea','e'),('\u00e0','a'),('\u00ee','i'),('\u00f4','o'),('\u00fb','u'),('\u00e7','c')]:
        t = t.replace(a, b)
    return _TERRITORY_CURRENCY.get(t, 'EUR')


def _refresh_fx_rates_if_needed() -> dict:
    # Fetch EUR rates once per calendar year (MUR/SCR). Falls back to defaults.
    import json, urllib.request
    year = datetime.now(timezone.utc).year
    if _FX_CACHE.get('year') == year and _FX_CACHE.get('rates'):
        return _FX_CACHE['rates']
    cache_path = Path(__file__).resolve().parents[2] / 'data' / 'exchange_rates_eur.json'
    try:
        if cache_path.exists():
            payload = json.loads(cache_path.read_text(encoding='utf-8'))
            if int(payload.get('year') or 0) == year and isinstance(payload.get('rates'), dict):
                rates = dict(_DEFAULT_EUR_RATES)
                for k in ('MUR', 'SCR'):
                    if payload['rates'].get(k):
                        rates[k] = float(payload['rates'][k])
                _FX_CACHE.update({'rates': rates, 'fetched_at': payload.get('fetched_at'), 'year': year})
                return rates
    except Exception:
        pass
    rates = dict(_DEFAULT_EUR_RATES)
    fetched_at = None
    try:
        req = urllib.request.Request('https://open.er-api.com/v6/latest/EUR', headers={'User-Agent': 'ForgeAI/1.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
        src = payload.get('rates') or {}
        for code in ('MUR', 'SCR'):
            if src.get(code):
                rates[code] = float(src[code])
        fetched_at = datetime.now(timezone.utc).isoformat()
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps({'year': year, 'fetched_at': fetched_at, 'base': 'EUR', 'rates': rates}, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass
    except Exception:
        pass
    _FX_CACHE.update({'rates': rates, 'fetched_at': fetched_at, 'year': year})
    return rates


def _convert_to_eur(amount: float | None, territory: str | None) -> tuple[float | None, str, float | None]:
    # Return (amount_eur, currency_code, rate_per_eur_used).
    if amount is None:
        return None, _territory_currency(territory), None
    ccy = _territory_currency(territory)
    if ccy == 'EUR':
        return float(amount), 'EUR', None
    rates = _refresh_fx_rates_if_needed()
    rate = rates.get(ccy)
    if not rate or rate <= 0:
        return float(amount), ccy, None
    return float(amount) / float(rate), ccy, float(rate)


def _extract_qty_from_text(*values: str | None) -> float | None:
    # Extract quantity from descriptions like:
    # "VAR PRIX 3 PCE ..." / "1 mois ..." / "2 PCE ..." / "1 ea ..."
    txt = ' '.join([str(v) for v in values if v]).strip()
    if not txt:
        return None
    # Prefer explicit "VAR PRIX <qty> <unit>"
    m = re.search(r"\bVAR\s+PRIX\s+(\d+(?:[\.,]\d+)?)\s*([A-Za-zÀ-ÿ]{1,10})\b", txt, flags=re.IGNORECASE)
    if not m:
        # fallback: leading quantity + unit
        m = re.search(r"^\s*(\d+(?:[\.,]\d+)?)\s*([A-Za-zÀ-ÿ]{1,10})\b", txt, flags=re.IGNORECASE)
    if not m:
        return None
    try:
        qty = float(m.group(1).replace(',', '.'))
    except Exception:
        return None
    if qty <= 0:
        return None
    unit = (m.group(2) or '').strip().lower()
    allowed = {
        'pce', 'pc', 'pcs', 'piece', 'pieces', 'pièce', 'pièces',
        'u', 'un', 'unite', 'unités', 'unité', 'unit', 'units',
        'ea', 'each',
        'ml', 'm', 'm2', 'm3',
        'l', 'kg', 't',
        'h', 'hr', 'hrs', 'heure', 'heures',
        'jour', 'jours', 'day', 'days',
        'mois', 'month', 'months',
        'an', 'ans', 'year', 'years',
        'forfait', 'fft',
    }
    if unit not in allowed:
        return None
    return qty

def _territories_for_project_geo(geo: str | None) -> list[str]:
    n = _norm_match_text(geo)
    if not n:
        return []
    # common mappings from project geo/location_country
    if 'guadeloupe' in n or n == 'glp':
        return ['Guadeloupe']
    if 'martinique' in n or n == 'mtq':
        return ['Martinique']
    if 'guyane' in n or n == 'guf':
        return ['Guyane']
    if 'reunion' in n or n == 'reu':
        return ['Reunion']
    if 'mayotte' in n or n == 'myt':
        return ['Mayotte']
    if 'france' in n or 'metropole' in n or n == 'fra' or n == 'fr':
        return ['France']
    # fallback: return original cleaned
    return [_norm_territory_label(geo)]


def _best_cost_match(cost: dict, cat: dict) -> tuple[int, str]:
    # returns (score, reason)
    cost_item_code = _norm_match_text(cost.get('item_code'))
    cost_item_name = _norm_match_text(cost.get('item_name'))
    cost_item_desc = _norm_match_text(cost.get('item_description'))
    cost_tx = _norm_match_text(cost.get('transaction_description'))
    cost_hay = ' '.join(x for x in [cost_item_name, cost_item_desc, cost_tx] if x)

    cat_code_hub = _norm_match_text(cat.get('code_hub'))
    cat_code_std = _norm_match_text(cat.get('code_std'))
    cat_ref = _norm_match_text(cat.get('product_ref'))
    cat_sup_ref = _norm_match_text(cat.get('supplier_ref'))
    cat_title = cat.get('title') or ''
    cat_desc = cat.get('supplier_description') or ''

    # 100 exact code
    if cost_item_code and cat_code_hub and cost_item_code == cat_code_hub:
        return 100, 'Item Code = Code HuB'
    if cost_item_code and cat_code_std and cost_item_code == cat_code_std:
        return 100, 'Item Code = Code STD'

    # 95 code equals product ref
    if cost_item_code and cat_ref and cost_item_code == cat_ref:
        return 95, 'Item Code = Référence produit'
    if cost_item_code and cat_sup_ref and cost_item_code == cat_sup_ref:
        return 95, 'Item Code = Référence fournisseur'

    # 85 code found in text
    if cat_code_hub and cost_hay and _contains_code(cost_hay, cat_code_hub):
        return 85, 'Code HuB trouvé dans description/item'
    if cat_code_std and cost_hay and _contains_code(cost_hay, cat_code_std):
        return 85, 'Code STD trouvé dans description/item'

    # 80 product/supplier ref found in text
    if cat_ref and len(cat_ref) >= 4 and cost_hay and _contains_code(cost_hay, cat_ref):
        return 80, 'Référence produit trouvée dans description/item'
    if cat_sup_ref and len(cat_sup_ref) >= 4 and cost_hay and _contains_code(cost_hay, cat_sup_ref):
        return 80, 'Référence fournisseur trouvée dans description/item'

    # 60-78 designation similarity
    best_text_score = 0.0
    best_text_reason = ''
    for label, left in [('item', cost.get('item_name')), ('description item', cost.get('item_description')), ('description transaction', cost.get('transaction_description'))]:
        score = _token_score(left, cat_title)
        if score > best_text_score:
            best_text_score = score
            best_text_reason = f'Similarité désignation ({label})'
        # also compare with supplier description if title weak
        if best_text_score < 0.45 and cat_desc:
            score2 = _token_score(left, cat_desc) * 0.9
            if score2 > best_text_score:
                best_text_score = score2
                best_text_reason = f'Similarité description fournisseur ({label})'

    if best_text_score >= 0.75:
        return 78, best_text_reason
    if best_text_score >= 0.60:
        return 68, best_text_reason
    if best_text_score >= 0.45:
        return 58, best_text_reason
    if best_text_score >= 0.35:
        return 50, best_text_reason
    return 0, ''





def _norm_unit_token(unit: str | None) -> str:
    u = (unit or '').strip().lower()
    for a, b in [('é','e'),('è','e'),('ê','e'),('à','a'),('î','i'),('ô','o'),('û','u'),('²','2'),('³','3')]:
        u = u.replace(a, b)
    return u


def _unit_family(unit: str | None) -> str | None:
    u = _norm_unit_token(unit)
    if not u:
        return None
    piece = {'u','unite','unit','ea','pc','pcs','piece','pieces','pce','each','unites'}
    if u in piece:
        return 'piece'
    if u in {'centaine','cent.','cent','c100'}:
        return 'centaine'
    if u in {'dizaine','diz'}:
        return 'dizaine'
    if u in {'m','ml','metre','metres','lm'}:
        return 'm'
    if u in {'m2','m?'}:
        return 'm2'
    if u in {'m3','m?'}:
        return 'm3'
    if u in {'kg','kilogramme','kilogrammes'}:
        return 'kg'
    if u in {'l','litre','litres'}:
        return 'l'
    if u in {'bx','boite','box','carton','cart','cart.','crt'}:
        return 'box'
    if u in {'sac','sachet'}:
        return 'bag'
    if u in {'rl','rouleau','bobine','couronne'}:
        return 'roll'
    if u in {'paq','paq.','paquet','pack','pk'}:
        return 'pack'
    if u in {'pot'}:
        return 'pot'
    if u in {'bidon','can'}:
        return 'can'
    if u in {'seau','bkt'}:
        return 'bucket'
    if u in {'pann.','panneau','panneaux'}:
        return 'panel'
    if u in {'lot','set'}:
        return 'lot'
    if u in {'barre','tube','tuyau','profil','profile'}:
        return 'bar'
    if u in {'spl','spool'}:
        return 'spool'
    return u


def _unit_pack_factor(unit: str | None, text: str | None = None) -> float | None:
    """Return number of base pieces per unit when safely detectable."""
    u = _norm_unit_token(unit)
    piece = {'u', 'unite', 'unit', 'ea', 'pc', 'pcs', 'piece', 'pieces', 'pce', 'each', 'unites'}
    if u in piece:
        return 1.0
    if u in {'centaine', 'cent.', 'cent', 'c100'}:
        return 100.0
    if u in {'dizaine', 'diz'}:
        return 10.0
    if u in {'mille'}:
        return 1000.0
    # Do not treat measurement units (kg/l/m...) as piece-packaging units.
    if _unit_family(unit) in {'kg', 'l', 'm', 'm2', 'm3'}:
        return None
    txt = (text or '')
    txt_norm = txt.lower()
    for a, b in [('\u00e9','e'),('\u00e8','e'),('\u00ea','e'),('\u00e0','a'),('\u00ee','i'),('\u00f4','o'),('\u00fb','u')]:
        txt_norm = txt_norm.replace(a, b)

    fam = _unit_family(unit)
    fam_keywords = {
        'box': ['boite', 'box', 'bx', 'carton', 'crt'],
        'bag': ['sac', 'sachet'],
        'roll': ['rouleau', 'rl', 'bobine', 'couronne'],
        'pack': ['paquet', 'pack', 'pk', r'paq\.?'],
        'pot': ['pot'],
        'can': ['bidon', 'can'],
        'bucket': ['seau', 'bkt'],
        'panel': [r'pann\.?', 'panneau', 'panneaux'],
        'lot': ['lot', 'set'],
        'bar': ['barre', 'tube', 'tuyau', 'profil', 'profile'],
        'spool': ['spl', 'spool', 'couronne', 'bobine'],
    }
    keywords = fam_keywords.get(fam)
    if not keywords:
        if u and fam not in {'piece', 'kg', 'l', 'm', 'm2', 'm3'}:
            keywords = [re.escape(u)]
        else:
            return None

    kw = '|'.join(keywords)
    # "lot de 36 rouleaux" / "boite de 100" (number after the unit keyword)
    m = re.search(rf"(?:{kw})\s*(?:de\s+|of\s+)?(\d{{1,5}})\s*(?:pcs|pc|pieces|piece|u\b|unites|units|dalles|tiles|rouleaux|rolls|etiquettes|ml|m2|m3|kg|l)?\b", txt_norm, re.IGNORECASE)
    if m:
        n = int(m.group(1))
        if 1 < n <= 100000:
            return float(n)
    # "100 pcs/boite" (number before /unit keyword)
    m1b = re.search(rf"(\d{{1,5}})\s*(?:pcs|pc|pieces|piece|unites|units|dalles|tiles|rouleaux|rolls|etiquettes)\s*/\s*(?:{kw})", txt_norm, re.IGNORECASE)
    if m1b:
        n = int(m1b.group(1))
        if 1 < n <= 100000:
            return float(n)
    # "100 PCS" in text when the queried unit is a packaging unit (fallback)
    m2 = re.search(r"(\d{1,5})\s*(?:pcs|pc|pieces|piece|unites|units|dalles|tiles)\b", txt_norm, re.IGNORECASE)
    if m2:
        n = int(m2.group(1))
        if 1 < n <= 100000:
            return float(n)
    return None


def _units_equivalent(u1: str | None, u2: str | None) -> bool:
    f1, f2 = _unit_family(u1), _unit_family(u2)
    if not f1 or not f2:
        return False
    return f1 == f2


def _content_per_unit_factor(real_unit: str | None, ref_unit: str | None, text: str | None = None) -> float | None:
    """Detect mass/volume content per packaging unit (e.g. 'SEAU DE 25 KG' => 25 when ref is kg)."""
    ru = _unit_family(real_unit)
    fu = _unit_family(ref_unit)
    txt = (text or '')
    txt = txt.lower().replace('î','i').replace('é','e').replace('è','e').replace('ê','e').replace('ô','o').replace('û','u').replace('à','a').replace('²','2').replace('³','3')
    if not txt or not ru or not fu:
        return None
    measure_families = {'kg', 'l', 'm', 'm2', 'm3'}
    pack_families = {'piece', 'box', 'bag', 'roll', 'pack', 'pot', 'can', 'bucket', 'panel', 'lot', 'bar', 'spool'}

    def _find_measure(val_family: str, source: str) -> float | None:
        if val_family == 'm2':
            m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:m2|m\u00b2)\b", source, re.IGNORECASE)
            if m:
                v = float(m.group(1).replace(',', '.'))
                if 0 < v <= 100000:
                    return v
            m2l = re.search(r"(?:long|longueur|l)\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*m\b.*?(?:larg|largeur|la)\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*m\b", source, re.IGNORECASE)
            if m2l:
                a = float(m2l.group(1).replace(',', '.')) * float(m2l.group(2).replace(',', '.'))
                if 0 < a <= 100000:
                    return a
            return None
        if val_family == 'm':
            # prefer explicit length markers
            m = re.search(r"(?:longueur|long|couronne\s+de|rouleau\s+de|bobine\s+de|barre\s+de|tube\s+de)\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*(?:metres?|m(?![a-z0-9\u00b2\u00b3]))", source, re.IGNORECASE)
            if m:
                v = float(m.group(1).replace(',', '.'))
                if 0.5 <= v <= 100000:
                    return v
            # fallback: any "N m" but avoid mm/cm/ml by lookahead and avoid small diameters
            for m in re.finditer(r"(?<![a-z0-9])(\d+(?:[.,]\d+)?)\s*(?:metres?|m(?![a-z0-9\u00b2\u00b3]))", source, re.IGNORECASE):
                v = float(m.group(1).replace(',', '.'))
                if 1 <= v <= 100000:
                    return v
            return None
        patterns = {
            'kg': r"(\d+(?:[.,]\d+)?)\s*(?:kg|kilogrammes?|kilos?)\b",
            'l': r"(\d+(?:[.,]\d+)?)\s*(?<![a-zA-Z])(?:litres?|l)(?![a-zA-Z0-9])",
            'm3': r"(\d+(?:[.,]\d+)?)\s*(?:m3|m\u00b3)\b",
        }
        pat = patterns.get(val_family)
        if not pat:
            return None
        m = re.search(pat, source, re.IGNORECASE)
        if m:
            v = float(m.group(1).replace(',', '.'))
            if 0 < v <= 100000:
                return v
        return None

    if ru in pack_families and fu in measure_families:
        val = _find_measure(fu, txt)
        if val is not None:
            return val
    if fu in pack_families and ru in measure_families:
        val = _find_measure(ru, txt)
        if val is not None:
            return 1.0 / val
    return None


def _unit_display(unit: str | None) -> str | None:
    u = (unit or '').strip()
    return u or None



# -------------------- Ratios (import onglet Ratios - Outils chiffrage) --------------------

def _ratio_norm_header(v):
    return (str(v or "")).strip().lower().replace("?","e").replace("?","e").replace("?","e").replace("?","a").replace("?","i").replace("?","i").replace("?","o").replace("?","u").replace("'"," ")


def _parse_ratios_workbook(file_bytes: bytes, source_file: str) -> dict:
    from openpyxl import load_workbook
    from io import BytesIO
    wb = load_workbook(BytesIO(file_bytes), data_only=True)
    sheet_name = None
    for n in wb.sheetnames:
        if "ratio" in (n or "").lower():
            sheet_name = n
            break
    if not sheet_name:
        raise ValueError("Onglet 'Ratios' introuvable dans le fichier")

    ws = wb[sheet_name]
    # find header row (contains Code and Ratio)
    header_row_idx = None
    headers = []
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=10, values_only=True), start=1):
        vals = [_ratio_norm_header(v) for v in row[:15]]
        if "code" in vals and "ratio" in vals:
            header_row_idx = i
            headers = list(row[:20])
            break
    if header_row_idx is None:
        raise ValueError("En-t?tes Ratios introuvables (colonnes Code / Ratio)")

    def col(*names):
        for idx, h in enumerate(headers):
            hn = _ratio_norm_header(h)
            for name in names:
                if hn == _ratio_norm_header(name):
                    return idx
        return None

    c_code = col("Code")
    c_ratio = col("Ratio")
    c_rate = col("Rate")
    c_unit = col("unit?", "unite")
    c_hours = col("heures/unit?", "heures/unite")
    c_article = col("Article")
    c_qty = col("Quanti? unitaire", "Quantite unitaire", "Quantit? unitaire")
    c_unit_article = col("Unit? article", "Unite article")
    c_pu_article = col("PU article")
    c_pu_ratio = col("PU Ratio")
    c_remark = col("Remarque")

    ratios = {}
    groups = {}
    current_group_code = None
    current_group_label = None
    current_ratio_code = None
    warnings = []
    total_rows = 0

    for row in ws.iter_rows(min_row=header_row_idx + 1, values_only=True):
        vals = list(row[:20])
        if all(v is None or str(v).strip() == "" for v in vals[:12]):
            continue
        total_rows += 1
        code = str(vals[c_code]).strip() if c_code is not None and vals[c_code] is not None else ""
        ratio_title = str(vals[c_ratio]).strip() if c_ratio is not None and vals[c_ratio] is not None else ""
        rate = str(vals[c_rate]).strip() if c_rate is not None and vals[c_rate] is not None else ""
        unit = str(vals[c_unit]).strip() if c_unit is not None and vals[c_unit] is not None else ""
        hours = vals[c_hours] if c_hours is not None else None
        article = str(vals[c_article]).strip() if c_article is not None and vals[c_article] is not None else ""
        qty = vals[c_qty] if c_qty is not None else None
        unit_article = str(vals[c_unit_article]).strip() if c_unit_article is not None and vals[c_unit_article] is not None else ""
        pu_article = vals[c_pu_article] if c_pu_article is not None else None
        pu_ratio = vals[c_pu_ratio] if c_pu_ratio is not None else None
        remark = str(vals[c_remark]).strip() if c_remark is not None and vals[c_remark] is not None else ""

        # detect group row: code like A0000-000 / B0000-000 and no article and has title
        is_group = bool(code) and bool(ratio_title) and not article and re.match(r"^[A-Z]0+[- ]?0+$", code.replace(" ", "")) is not None
        # also treat as group if code ends with 000-000
        if not is_group and code and ratio_title and not article:
            if re.match(r"^[A-Z]\d{4}-000$", code.strip()):
                is_group = True
        if is_group:
            current_group_code = code
            current_group_label = ratio_title
            groups[current_group_code] = current_group_label
            continue

        if code:
            current_ratio_code = code
        ratio_code = current_ratio_code
        if not ratio_code:
            continue

        # create ratio header when we see a title/rate/unit/hours on a line
        if ratio_code not in ratios:
            ratios[ratio_code] = {
                "code": ratio_code,
                "title": ratio_title or None,
                "rate_label": rate or None,
                "group_code": current_group_code,
                "group_label": current_group_label,
                "unit_code": unit or None,
                "hours_per_unit": hours,
                "total_pu": pu_ratio if (ratio_title or rate or unit) else None,
                "remark": remark or None,
                "source_file": source_file,
                "lines": [],
            }
        else:
            r = ratios[ratio_code]
            if ratio_title and not r.get("title"):
                r["title"] = ratio_title
            if rate and not r.get("rate_label"):
                r["rate_label"] = rate
            if unit and not r.get("unit_code"):
                r["unit_code"] = unit
            if hours is not None and r.get("hours_per_unit") is None:
                r["hours_per_unit"] = hours
            if r.get("group_code") is None and current_group_code:
                r["group_code"] = current_group_code
                r["group_label"] = current_group_label
            # header remark/total on first line
            if ratio_title and remark and not r.get("remark"):
                r["remark"] = remark
            if ratio_title and pu_ratio is not None and r.get("total_pu") is None:
                r["total_pu"] = pu_ratio

        # article line
        has_article = bool(article) or qty is not None or pu_article is not None or unit_article
        if has_article and article:
            ratios[ratio_code]["lines"].append({
                "article_name": article,
                "quantity": qty,
                "unit_code": unit_article or None,
                "unit_price": pu_article,
                "line_total": pu_ratio,
                "remark": remark or None,
            })

    # clean
    ratio_list = []
    for r in ratios.values():
        # keep only ratios with a title or lines
        if not r.get("title") and not r.get("lines"):
            continue
        ratio_list.append(r)

    return {
        "sheet_name": sheet_name,
        "source_file": source_file,
        "total_rows_read": total_rows,
        "ratios_detected": len(ratio_list),
        "lines_detected": sum(len(r["lines"]) for r in ratio_list),
        "groups_detected": len(groups),
        "warnings": warnings[:20],
        "ratios": ratio_list,
    }


async def preview_import_ratios(db: AsyncSession, *, file_bytes: bytes, source_file: str) -> dict:
    parsed = _parse_ratios_workbook(file_bytes, source_file)
    sample = []
    for r in parsed["ratios"][:20]:
        sample.append({
            "code": r.get("code"),
            "title": r.get("title"),
            "unit_code": r.get("unit_code"),
            "lines_count": len(r.get("lines") or []),
            "total_pu": r.get("total_pu"),
        })
    return {
        "source_file": parsed["source_file"],
        "sheet_name": parsed["sheet_name"],
        "total_rows_read": parsed["total_rows_read"],
        "ratios_detected": parsed["ratios_detected"],
        "lines_detected": parsed["lines_detected"],
        "groups_detected": parsed["groups_detected"],
        "warnings": parsed["warnings"],
        "sample": sample,
    }


async def apply_import_ratios(db: AsyncSession, *, file_bytes: bytes, source_file: str, actor_user_id: int | None = None) -> dict:
    parsed = _parse_ratios_workbook(file_bytes, source_file)
    # replace strategy: delete existing ratios/lines then insert (simple and deterministic)
    existing = (await db.execute(select(ChiffrageRatio))).scalars().all()
    for r in existing:
        await db.delete(r)
    await db.flush()

    # preload catalogue for loose matching
    cat_rows = (await db.execute(select(ChiffrageCatalogueArticle.code_hub, ChiffrageCatalogueArticle.code_std, ChiffrageCatalogueArticle.title))).all()
    cat_index = []
    for code_hub, code_std, title in cat_rows:
        tnorm = _norm_match_text(title)
        if tnorm:
            cat_index.append((code_hub, code_std, title, tnorm))

    def _match_catalogue(name: str | None):
        n = _norm_match_text(name)
        if not n:
            return None, None, None, 0
        best = None
        # exact/contains quick pass
        for code_hub, code_std, title, tnorm in cat_index:
            if not tnorm:
                continue
            if n == tnorm:
                return code_std, code_hub, title, 100
            if n in tnorm or tnorm in n:
                score = 90
            else:
                # token overlap
                a = set(n.split())
                b = set(tnorm.split())
                if not a or not b:
                    continue
                inter = len(a & b)
                union = len(a | b)
                score = int((inter / union) * 100) if union else 0
            if score >= 60 and (best is None or score > best[3]):
                best = (code_std, code_hub, title, score)
        return best if best else (None, None, None, 0)

    created_ratios = 0
    created_lines = 0
    for r in parsed["ratios"]:
        ratio = ChiffrageRatio(
            code=str(r.get("code") or "").strip(),
            title=r.get("title"),
            rate_label=r.get("rate_label"),
            group_code=r.get("group_code"),
            group_label=r.get("group_label"),
            unit_code=r.get("unit_code"),
            hours_per_unit=r.get("hours_per_unit"),
            total_pu=r.get("total_pu"),
            remark=r.get("remark"),
            source_file=source_file,
        )
        db.add(ratio)
        await db.flush()
        created_ratios += 1
        for i, ln in enumerate(r.get("lines") or [], start=1):
            code_std, code_hub, label, score = _match_catalogue(ln.get("article_name"))
            db.add(ChiffrageRatioLine(
                ratio_id=ratio.id,
                line_order=i,
                article_name=ln.get("article_name"),
                quantity=ln.get("quantity"),
                unit_code=ln.get("unit_code"),
                unit_price=ln.get("unit_price"),
                line_total=ln.get("line_total"),
                remark=ln.get("remark"),
                matched_catalogue_code_std=code_std,
                matched_catalogue_code_hub=code_hub,
                matched_catalogue_label=label,
                match_score=score if score else None,
            ))
            created_lines += 1

    await db.commit()
    return {
        "source_file": source_file,
        "ratios_created": created_ratios,
        "lines_created": created_lines,
        "groups_detected": parsed["groups_detected"],
    }


async def list_ratios(db: AsyncSession, *, q: str | None = None, group_code: str | None = None, limit: int = 500, offset: int = 0) -> dict:
    stmt = select(ChiffrageRatio).options(selectinload(ChiffrageRatio.lines)).order_by(ChiffrageRatio.group_code.is_(None).asc(), ChiffrageRatio.group_code.asc(), ChiffrageRatio.code.asc())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(ChiffrageRatio.code.ilike(like), ChiffrageRatio.title.ilike(like), ChiffrageRatio.group_label.ilike(like)))
    if group_code:
        stmt = stmt.where(ChiffrageRatio.group_code == group_code.strip())
    rows = (await db.execute(stmt.limit(limit).offset(offset))).scalars().unique().all()

    # count total (simple)
    count_stmt = select(func.count(ChiffrageRatio.id))
    if q:
        like = f"%{q.strip()}%"
        count_stmt = count_stmt.where(or_(ChiffrageRatio.code.ilike(like), ChiffrageRatio.title.ilike(like), ChiffrageRatio.group_label.ilike(like)))
    if group_code:
        count_stmt = count_stmt.where(ChiffrageRatio.group_code == group_code.strip())
    total = (await db.execute(count_stmt)).scalar() or 0

    items = []
    for r in rows:
        lines = list(r.lines or [])
        linked = sum(1 for ln in lines if ln.matched_catalogue_code_std or ln.matched_catalogue_code_hub)
        items.append({
            "id": r.id,
            "code": r.code,
            "title": r.title,
            "rate_label": r.rate_label,
            "group_code": r.group_code,
            "group_label": r.group_label,
            "unit_code": r.unit_code,
            "hours_per_unit": float(r.hours_per_unit) if r.hours_per_unit is not None else None,
            "total_pu": float(r.total_pu) if r.total_pu is not None else None,
            "remark": r.remark,
            "source_file": r.source_file,
            "lines_count": len(lines),
            "linked_count": linked,
            "lines": [
                {
                    "id": ln.id,
                    "line_order": ln.line_order,
                    "article_name": ln.article_name,
                    "quantity": float(ln.quantity) if ln.quantity is not None else None,
                    "unit_code": ln.unit_code,
                    "unit_price": float(ln.unit_price) if ln.unit_price is not None else None,
                    "line_total": float(ln.line_total) if ln.line_total is not None else None,
                    "remark": ln.remark,
                    "matched_catalogue_code_std": ln.matched_catalogue_code_std,
                    "matched_catalogue_code_hub": ln.matched_catalogue_code_hub,
                    "matched_catalogue_label": ln.matched_catalogue_label,
                    "match_score": ln.match_score,
                }
                for ln in lines
            ],
        })
    return {"items": items, "total": total}
async def get_article_cost_analysis(
    db: AsyncSession,
    *,
    q: str | None = None,
    category: str | None = None,
    territory: str | None = None,
    supplier: str | None = None,
    min_score: int = 50,
    reference: str = 'article_cost',  # article_cost (priorit?) | catalogue (fallback)
    include_unmatched: bool = False,
    limit: int = 200,
    offset: int = 0,
) -> dict:
    # Load catalogue articles (base)
    cat_stmt = select(ChiffrageCatalogueArticle)
    if category and category.strip():
        cat_stmt = cat_stmt.where(ChiffrageCatalogueArticle.category == category.strip())
    if supplier and supplier.strip():
        cat_stmt = cat_stmt.where(ChiffrageCatalogueArticle.supplier == supplier.strip())
    if q and q.strip():
        like = f"%{q.strip()}%"
        cat_stmt = cat_stmt.where(or_(
            ChiffrageCatalogueArticle.code_std.ilike(like),
            ChiffrageCatalogueArticle.code_hub.ilike(like),
            ChiffrageCatalogueArticle.title.ilike(like),
            ChiffrageCatalogueArticle.category.ilike(like),
            ChiffrageCatalogueArticle.supplier.ilike(like),
            ChiffrageCatalogueArticle.product_ref.ilike(like),
        ))
    cat_rows = (await db.execute(cat_stmt.order_by(ChiffrageCatalogueArticle.category.asc(), ChiffrageCatalogueArticle.title.asc()))).scalars().all()

    # Load article cost refs (small table)
    ac_rows = (await db.execute(select(ChiffrageStandardArticleCost))).scalars().all()

    # Project territory map
    proj_rows = (await db.execute(select(ChiffrageProject.reference, ChiffrageProject.location_country, ChiffrageProject.name))).all()
    proj_territory = {}
    proj_name = {}
    for ref, geo, name in proj_rows:
        if ref:
            k = str(ref).strip()
            terrs = _territories_for_project_geo(geo)
            proj_territory[k] = terrs[0] if terrs else (_norm_territory_label(geo) or None)
            proj_name[k] = name

    # Load only cost rows that have an item_code (small subset, quantity-aware)
    cost_rows = (await db.execute(
        select(
            ChiffrageCostDetail.item_code,
            ChiffrageCostDetail.project_number,
            ChiffrageCostDetail.extended_cost,
            ChiffrageCostDetail.transaction_description,
            ChiffrageCostDetail.item_description,
            ChiffrageCostDetail.item_name,
            ChiffrageCostDetail.quantity,
            ChiffrageCostDetail.unit_cost,
            ChiffrageCostDetail.base_uom,
            ChiffrageCostDetail.document_date,
        ).where(ChiffrageCostDetail.item_code.is_not(None)).where(ChiffrageCostDetail.item_code != '')
    )).all()

    # index by normalized item_code -> aggregated values
    code_aggs = {}
    for item_code, project_number, extended_cost, tx_desc, item_desc, item_name, qty_col, unit_cost_col, base_uom, document_date in cost_rows:
        norm = _norm_match_text(item_code)
        if not norm:
            continue
        # Exclure les lignes de variation de prix (non repr?sentatives du co?t r?el)
        desc_blob = f"{tx_desc or ''} {item_desc or ''} {item_name or ''}".upper()
        if "VAR PRIX" in desc_blob:
            continue
        pnum = str(project_number).strip() if project_number else None
        terr = proj_territory.get(pnum) if pnum else None
        raw = float(extended_cost) if extended_cost is not None else None
        qty = float(qty_col) if qty_col is not None else _extract_qty_from_text(tx_desc, item_desc)
        stored_unit = float(unit_cost_col) if unit_cost_col is not None else None
        if stored_unit is not None:
            unit_cost = stored_unit
        elif raw is not None and qty and qty > 0:
            unit_cost = raw / qty
        else:
            unit_cost = raw
        # Analyse article: exclure les lignes avec montant n?gatif (avoirs/retours)
        if unit_cost is not None and unit_cost < 0:
            continue
        if raw is not None and raw < 0:
            continue
        entry = {
            'item_code': item_code,
            'project_number': project_number,
            'project_name': proj_name.get(pnum) if pnum else None,
            'project_territory': terr,
            'count': 1,
            'avg': unit_cost,
            'min': unit_cost,
            'max': unit_cost,
            'sum': unit_cost,
            'qty': qty,
            'base_uom': _norm_str(base_uom),
            'raw_cost': raw,
            'document_date': document_date,
        }
        code_aggs.setdefault(norm, []).append(entry)

    # Build catalogue groups (pivot territories)
    cat_groups = {}
    territories_set = set()
    for r in cat_rows:
        key = (r.code_std or '').strip() or ((r.code_hub or '').strip() and f"HUB:{(r.code_hub or '').strip()}") or f"{(r.title or '').strip()}__{(r.manufacturer or '').strip()}"
        g = cat_groups.get(key)
        if not g:
            g = {
                'key': key,
                'code_std': r.code_std,
                'code_hub': r.code_hub,
                'title': r.title,
                'category': r.category,
                'manufacturer': r.manufacturer,
                'supplier': r.supplier,
                'base_unit': r.base_unit,
                'product_ref': r.product_ref,
                'supplier_ref': r.supplier_ref,
                'supplier_description': r.supplier_description,
                'by_territory': {},
                'territories': [],
            }
            cat_groups[key] = g
        terr_raw = (r.territory or '').strip()
        low = terr_raw.lower()
        if 'france' in low and 'guadeloupe' in low:
            terrs = ['France', 'Guadeloupe']
        elif terr_raw:
            terrs = [_norm_territory_label(terr_raw)]
        else:
            terrs = ['Sans territoire']
        for terr in terrs:
            if terr not in g['by_territory']:
                g['territories'].append(terr)
            g['by_territory'][terr] = {
                'base_unit_price': float(r.base_unit_price) if r.base_unit_price is not None else None,
                'last_purchase_price': float(r.last_purchase_price) if r.last_purchase_price is not None else None,
                'purchase_unit_price': float(r.purchase_unit_price) if r.purchase_unit_price is not None else None,
            }
            territories_set.add(terr)

    # Index article cost by normalized code/designation
    ac_by_code = {}
    ac_list = []
    for a in ac_rows:
        d = {
            'code': a.code,
            'designation': a.designation,
            'category': a.category,
            'unit': a.unit,
            'pu_fra': float(a.pu_fra) if a.pu_fra is not None else None,
            'prices': {
                'France': float(a.eff_fra) if a.eff_fra is not None else (float(a.pu_fra) if a.pu_fra is not None else None),
                'Guadeloupe': float(a.eff_glp) if a.eff_glp is not None else None,
                'Martinique': float(a.eff_mtq) if a.eff_mtq is not None else None,
                'Guyane': float(a.eff_guf) if a.eff_guf is not None else None,
                'Reunion': float(a.eff_reu) if a.eff_reu is not None else None,
                'Mayotte': float(a.eff_myt) if a.eff_myt is not None else None,
            }
        }
        ac_list.append(d)
        if a.code:
            ac_by_code[_norm_match_text(a.code)] = d

    # Unit conversion mappings (C): manual/auto overrides
    conv_rows = (await db.execute(select(ChiffrageArticleUnitConversion).where(ChiffrageArticleUnitConversion.is_active == True))).scalars().all()  # noqa: E712
    conv_by_hub = {}
    conv_by_std = {}
    for cr in conv_rows:
        if cr.code_hub:
            conv_by_hub.setdefault(_norm_match_text(cr.code_hub), []).append(cr)
        if cr.code_std:
            conv_by_std.setdefault(_norm_match_text(cr.code_std), []).append(cr)

    def _find_unit_conversion(code_hub: str | None, code_std: str | None, real_unit: str | None, ref_unit: str | None):
        candidates = []
        if code_hub:
            candidates.extend(conv_by_hub.get(_norm_match_text(code_hub), []))
        if code_std:
            candidates.extend(conv_by_std.get(_norm_match_text(code_std), []))
        if not candidates:
            return None
        ru = _norm_unit_token(real_unit)
        fu = _norm_unit_token(ref_unit)
        # prefer exact unit match
        for c in candidates:
            if _norm_unit_token(c.real_unit) == ru and _norm_unit_token(c.ref_unit) == fu:
                return c
        # fallback: code match only (single mapping)
        if len(candidates) == 1:
            return candidates[0]
        for c in candidates:
            if not c.real_unit and not c.ref_unit:
                return c
        return None

    result_items = []
    territory_filter = _norm_territory_label(territory) if territory else None

    for g in cat_groups.values():
        if territory_filter and territory_filter not in g['by_territory']:
            continue

        # match article cost (exact code only - fast)
        ac_match = None
        ac_score = 0
        ac_reason = ''
        cat_code_hub = _norm_match_text(g.get('code_hub'))
        cat_code_std = _norm_match_text(g.get('code_std'))
        cat_ref = _norm_match_text(g.get('product_ref'))
        cat_sup_ref = _norm_match_text(g.get('supplier_ref'))
        if cat_code_hub and cat_code_hub in ac_by_code:
            ac_match = ac_by_code[cat_code_hub]; ac_score = 100; ac_reason = 'Code HuB = Code Article Cost'
        elif cat_code_std and cat_code_std in ac_by_code:
            ac_match = ac_by_code[cat_code_std]; ac_score = 100; ac_reason = 'Code STD = Code Article Cost'

        # match real costs by exact code/ref only (fast)
        matched_rows = []
        seen_keys = set()
        def _add_code(code, reason, score):
            if not code or code not in code_aggs:
                return
            for e in code_aggs[code]:
                k = (code, e.get('project_number'), e.get('raw_cost'), e.get('qty'))
                if k in seen_keys:
                    continue
                seen_keys.add(k)
                matched_rows.append({**e, 'match_score': score, 'match_reason': reason})

        _add_code(cat_code_hub, 'Item Code = Code HuB', 100)
        _add_code(cat_code_std, 'Item Code = Code STD', 100)
        _add_code(cat_ref, 'Item Code = Référence produit', 95)
        _add_code(cat_sup_ref, 'Item Code = Référence fournisseur', 95)

        # territory filter on costs
        if territory_filter:
            matched_rows = [c for c in matched_rows if (c.get('project_territory') == territory_filter) or (c.get('project_territory') is None)]

        # Co?t r?el moyen: ne prendre que les 2 derni?res ann?es (pas au-del?)
        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=730)
        def _is_recent_cost(row):
            dt = row.get('document_date')
            if dt is None:
                return False
            if isinstance(dt, datetime):
                d = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            elif isinstance(dt, date):
                d = datetime(dt.year, dt.month, dt.day, tzinfo=timezone.utc)
            else:
                return False
            return d >= cutoff_dt
        matched_rows = [c for c in matched_rows if _is_recent_cost(c)]

        # compute per-territory averages (unit cost based on quantity + unit/base_uom)
        def _real_stats(rows):
            rows_qty = [c for c in rows if c.get('avg') is not None and c.get('qty') is not None and float(c.get('qty') or 0) > 0]
            use = rows_qty if rows_qty else [c for c in rows if c.get('avg') is not None]
            vals = [c['avg'] for c in use]
            if not vals:
                return None
            units = [str(c.get('base_uom') or '').strip() for c in use if str(c.get('base_uom') or '').strip()]
            base_uom = max(set(units), key=units.count) if units else None
            qty_sum = sum(float(c.get('qty') or 0) for c in use if c.get('qty') is not None)
            return {
                'avg': sum(vals) / len(vals),
                'min': min(vals),
                'max': max(vals),
                'count': len(vals),
                'sum': sum(vals),
                'qty_sum': qty_sum,
                'base_uom': base_uom,
            }

        real_by_territory = {}
        for terr in territories_set:
            terr_rows = [c for c in matched_rows if (c.get('project_territory') == terr or (not c.get('project_territory') and terr in g['by_territory']))]
            st = _real_stats(terr_rows)
            if st:
                real_by_territory[terr] = st
        real_global = _real_stats(matched_rows)

        best_match_score = max([c['match_score'] for c in matched_rows], default=0)
        match_status = 'matched' if matched_rows else 'unmatched'
        if matched_rows and best_match_score < min_score:
            match_status = 'low_confidence'

        if not include_unmatched and not matched_rows:
            continue
        if matched_rows and best_match_score < min_score:
            continue

        comparison = {}
        terrs_to_show = [territory_filter] if territory_filter else sorted(g['by_territory'].keys())
        ref_unit = _unit_display(ac_match.get('unit')) if ac_match and ac_match.get('unit') else _unit_display(g.get('base_unit'))
        ref_text = ' '.join([str(g.get('title') or ''), str(g.get('supplier_description') or '')])
        ref_factor = _unit_pack_factor(ref_unit, ref_text)
        for terr in terrs_to_show:
            cat_price = None
            if terr in g['by_territory']:
                cat_price = g['by_territory'][terr].get('base_unit_price')
            ac_price = ac_match['prices'].get(terr) if ac_match else None
            # determine which reference is actually used for this territory
            ref_price = ac_price if reference == 'article_cost' else cat_price
            ref_unit_used = _unit_display(ac_match.get('unit')) if (reference == 'article_cost' and ac_match and ac_match.get('unit')) else _unit_display(g.get('base_unit'))
            if ref_price is None:
                ref_price = cat_price if reference == 'article_cost' else ac_price
                ref_unit_used = _unit_display(g.get('base_unit')) if reference == 'article_cost' else (_unit_display(ac_match.get('unit')) if ac_match and ac_match.get('unit') else _unit_display(g.get('base_unit')))
            real = real_by_territory.get(terr)
            avg = real['avg'] if real else None
            real_uom = real.get('base_uom') if real else None
            # Currency conversion (Mauritius MUR / Seychelles SCR -> EUR), annual rates
            terr_currency = _territory_currency(terr)
            fx_rate = None
            avg_original = avg
            ref_price_original = ref_price
            if terr_currency != 'EUR':
                avg, _ccy_real, fx_rate = _convert_to_eur(avg, terr)
                ref_price, _ccy_ref, fx_rate_ref = _convert_to_eur(ref_price, terr)
                if fx_rate_ref:
                    fx_rate = fx_rate_ref
            # conversion: align real unit to reference unit when both factors are known
            real_factor = _unit_pack_factor(real_uom, ref_text)
            # try to detect from matched row descriptions when real is packaging unit without factor
            if real_factor is None and real_uom:
                for mr in matched_rows:
                    if mr.get('project_territory') == terr or (not mr.get('project_territory') and terr in g['by_territory']):
                        real_factor = _unit_pack_factor(real_uom, str(mr.get('transaction_description') or ''))
                        if real_factor is not None:
                            break
            ref_factor_used = _unit_pack_factor(ref_unit_used, ref_text)
            avg_cmp = avg
            ref_cmp = ref_price
            conversion_applied = False
            conversion_note = None
            unit_status = 'ok'
            if ref_price is not None and ref_factor_used is not None and real_factor is not None and ref_factor_used != 0:
                # Convert reference to the real's unit so the real cost stays in its native purchase unit.
                # real_factor/ref_factor_used = number of reference units per 1 real unit (e.g. 1 seau = 25 kg => 25)
                ratio = real_factor / ref_factor_used
                ref_cmp = ref_price * ratio
                if abs(ratio - 1.0) > 0.0001:
                    conversion_applied = True
                    conversion_note = f"Conversion unite: ref {ref_price:g} EUR/{ref_unit_used or '?'} x {ratio:g} = {ref_cmp:g} EUR/{real_uom or '?'} (1 {real_uom or 'unite reelle'} = {ratio:g} {ref_unit_used or 'unite ref'})" 
                    unit_status = 'converted'
                else:
                    unit_status = 'equivalent'
                    ref_cmp = ref_price
            else:
                if real_uom and ref_unit_used and _units_equivalent(real_uom, ref_unit_used):
                    unit_status = 'equivalent'
                elif real_uom and ref_unit_used and not _units_equivalent(real_uom, ref_unit_used):
                    unit_status = 'mismatch_unknown_factor'
                elif not real_uom or not ref_unit_used:
                    unit_status = 'unknown'

            # B2: auto-detect mass/volume content per packaging unit (e.g. "SEAU DE 25 KG")
            if ref_price is not None and unit_status in ('mismatch_unknown_factor', 'unknown'):
                content_factor = _content_per_unit_factor(real_uom, ref_unit_used, ref_text)
                if content_factor is None and real_uom:
                    for mr in matched_rows:
                        if mr.get('project_territory') == terr or (not mr.get('project_territory') and terr in g['by_territory']):
                            content_factor = _content_per_unit_factor(real_uom, ref_unit_used, str(mr.get('transaction_description') or ''))
                            if content_factor is not None:
                                break
                if content_factor is not None and content_factor > 0:
                    ref_cmp = ref_price * content_factor
                    conversion_applied = True
                    conversion_note = f"Conversion auto (contenu): ref {ref_price:g} EUR/{ref_unit_used or '?'} x {content_factor:g} = {ref_cmp:g} EUR/{real_uom or '?'} (1 {real_uom or 'unite reelle'} = {content_factor:g} {ref_unit_used or 'unite ref'})"
                    unit_status = 'converted'

            # C: manual/auto mapping override when auto factor not safely detected
            # factor_real_to_ref = number of ref units per 1 real unit (ex: 1 seau = 25 kg => 25)
            if ref_price is not None and unit_status in ('mismatch_unknown_factor', 'unknown'):
                conv = _find_unit_conversion(g.get('code_hub'), g.get('code_std'), real_uom, ref_unit_used)
                if conv and conv.factor_real_to_ref is not None:
                    factor = float(conv.factor_real_to_ref)
                    if factor > 0:
                        ref_cmp = ref_price * factor
                        conversion_applied = True
                        conversion_note = f"Conversion mapping ({conv.source}): ref {ref_price:g} EUR/{ref_unit_used or '?'} x {factor:g} = {ref_cmp:g} EUR/{real_uom or '?'} (1 {real_uom or 'unite reelle'} = {factor:g} {ref_unit_used or 'unite ref'})" 
                        unit_status = 'converted_mapping'

            delta = (avg_cmp - ref_cmp) if (avg_cmp is not None and ref_cmp is not None) else None
            pct = ((delta / ref_cmp) * 100) if (delta is not None and ref_cmp) else None
            fx_note = None
            if terr_currency != 'EUR':
                fx_note = f"Conversion devise {terr_currency}->EUR (1 EUR = {fx_rate:g} {terr_currency})" if fx_rate else f"Devise {terr_currency} (taux EUR indisponible)"
                if conversion_note:
                    conversion_note = fx_note + ' | ' + conversion_note
                else:
                    conversion_note = fx_note
            comparison[terr] = {
                'article_cost_price': ac_price,
                'catalogue_price': cat_price,
                'real_avg': avg_cmp,
                'real_avg_raw': avg,
                'real_count': real['count'] if real else 0,
                'delta': delta,
                'delta_pct': pct,
                'reference_price': ref_cmp,
                'reference_price_raw': ref_price,
                'reference_unit': (real_uom or ref_unit_used) if conversion_applied else ref_unit_used,
                'reference_unit_raw': ref_unit_used,
                'real_unit': real_uom,
                'conversion_applied': conversion_applied or (terr_currency != 'EUR'),
                'conversion_note': conversion_note,
                'unit_status': unit_status,
                'currency_code': 'EUR' if terr_currency != 'EUR' else 'EUR',
                'source_currency_code': terr_currency,
                'fx_rate_to_eur': fx_rate,
                'real_avg_original_currency': avg_original,
                'reference_price_original_currency': ref_price_original,
            }

        def _sort_dt(row):
            dt = row.get('document_date')
            if isinstance(dt, datetime):
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            if isinstance(dt, date):
                return datetime(dt.year, dt.month, dt.day, tzinfo=timezone.utc)
            return datetime.min.replace(tzinfo=timezone.utc)
        top_matches = []
        for c in sorted(matched_rows, key=lambda x: (_sort_dt(x), x.get('match_score', 0), abs(x.get('avg') or 0)), reverse=True)[:10]:
            qty = c.get('qty')
            raw = c.get('raw_cost')
            desc = f"Co?t unitaire" + (f" (={raw:g} / {qty:g})" if qty and raw is not None else " (quantit? non d?tect?e)")
            dt = c.get('document_date')
            if isinstance(dt, datetime):
                dt_str = dt.date().isoformat()
            elif isinstance(dt, date):
                dt_str = dt.isoformat()
            else:
                dt_str = None
            top_matches.append({
                'match_score': c.get('match_score'),
                'match_reason': c.get('match_reason'),
                'project_number': c.get('project_number'),
                'project_name': c.get('project_name'),
                'project_territory': c.get('project_territory'),
                'item_code': c.get('item_code'),
                'item_name': c.get('item_name'),
                'transaction_description': desc,
                'quantity': c.get('qty'),
                'base_uom': c.get('base_uom'),
                'extended_cost': c.get('avg'),
                'document_date': dt_str,
            })

        result_items.append({
            'key': g['key'],
            'code_std': g.get('code_std'),
            'code_hub': g.get('code_hub'),
            'title': g.get('title'),
            'category': g.get('category'),
            'supplier': g.get('supplier'),
            'base_unit': g.get('base_unit'),
            'match_status': match_status,
            'best_match_score': best_match_score,
            'article_cost_match': {
                'code': ac_match.get('code'),
                'designation': ac_match.get('designation'),
                'score': ac_score,
                'reason': ac_reason,
            } if ac_match else None,
            'real_global': real_global,
            'comparison': comparison,
            'matched_costs_count': len(matched_rows),
            'matched_costs_sample': top_matches,
        })

    def sort_key(x):
        deltas = [abs(v['delta']) for v in x['comparison'].values() if v.get('delta') is not None]
        return (0 if x['matched_costs_count'] else 1, -(max(deltas) if deltas else 0), -x['best_match_score'], (x.get('title') or ''))
    result_items.sort(key=sort_key)

    total = len(result_items)
    page_items = result_items[offset: offset + limit]

    return {
        'items': page_items,
        'total': total,
        'offset': offset,
        'limit': limit,
        'territories': sorted(territories_set),
        'min_score': min_score,
        'reference': reference,
    }


# --- Article unit conversions (C) ---

async def list_article_unit_conversions(db: AsyncSession, *, q: str | None = None, active_only: bool = False) -> list[ChiffrageArticleUnitConversion]:
    stmt = select(ChiffrageArticleUnitConversion)
    if active_only:
        stmt = stmt.where(ChiffrageArticleUnitConversion.is_active == True)  # noqa: E712
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            ChiffrageArticleUnitConversion.code_hub.ilike(like),
            ChiffrageArticleUnitConversion.code_std.ilike(like),
            ChiffrageArticleUnitConversion.label.ilike(like),
            ChiffrageArticleUnitConversion.note.ilike(like),
        ))
    stmt = stmt.order_by(ChiffrageArticleUnitConversion.updated_at.desc(), ChiffrageArticleUnitConversion.id.desc()).limit(500)
    return (await db.execute(stmt)).scalars().all()


async def create_article_unit_conversion(db: AsyncSession, *, payload: dict, actor_user_id: int | None = None) -> ChiffrageArticleUnitConversion:
    row = ChiffrageArticleUnitConversion(
        code_hub=(payload.get('code_hub') or None),
        code_std=(payload.get('code_std') or None),
        label=(payload.get('label') or None),
        real_unit=(payload.get('real_unit') or None),
        ref_unit=(payload.get('ref_unit') or None),
        factor_real_to_ref=payload.get('factor_real_to_ref'),
        note=(payload.get('note') or None),
        is_active=bool(payload.get('is_active', True)),
        source=(payload.get('source') or 'manual'),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def update_article_unit_conversion(db: AsyncSession, *, conv_id: int, payload: dict) -> ChiffrageArticleUnitConversion | None:
    row = await db.get(ChiffrageArticleUnitConversion, conv_id)
    if not row:
        return None
    for field in ['code_hub','code_std','label','real_unit','ref_unit','factor_real_to_ref','note','is_active','source']:
        if field in payload and payload[field] is not None:
            setattr(row, field, payload[field])
    # allow explicit nulls for optional string fields
    for field in ['code_hub','code_std','label','real_unit','ref_unit','note']:
        if field in payload and payload[field] is None:
            setattr(row, field, None)
    await db.commit()
    await db.refresh(row)
    return row


async def delete_article_unit_conversion(db: AsyncSession, *, conv_id: int) -> bool:
    row = await db.get(ChiffrageArticleUnitConversion, conv_id)
    if not row:
        return False
    await db.delete(row)
    await db.commit()
    return True
