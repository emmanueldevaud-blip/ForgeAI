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
        "location_region", "location_city", "site_name", "reference_year", "study_phase",
        "land_area_m2", "building_area_m2", "floor_area_m2", "currency_code", "description", "status",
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
