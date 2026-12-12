from pathlib import Path
from decimal import Decimal
from fastapi import UploadFile
from openpyxl import load_workbook
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.chiffrage import (
    ChiffrageBudget,
    ChiffrageNomenclatureNode,
    ChiffrageProject,
    ChiffrageProjectHousing,
    ChiffrageProjectWorship,
    ChiffrageVersion,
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
