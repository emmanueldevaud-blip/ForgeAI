from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user, require_module_enabled, require_permission
from app.db.session import get_db
from app.schemas.chiffrage import (
    ArticleUnitConversionCreate,
    ArticleUnitConversionUpdate,
    ArticleUnitConversionResponse,
    BudgetCreate,
    BudgetListResponse,
    BudgetResponse,
    BudgetUpdate,
    ImportBatchListResponse,
    ImportBatchResponse,
    ImportValidateResponse,
    LineListResponse,
    LineResponse,
    MaterializeResponse,
    NomenclatureListResponse,
    NomenclatureNodeResponse,
    BudgetDetailListResponse,
    BudgetDetailResponse,
    BudgetEdeDetailListResponse,
    BudgetEdeDetailResponse,
    CostDetailListResponse,
    CostDetailResponse,
    StandardArticleCostListResponse,
    StandardArticleCostResponse,
    StandardArticleCostImportPreviewResponse,
    CatalogueArticleListResponse,
    CatalogueArticleResponse,
    CatalogueArticleImportPreviewResponse,
    ProjectCreate,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdate,
    StagedRowListResponse,
    StagedRowResponse,
    VersionListResponse,
    VersionResponse,
    VersionBaselineResponse,
    CompareProjectsRequest,
)
from app.services import chiffrage as svc
from app.services import chiffrage_import as import_svc
from app.services import chiffrage_comparison as cmp_svc
from app.services import chiffrage_standards as std_svc
from app.services import chiffrage_references as ref_svc
from fastapi.responses import StreamingResponse
import io
from datetime import datetime
import csv

router = APIRouter(prefix="/chiffrage", tags=["chiffrage"])


def _project_response(project) -> ProjectResponse:
    data = ProjectResponse.model_validate(project)
    counts = svc.project_counts(project)
    return data.model_copy(update=counts)


def _budget_response(budget) -> BudgetResponse:
    data = BudgetResponse.model_validate(budget)
    return data.model_copy(update={"versions_count": len(budget.versions or [])})


@router.get("/projects", response_model=ProjectListResponse)
async def list_projects(
    q: str | None = None,
    typology: str | None = None,
    status: str | None = None,
    reference_year: int | None = Query(default=None),
    study_phase: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_projects(
        db,
        q=q,
        typology=typology,
        status=status,
        reference_year=reference_year,
        study_phase=study_phase,
        page=page,
        page_size=page_size,
    )
    # counts require budgets/versions; for list we return lightweight counts as 0 unless loaded
    return ProjectListResponse(
        items=[ProjectResponse.model_validate(p).model_copy(update={"budgets_count": 0, "versions_count": 0, "has_baseline": False}) for p in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/projects", response_model=ProjectResponse, status_code=201)
async def create_project(
    payload: ProjectCreate,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.create")),
    db: AsyncSession = Depends(get_db),
):
    try:
        project = await svc.create_project(db, payload, user_id=getattr(current_user, "id", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _project_response(project)


@router.post("/projects/import/preview")
async def preview_import_projects(
    file: UploadFile = File(...),
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.create")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.preview_projects_import_from_excel(db, file=file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/projects/import/apply")
async def apply_import_projects(
    payload: dict,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.create")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.apply_projects_import(db, payload=payload, user_id=getattr(current_user, "id", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/projects/import")
async def import_projects(
    file: UploadFile = File(...),
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.create")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.import_projects_from_excel(db, file=file, user_id=getattr(current_user, "id", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/projects/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    return _project_response(project)


@router.put("/projects/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: int,
    payload: ProjectUpdate,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.update")),
    db: AsyncSession = Depends(get_db),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    try:
        project = await svc.update_project(db, project, payload, user_id=getattr(current_user, "id", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _project_response(project)


@router.post("/projects/{project_id}/archive", response_model=ProjectResponse)
async def archive_project(
    project_id: int,
    archived: bool = True,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.archive")),
    db: AsyncSession = Depends(get_db),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    project = await svc.set_project_archived(db, project, archived=archived, user_id=getattr(current_user, "id", None))
    return _project_response(project)


@router.get("/projects/{project_id}/budgets", response_model=BudgetListResponse)
async def list_budgets(
    project_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    items = await svc.list_budgets(db, project_id)
    return BudgetListResponse(items=[_budget_response(b) for b in items], total=len(items))


@router.post("/projects/{project_id}/budgets", response_model=BudgetResponse, status_code=201)
async def create_budget(
    project_id: int,
    payload: BudgetCreate,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.update")),
    db: AsyncSession = Depends(get_db),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    budget = await svc.create_budget(db, project, payload, user_id=getattr(current_user, "id", None))
    return _budget_response(budget)


@router.put("/budgets/{budget_id}", response_model=BudgetResponse)
async def update_budget(
    budget_id: int,
    payload: BudgetUpdate,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.update")),
    db: AsyncSession = Depends(get_db),
):
    budget = await svc.get_budget(db, budget_id)
    if not budget:
        raise HTTPException(status_code=404, detail="Budget introuvable")
    budget = await svc.update_budget(db, budget, payload, user_id=getattr(current_user, "id", None))
    return _budget_response(budget)

@router.post("/imports/analyze", response_model=ImportBatchResponse, status_code=201)
async def analyze_import(
    project_id: int = Query(...),
    budget_id: int = Query(...),
    file: UploadFile = File(...),
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    project = await svc.get_project(db, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Projet introuvable")
    budget = await svc.get_budget(db, budget_id)
    if not budget or budget.project_id != project.id:
        raise HTTPException(status_code=404, detail="Budget introuvable pour ce projet")
    try:
        batch = await import_svc.analyze_chiffrage_import(db, project=project, budget=budget, file=file, user_id=getattr(current_user, "id", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return ImportBatchResponse.model_validate(batch)


@router.get("/imports", response_model=ImportBatchListResponse)
async def list_imports(
    project_id: int | None = None,
    budget_id: int | None = None,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items = await import_svc.list_import_batches(db, project_id=project_id, budget_id=budget_id)
    return ImportBatchListResponse(items=[ImportBatchResponse.model_validate(x) for x in items], total=len(items))


@router.get("/imports/{batch_id}", response_model=ImportBatchResponse)
async def get_import(batch_id: int, _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.view")), db: AsyncSession = Depends(get_db)):
    batch = await import_svc.get_import_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Lot d'import introuvable")
    return ImportBatchResponse.model_validate(batch)


@router.get("/imports/{batch_id}/rows", response_model=StagedRowListResponse)
async def get_import_rows(
    batch_id: int,
    level: int | None = None,
    anomalies_only: bool = False,
    limit: int = Query(default=500, ge=1, le=2000),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    batch = await import_svc.get_import_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Lot d'import introuvable")
    rows = await import_svc.list_staged_rows(db, batch_id, level=level, anomalies_only=anomalies_only, limit=limit)
    return StagedRowListResponse(items=[StagedRowResponse.model_validate(r) for r in rows], total=len(rows))


@router.post("/imports/{batch_id}/validate", response_model=ImportValidateResponse)
async def validate_import(
    batch_id: int,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    batch = await import_svc.get_import_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Lot d'import introuvable")
    try:
        version = await import_svc.validate_import_batch(db, batch=batch, user_id=getattr(current_user, "id", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return ImportValidateResponse(batch_id=batch.id, version_id=version.id, version_number=version.version_number, status=batch.status, message="Import validé. Nouvelle version de budget créée (baseline inchangée).")


@router.get("/nomenclature", response_model=NomenclatureListResponse)
async def list_nomenclature(
    level: int | None = Query(default=None, ge=2, le=4),
    parent_id: int | None = None,
    typology_scope: str | None = None,
    active_only: bool = False,
    search: str | None = None,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.referential.view")),
    db: AsyncSession = Depends(get_db),
):
    items = await svc.list_nomenclature_nodes(
        db,
        level=level,
        parent_id=parent_id,
        typology_scope=typology_scope,
        active_only=active_only,
        search=search,
    )
    return NomenclatureListResponse(items=[NomenclatureNodeResponse.model_validate(x) for x in items], total=len(items))


@router.get("/budget-details/projects")
async def list_budget_detail_projects(
    q: str | None = Query(default=None),
    project_no: str | None = Query(default=None),
    project_name: str | None = Query(default=None),
    project_dim_code: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_budget_detail_projects(
        db, q=q, project_no=project_no, project_name=project_name,
        project_dim_code=project_dim_code, page=page, page_size=page_size,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/budget-details", response_model=BudgetDetailListResponse)
async def list_budget_details(
    q: str | None = None,
    project_no: str | None = None,
    project_name: str | None = None,
    project_dim_code: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_budget_details(
        db,
        q=q,
        project_no=project_no,
        project_name=project_name,
        project_dim_code=project_dim_code,
        page=page,
        page_size=page_size,
    )
    return BudgetDetailListResponse(
        items=[BudgetDetailResponse.model_validate(x) for x in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/budget-details/import/preview")
async def preview_budget_details_import(
    file: UploadFile = File(...),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.preview_budget_details_import_from_excel(db, file=file)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/budget-details/import/apply")
async def apply_budget_details_import(
    file: UploadFile = File(...),
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.apply_budget_details_import(db, file=file, user_id=current_user.id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/budget-details/import")
async def import_budget_details(
    file: UploadFile = File(...),
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.import_budget_details_from_excel(db, file=file, user_id=current_user.id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))



@router.get("/budget-ede-details/projects")
async def list_budget_ede_detail_projects(
    q: str | None = Query(default=None),
    project_no: str | None = Query(default=None),
    project_name: str | None = Query(default=None),
    project_dim_code: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_budget_ede_detail_projects(
        db, q=q, project_no=project_no, project_name=project_name,
        project_dim_code=project_dim_code, page=page, page_size=page_size,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/budget-ede-details", response_model=BudgetEdeDetailListResponse)
async def list_budget_ede_details(
    q: str | None = None,
    project_no: str | None = None,
    project_name: str | None = None,
    project_dim_code: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_budget_ede_details(
        db,
        q=q,
        project_no=project_no,
        project_name=project_name,
        project_dim_code=project_dim_code,
        page=page,
        page_size=page_size,
    )
    return BudgetEdeDetailListResponse(
        items=[BudgetEdeDetailResponse.model_validate(x) for x in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/budget-ede-details/import/preview")
async def preview_budget_ede_details_import(
    project_id: int = Form(...),
    file: UploadFile = File(...),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.preview_budget_ede_details_import_from_excel(db, file=file, project_id=project_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/budget-ede-details/import/apply")
async def apply_budget_ede_details_import(
    project_id: int = Form(...),
    file: UploadFile = File(...),
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.apply_budget_ede_details_import(db, file=file, project_id=project_id, user_id=current_user.id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/analysis/ede-vs-pmc")
async def get_budget_ede_vs_pmc_analysis(
    q: str | None = None,
    project_no: str | None = None,
    location_country: str | None = None,
    status: str | None = None,
    typology: str | None = None,
    project_category: str | None = None,
    min_overrun_pct: float | None = None,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    return await svc.get_budget_ede_vs_pmc_analysis(
        db,
        q=q,
        project_no=project_no,
        location_country=location_country,
        status=status,
        typology=typology,
        project_category=project_category,
        min_overrun_pct=min_overrun_pct,
    )


@router.get("/analysis/article-costs")
async def get_article_cost_analysis(
    q: str | None = None,
    category: str | None = None,
    territory: str | None = None,
    supplier: str | None = None,
    min_score: int = Query(default=50, ge=0, le=100),
    reference: str = Query(default="article_cost"),
    include_unmatched: bool = False,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    return await svc.get_article_cost_analysis(
        db,
        q=q,
        category=category,
        territory=territory,
        supplier=supplier,
        min_score=min_score,
        reference=reference,
        include_unmatched=include_unmatched,
        limit=limit,
        offset=offset,
    )


@router.get("/analysis/cost-drilldown", response_model=CostDetailListResponse)
async def analysis_cost_drilldown(
    project_number: str | None = None,
    proj_dim_code: str | None = None,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_cost_details(
        db,
        q=q,
        project_number=project_number,
        proj_dim_code=proj_dim_code,
        page=page,
        page_size=page_size,
    )
    return CostDetailListResponse(
        items=[CostDetailResponse.model_validate(x) for x in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/analysis/ede-vs-pmc/export")
async def export_budget_ede_vs_pmc_analysis(
    q: str | None = None,
    project_no: str | None = None,
    location_country: str | None = None,
    status: str | None = None,
    typology: str | None = None,
    project_category: str | None = None,
    min_overrun_pct: float | None = None,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    from io import BytesIO
    from openpyxl import Workbook
    from fastapi.responses import StreamingResponse

    data = await svc.get_budget_ede_vs_pmc_analysis(
        db,
        q=q,
        project_no=project_no,
        location_country=location_country,
        status=status,
        typology=typology,
        project_category=project_category,
        min_overrun_pct=min_overrun_pct,
    )
    wb = Workbook()
    ws = wb.active
    ws.title = "Analyse"
    ws.append([
        "Project No","Project Name","Geo","Statut","Typologie",
        "Groupe (2 car.)","Poste analytique","Libell? poste",
        "Budget EDE (ref)","EDE ?/m?","Budget PMC","PMC ?/m?","Ecart PMC","Ecart PMC %","Ecart PMC ?/m?",
        "Co?t r?el PMC","Co?t r?el ?/m?","Ecart Co?t r?el","Ecart Co?t r?el %","Ecart Co?t r?el ?/m?",
        "Surface type","Surface m?"
    ])
    for proj in (data.get('items') or []):
        pno = proj.get('project_no'); pname = proj.get('project_name')
        geo = proj.get('location_country'); st = proj.get('status'); typo = proj.get('typology')
        # totals row
        t = proj.get('totals') or {}
        ws.append([pno,pname,geo,st,typo,"TOTAL","","",t.get('ede'),None,t.get('pmc'),None,t.get('delta_pmc'),t.get('delta_pmc_pct'),None,t.get('cost'),None,t.get('delta_cost'),t.get('delta_cost_pct'),None,None,None])
        for line in (proj.get('lines') or []):
            code = line.get('project_dim_code')
            group = (str(code).strip()[:2] if code else '(sans code)')
            ws.append([
                pno,pname,geo,st,typo,
                group,
                code,
                line.get('project_dimension_name'),
                line.get('ede'), line.get('ede_m2'),
                line.get('pmc'), line.get('pmc_m2'),
                line.get('delta_pmc'), line.get('delta_pmc_pct'), line.get('delta_pmc_m2'),
                line.get('cost'), line.get('cost_m2'),
                line.get('delta_cost'), line.get('delta_cost_pct'), line.get('delta_cost_m2'),
                line.get('surface_type'), line.get('surface_m2'),
            ])
    bio = BytesIO()
    wb.save(bio)
    bio.seek(0)
    headers = {"Content-Disposition": 'attachment; filename="analyse_ede_pmc.xlsx"'}
    return StreamingResponse(bio, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=headers)


@router.get("/cost-details/projects")
async def list_cost_detail_projects(
    q: str | None = Query(default=None),
    project_number: str | None = Query(default=None),
    proj_dim_code: str | None = Query(default=None),
    cost_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_cost_detail_projects(
        db, q=q, project_number=project_number, proj_dim_code=proj_dim_code,
        cost_type=cost_type, page=page, page_size=page_size,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/cost-details", response_model=CostDetailListResponse)
async def list_cost_details(
    q: str | None = None,
    project_number: str | None = None,
    proj_dim_code: str | None = None,
    cost_type: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_cost_details(
        db,
        q=q,
        project_number=project_number,
        proj_dim_code=proj_dim_code,
        cost_type=cost_type,
        page=page,
        page_size=page_size,
    )
    return CostDetailListResponse(
        items=[CostDetailResponse.model_validate(x) for x in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/cost-details/import/preview")
async def preview_cost_details_import(
    file: UploadFile = File(...),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.preview_cost_details_import_from_excel(db, file=file)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/cost-details/import/apply")
async def apply_cost_details_import(
    file: UploadFile = File(...),
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await svc.apply_cost_details_import(db, file=file, user_id=current_user.id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/imports/{batch_id}/materialize", response_model=MaterializeResponse)
async def materialize_import(
    batch_id: int,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    batch = await import_svc.get_import_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Lot d'import introuvable")
    try:
        result = await import_svc.materialize_import_batch(db, batch=batch)
        await db.commit()
    except ValueError as e:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    return MaterializeResponse(**result)


@router.get("/budgets/{budget_id}/versions", response_model=VersionListResponse)
async def list_versions(
    budget_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    budget = await svc.get_budget(db, budget_id)
    if not budget:
        raise HTTPException(status_code=404, detail="Budget introuvable")
    items = await import_svc.list_versions(db, budget_id=budget_id)
    return VersionListResponse(items=[VersionResponse.model_validate(x) for x in items], total=len(items))


@router.get("/versions/{version_id}", response_model=VersionResponse)
async def get_version(
    version_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    version = await import_svc.get_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version introuvable")
    return VersionResponse.model_validate(version)


@router.get("/versions/{version_id}/lines", response_model=LineListResponse)
async def list_version_lines(
    version_id: int,
    level: int | None = Query(default=None, ge=1, le=5),
    parent_line_id: int | None = Query(default=None),
    anomalies_only: bool = False,
    limit: int = Query(default=2000, ge=1, le=5000),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    version = await import_svc.get_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version introuvable")
    items = await import_svc.list_version_lines(db, version_id=version_id, level=level, parent_line_id=parent_line_id, anomalies_only=anomalies_only, limit=limit)
    return LineListResponse(items=[LineResponse.model_validate(x) for x in items], total=len(items))


@router.post("/versions/{version_id}/validate-version", response_model=VersionResponse)
async def validate_version(
    version_id: int,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.version.validate")),
    db: AsyncSession = Depends(get_db),
):
    version = await import_svc.get_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version introuvable")
    try:
        version = await cmp_svc.mark_version_validated(db, version=version, user_id=getattr(current_user, "id", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return VersionResponse.model_validate(version)


@router.post("/versions/{version_id}/set-baseline", response_model=VersionBaselineResponse)
async def set_baseline(
    version_id: int,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.version.baseline")),
    db: AsyncSession = Depends(get_db),
):
    version = await import_svc.get_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version introuvable")
    try:
        version = await cmp_svc.set_baseline_version(db, version=version, user_id=getattr(current_user, "id", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return VersionBaselineResponse(id=version.id, project_id=version.project_id, is_baseline=version.is_baseline, status=version.status, message="Baseline mise à jour (action explicite).")


@router.get("/projects/{project_id}/comparison/versions")
async def compare_project_versions(
    project_id: int,
    reference_version_id: int | None = None,
    current_version_id: int | None = None,
    level: int = Query(default=2, ge=1, le=4),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.compare")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await cmp_svc.compare_versions(db, project_id=project_id, reference_version_id=reference_version_id, current_version_id=current_version_id, level=level)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/projects/{project_id}/analytics")
async def project_analytics(
    project_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await cmp_svc.project_analytics(db, project_id=project_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))



@router.post("/compare/projects")
async def compare_projects(
    payload: CompareProjectsRequest,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.compare")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await cmp_svc.compare_projects(db, project_ids=payload.project_ids, version_ids=payload.version_ids, level=payload.level)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- Lot 6: Standards ---

@router.get("/standards")
async def list_standards(
    typology: str | None = None,
    active_only: bool = False,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items = await std_svc.list_standard_sets(db, typology=typology, active_only=active_only)
    return {"items": [
        {"id": s.id, "name": s.name, "typology": s.typology, "scope": s.scope, "unit_code": s.unit_code, "currency_code": s.currency_code,
         "version_label": s.version_label, "valid_from": s.valid_from, "valid_to": s.valid_to, "is_active": s.is_active, "notes": s.notes}
        for s in items
    ], "total": len(items)}


@router.post("/standards", status_code=201)
async def create_standard(
    payload: dict,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.referential.manage")),
    db: AsyncSession = Depends(get_db),
):
    try:
        obj = await std_svc.create_standard_set(db, payload, user_id=getattr(current_user, "id", None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": obj.id, "name": obj.name, "typology": obj.typology, "unit_code": obj.unit_code, "currency_code": obj.currency_code, "lines_count": len(obj.lines or [])}


@router.get("/standards/{standard_id}")
async def get_standard(
    standard_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    obj = await std_svc.get_standard_set(db, standard_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Standard introuvable")
    return {
        "id": obj.id, "name": obj.name, "typology": obj.typology, "scope": obj.scope, "unit_code": obj.unit_code,
        "currency_code": obj.currency_code, "version_label": obj.version_label, "valid_from": obj.valid_from,
        "valid_to": obj.valid_to, "is_active": obj.is_active, "notes": obj.notes,
        "lines": [
            {"id": l.id, "area_code": l.area_code, "element_code": l.element_code, "subelement_code": l.subelement_code,
             "label": l.label, "unit_code": l.unit_code, "amount": float(l.amount), "currency_code": l.currency_code, "notes": l.notes}
            for l in (obj.lines or [])
        ]
    }


@router.get("/versions/{version_id}/compare-standard/{standard_id}")
async def compare_version_to_standard(
    version_id: int,
    standard_id: int,
    level: int = Query(default=4, ge=1, le=4),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.compare")),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await std_svc.compare_version_to_standard(db, version_id=version_id, standard_set_id=standard_id, level=level)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- Lot 9: Exports (CSV) ---

@router.get("/versions/{version_id}/export.csv")
async def export_version_csv(
    version_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    version = await import_svc.get_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version introuvable")
    lines = await import_svc.list_version_lines(db, version_id=version_id, limit=10000)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';')
    w.writerow(["level","area_code","element_code","subelement_code","ratio_code","label","option_phase","quantity","unit_code","unit_cost","amount_excl_inflation","inflation_amount","amount_incl_inflation","source_quantity","source_unit_cost","source_amount_excl_inflation","source_row_number","anomaly_flags","is_computed"])
    for l in lines:
        w.writerow([l.level,l.area_code,l.element_code,l.subelement_code,l.ratio_code,l.label,l.option_phase,l.quantity,l.unit_code,l.unit_cost,l.amount_excl_inflation,l.inflation_amount,l.amount_incl_inflation,l.source_quantity,l.source_unit_cost,l.source_amount_excl_inflation,l.source_row_number,"|".join(l.anomaly_flags or []),l.is_computed])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename=chiffrage-version-{version_id}.csv"})


@router.get("/imports/{batch_id}/corrections/export.csv")
async def export_import_corrections_csv(
    batch_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    from app.models.chiffrage import ChiffrageImportCorrectionAudit
    batch = await import_svc.get_import_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Lot d'import introuvable")
    rows = list((await db.execute(select(ChiffrageImportCorrectionAudit).where(ChiffrageImportCorrectionAudit.batch_id == batch_id).order_by(ChiffrageImportCorrectionAudit.created_at.asc(), ChiffrageImportCorrectionAudit.id.asc()))).scalars().all())
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';')
    w.writerow(["id","batch_id","staged_row_id","source_row_number","author_username","anomaly_code","field_name","original_value","corrected_value","reason","created_at"])
    for r in rows:
        w.writerow([r.id,r.batch_id,r.staged_row_id,r.source_row_number,r.author_username,r.anomaly_code,r.field_name,r.original_value,r.corrected_value,r.reason,r.created_at.isoformat() if r.created_at else None])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename=chiffrage-import-{batch_id}-corrections.csv"})


@router.get("/imports/{batch_id}/anomalies/export.csv")
async def export_import_anomalies_csv(
    batch_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    batch = await import_svc.get_import_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Lot d'import introuvable")
    rows = await import_svc.list_staged_rows(db, batch_id, anomalies_only=True, limit=10000)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=';')
    w.writerow(["row_number","level","area_code","element_code","subelement_code","ratio_code","label","quantity_raw","unit_raw","unit_cost_raw","total_raw","resolution_status","is_blocking","anomaly_codes","anomaly_messages"])
    for r in rows:
        w.writerow([r.row_number,r.level,r.area_code,r.element_code,r.subelement_code,r.ratio_code,r.label_raw,r.quantity_raw,r.unit_raw,r.unit_cost_raw,r.total_raw,r.resolution_status,r.is_blocking,"|".join(r.anomaly_codes or [])," | ".join(r.anomaly_messages or [])])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename=chiffrage-import-{batch_id}-anomalies.csv"})


# --- Lot 7: anomaly resolution (minimal) ---

@router.post("/imports/{batch_id}/rows/{row_id}/resolve")
async def resolve_staged_row(
    batch_id: int,
    row_id: int,
    payload: dict,
    current_user=Depends(get_current_active_user),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    batch = await import_svc.get_import_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Lot d'import introuvable")
    if batch.status in {"validated", "integrated"}:
        raise HTTPException(status_code=400, detail="Lot déjà validé/intégré: résolution impossible.")
    from app.models.chiffrage import ChiffrageImportStagedRow, ChiffrageImportCorrectionAudit
    row = (await db.execute(select(ChiffrageImportStagedRow).where(ChiffrageImportStagedRow.id == row_id, ChiffrageImportStagedRow.batch_id == batch_id))).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Ligne introuvable")
    original_value = row.imported_value if row.imported_value is not None else row.computed_value_in_file
    imported_value = payload.get("imported_value")
    if imported_value is not None and str(imported_value).strip() != "":
        row.imported_value = str(imported_value).strip()
        row.resolution_status = "manual_override"
    row.is_blocking = False
    codes = list(row.anomaly_codes or [])
    if "MANUALLY_RESOLVED" not in codes:
        codes.append("MANUALLY_RESOLVED")
    row.anomaly_codes = codes
    msgs = list(row.anomaly_messages or [])
    note = payload.get("note")
    if note:
        msgs.append(f"Résolution manuelle: {note}")
    row.anomaly_messages = msgs
    audit = ChiffrageImportCorrectionAudit(
        batch_id=batch_id,
        staged_row_id=row.id,
        author_id=getattr(current_user, "id", None),
        author_username=getattr(current_user, "username", None) or getattr(current_user, "email", None),
        anomaly_code=(codes[0] if codes else None),
        field_name="imported_value",
        original_value=str(original_value) if original_value is not None else None,
        corrected_value=str(row.imported_value) if row.imported_value is not None else None,
        reason=str(note) if note else None,
        source_row_number=row.row_number,
    )
    db.add(audit)
    blocking = (await db.execute(select(func.count()).select_from(ChiffrageImportStagedRow).where(ChiffrageImportStagedRow.batch_id == batch_id, ChiffrageImportStagedRow.is_blocking.is_(True), ChiffrageImportStagedRow.level == 5))).scalar_one() or 0
    batch.rows_blocking = int(blocking)
    await db.commit()
    await db.refresh(row)
    return {"id": row.id, "is_blocking": row.is_blocking, "resolution_status": row.resolution_status, "imported_value": row.imported_value, "anomaly_codes": row.anomaly_codes, "audit_id": audit.id}


@router.get("/imports/{batch_id}/corrections")
async def list_import_corrections(
    batch_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    from app.models.chiffrage import ChiffrageImportCorrectionAudit
    batch = await import_svc.get_import_batch(db, batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Lot d'import introuvable")
    rows = list((await db.execute(select(ChiffrageImportCorrectionAudit).where(ChiffrageImportCorrectionAudit.batch_id == batch_id).order_by(ChiffrageImportCorrectionAudit.created_at.desc(), ChiffrageImportCorrectionAudit.id.desc()))).scalars().all())
    return {"items": [{"id": r.id, "batch_id": r.batch_id, "staged_row_id": r.staged_row_id, "author_id": r.author_id, "author_username": r.author_username, "anomaly_code": r.anomaly_code, "field_name": r.field_name, "original_value": r.original_value, "corrected_value": r.corrected_value, "reason": r.reason, "source_row_number": r.source_row_number, "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows], "total": len(rows)}

@router.get("/versions/{version_id}/export.xlsx")
async def export_version_xlsx(
    version_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    version = await import_svc.get_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version introuvable")
    lines = await import_svc.list_version_lines(db, version_id=version_id, limit=10000)
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Lignes"
    headers = ["level","area_code","element_code","subelement_code","ratio_code","label","option_phase","quantity","unit_code","unit_cost","amount_excl_inflation","inflation_amount","amount_incl_inflation","source_quantity","source_unit_cost","source_amount_excl_inflation","source_row_number","anomaly_flags","is_computed"]
    ws.append(headers)
    for l in lines:
        ws.append([l.level,l.area_code,l.element_code,l.subelement_code,l.ratio_code,l.label,l.option_phase,
                   float(l.quantity) if l.quantity is not None else None,
                   l.unit_code,
                   float(l.unit_cost) if l.unit_cost is not None else None,
                   float(l.amount_excl_inflation) if l.amount_excl_inflation is not None else None,
                   float(l.inflation_amount) if l.inflation_amount is not None else None,
                   float(l.amount_incl_inflation) if l.amount_incl_inflation is not None else None,
                   l.source_quantity,l.source_unit_cost,l.source_amount_excl_inflation,l.source_row_number,
                   "|".join(l.anomaly_flags or []),l.is_computed])
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f"attachment; filename=chiffrage-version-{version_id}.xlsx"})


# --- Lot 8: Ratios / Articles references ---

@router.get("/references/ratios")
async def list_ratio_references(q: str | None = None, limit: int = Query(default=500, ge=1, le=5000),
    _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.view")), db: AsyncSession = Depends(get_db)):
    items = await ref_svc.list_ratios(db, q=q, limit=limit)
    return {"items": [{"id":i.id,"code":i.code,"label":i.label,"unit_code":i.unit_code,"typology_scope":i.typology_scope,"value": float(i.value) if i.value is not None else None,"currency_code":i.currency_code,"source_name":i.source_name} for i in items], "total": len(items)}

@router.get("/references/articles")
async def list_article_references(q: str | None = None, territory: str | None = None, limit: int = Query(default=500, ge=1, le=5000),
    _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.view")), db: AsyncSession = Depends(get_db)):
    items = await ref_svc.list_articles(db, q=q, territory=territory, limit=limit)
    return {"items": [{"id":i.id,"code":i.code,"label":i.label,"unit_code":i.unit_code,"territory":i.territory,"price": float(i.price) if i.price is not None else None,"currency_code":i.currency_code,"source_name":i.source_name} for i in items], "total": len(items)}

@router.post("/references/import")
async def import_references(file: UploadFile = File(...), replace_source: bool = False,
    current_user=Depends(get_current_active_user), _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.referential.manage")), db: AsyncSession = Depends(get_db)):
    try:
        return await ref_svc.import_references_from_xlsx(db, file=file, replace_source=replace_source)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

# --- Lot 8: reference matching ---

@router.get("/versions/{version_id}/reference-matches/suggest")
async def suggest_reference_matches(version_id: int, limit: int = Query(default=200, ge=1, le=1000),
    _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.view")), db: AsyncSession = Depends(get_db)):
    try:
        return await ref_svc.suggest_reference_matches(db, version_id=version_id, limit=limit)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/versions/{version_id}/reference-matches")
async def list_reference_matches(version_id: int,
    _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.view")), db: AsyncSession = Depends(get_db)):
    items = await ref_svc.list_reference_matches(db, version_id=version_id)
    return {"items": [{"id":m.id,"project_id":m.project_id,"version_id":m.version_id,"line_id":m.line_id,"ref_type":m.ref_type,"ref_id":m.ref_id,"ref_code":m.ref_code,"ref_label":m.ref_label,"confidence":m.confidence,"reason":m.reason,"status":m.status,"note":m.note,"proposed_by_id":m.proposed_by_id,"confirmed_by_id":m.confirmed_by_id,"reverted_by_id":m.reverted_by_id,"confirmed_at":m.confirmed_at.isoformat() if m.confirmed_at else None,"reverted_at":m.reverted_at.isoformat() if m.reverted_at else None,"created_at":m.created_at.isoformat() if m.created_at else None,"metadata_json":m.metadata_json} for m in items], "total": len(items)}


@router.post("/versions/{version_id}/reference-matches")
async def create_reference_match(version_id: int, payload: dict,
    current_user=Depends(get_current_active_user), _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.referential.manage")), db: AsyncSession = Depends(get_db)):
    try:
        m = await ref_svc.create_reference_match(db, version_id=version_id, line_id=int(payload.get('line_id')), ref_type=str(payload.get('ref_type')), ref_id=int(payload.get('ref_id')), user=current_user, note=payload.get('note'))
        return {"id": m.id, "status": m.status, "confidence": m.confidence, "reason": m.reason}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reference-matches/{match_id}/confirm")
async def confirm_reference_match(match_id: int, payload: dict | None = None,
    current_user=Depends(get_current_active_user), _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.referential.manage")), db: AsyncSession = Depends(get_db)):
    try:
        m = await ref_svc.set_reference_match_status(db, match_id=match_id, status='confirmed', user=current_user, note=(payload or {}).get('note'))
        return {"id": m.id, "status": m.status}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reference-matches/{match_id}/reject")
async def reject_reference_match(match_id: int, payload: dict | None = None,
    current_user=Depends(get_current_active_user), _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.referential.manage")), db: AsyncSession = Depends(get_db)):
    try:
        m = await ref_svc.set_reference_match_status(db, match_id=match_id, status='rejected', user=current_user, note=(payload or {}).get('note'))
        return {"id": m.id, "status": m.status}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reference-matches/{match_id}/revert")
async def revert_reference_match(match_id: int, payload: dict | None = None,
    current_user=Depends(get_current_active_user), _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.referential.manage")), db: AsyncSession = Depends(get_db)):
    try:
        m = await ref_svc.set_reference_match_status(db, match_id=match_id, status='reverted', user=current_user, note=(payload or {}).get('note'))
        return {"id": m.id, "status": m.status}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))



# --- Lot 9: additional exports ---

from app.services import chiffrage_exports as exp_svc
from app.services import chiffrage_comparison as _cmp


@router.get("/versions/{version_id}/export.pdf")
async def export_version_pdf(version_id: int,
    _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.view")), db: AsyncSession = Depends(get_db)):
    version = await import_svc.get_version(db, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version introuvable")
    project = (await db.execute(select(ChiffrageProject).where(ChiffrageProject.id == version.project_id))).scalar_one_or_none()
    lines = await import_svc.list_version_lines(db, version_id=version_id, limit=5000)
    meta = [
        ("Projet", f"{project.name if project else ''} (ID {version.project_id})"),
        ("Typologie", project.typology if project else ''),
        ("Version", f"v{version.version_number} - {version.label or ''}"),
        ("Statut", version.status),
        ("Baseline", "Oui" if version.is_baseline else "Non"),
        ("Devise", version.currency_code or (project.currency_code if project else 'EUR')),
        ("Date génération", datetime.utcnow().isoformat() + 'Z'),
        ("Source", "ForgeAI Chiffrage"),
    ]
    totals = [f"Total HT (hors inflation): {version.total_excl_inflation}", f"Inflation: {version.total_inflation}", f"Total TTC inflation incl.: {version.total_incl_inflation}"]
    # by phase
    phase_map = {}
    for l in lines:
        if l.level != 5: continue
        k = (l.option_phase or 'Sans phase')
        phase_map[k] = phase_map.get(k, Decimal('0')) + (Decimal(str(l.amount_excl_inflation)) if l.amount_excl_inflation is not None else Decimal('0'))
    phase_lines = [f"{k}: {v}" for k,v in sorted(phase_map.items(), key=lambda x:x[1], reverse=True)] or ["Aucune donnée"]
    # top lines
    l5 = [l for l in lines if l.level == 5]
    l5_sorted = sorted(l5, key=lambda x: Decimal(str(x.amount_excl_inflation)) if x.amount_excl_inflation is not None else Decimal('-999999999'), reverse=True)[:15]
    top_lines = [f"{l.area_code}.{l.element_code}.{l.subelement_code} {l.label or ''} | Qté={l.quantity} {l.unit_code or ''} | PU={l.unit_cost} | Montant={l.amount_excl_inflation}" for l in l5_sorted] or ["Aucune ligne L5"]
    pdf = exp_svc.build_simple_pdf("Synthèse Chiffrage - Version", meta, [("Totaux", totals), ("Ventilation par phase/option", phase_lines), ("Top postes L5", top_lines)])
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename=chiffrage-version-{version_id}-synthese.pdf"})


@router.get("/projects/{project_id}/export.pdf")
async def export_project_pdf(project_id: int,
    _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.view")), db: AsyncSession = Depends(get_db)):
    try:
        data = await _cmp.project_analytics(db, project_id=project_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    p = data['project']
    meta = [("Projet", f"{p.get('name')} (ID {p.get('id')})"), ("Typologie", str(p.get('typology'))), ("Devise", str(p.get('currency_code'))), ("Date génération", datetime.utcnow().isoformat()+'Z'), ("Source", "ForgeAI Chiffrage")]
    baseline = data.get('baseline') or {}
    current = data.get('current') or {}
    totals = [f"Baseline: {baseline.get('label') or baseline.get('version_number') or 'N/A'} | {baseline.get('total_excl_inflation')}", f"Courante: {current.get('label') or current.get('version_number') or 'N/A'} | {current.get('total_excl_inflation')}", f"Ecart: {((data.get('baseline_vs_current') or {}).get('total') or {}).get('delta_amount')} ({((data.get('baseline_vs_current') or {}).get('total') or {}).get('delta_percent')}%)"]
    phases = [f"{r.get('phase')}: {r.get('amount')} ({r.get('share_percent')}%)" for r in (data.get('by_phase_option') or [])] or ["Aucune donnée"]
    areas = [f"{r.get('area_code')}: {r.get('amount')} ({r.get('share_percent')}%)" for r in (data.get('by_area') or [])] or ["Aucune donnée"]
    alerts = [f"[{a.get('severity')}] {a.get('message')}" for a in (data.get('alerts') or [])] or ["Aucune alerte"]
    pdf = exp_svc.build_simple_pdf("Synthèse Chiffrage - Projet", meta, [("Totaux / Baseline", totals), ("Phases / options", phases), ("Répartition par Area", areas), ("Alertes", alerts)])
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename=chiffrage-projet-{project_id}-synthese.pdf"})


@router.get("/projects/{project_id}/comparison/versions/export.csv")
async def export_compare_versions_csv(project_id: int, reference_version_id: int | None = None, current_version_id: int | None = None, level: int = Query(default=2, ge=1, le=4),
    _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.compare")), db: AsyncSession = Depends(get_db)):
    try:
        data = await _cmp.compare_versions(db, project_id=project_id, reference_version_id=reference_version_id, current_version_id=current_version_id, level=level)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    buf = io.StringIO(); w = csv.writer(buf, delimiter=';')
    w.writerow(["project_id","level","row_type","area_code","element_code","subelement_code","label","reference_amount","current_amount","delta_amount","delta_percent","severity"])
    for r in data.get('rows', []):
        w.writerow([project_id, level, r.get('row_type'), r.get('area_code'), r.get('element_code'), r.get('subelement_code'), r.get('label'), r.get('reference_amount'), r.get('current_amount'), r.get('delta_amount'), r.get('delta_percent'), r.get('severity')])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename=chiffrage-comparaison-versions-{project_id}.csv"})


@router.get("/versions/{version_id}/compare-standard/{standard_id}/export.csv")
async def export_compare_standard_csv(version_id: int, standard_id: int, level: int = Query(default=2, ge=1, le=4),
    _: object = Depends(require_module_enabled("quoting")), __: object = Depends(require_permission("chiffrage.compare")), db: AsyncSession = Depends(get_db)):
    from app.services import chiffrage_standards as std_svc
    try:
        data = await std_svc.compare_version_to_standard(db, version_id=version_id, standard_id=standard_id, level=level)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    buf = io.StringIO(); w = csv.writer(buf, delimiter=';')
    w.writerow(["version_id","standard_id","level","row_type","area_code","element_code","subelement_code","label","reference_amount","current_amount","delta_amount","delta_percent","severity"])
    for r in data.get('rows', []):
        w.writerow([version_id, standard_id, level, r.get('row_type'), r.get('area_code'), r.get('element_code'), r.get('subelement_code'), r.get('label'), r.get('reference_amount'), r.get('current_amount'), r.get('delta_amount'), r.get('delta_percent'), r.get('severity')])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f"attachment; filename=chiffrage-comparaison-standard-v{version_id}-s{standard_id}.csv"})


# ----------------------------
# Standard article costs (Article Cost tab)
# ----------------------------

@router.get("/standard-article-costs", response_model=StandardArticleCostListResponse)
async def list_standard_article_costs(
    q: str | None = None,
    category: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_standard_article_costs(db, q=q, category=category, page=page, page_size=page_size)
    return StandardArticleCostListResponse(
        items=[StandardArticleCostResponse.model_validate(x) for x in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/standard-article-costs/import/preview", response_model=StandardArticleCostImportPreviewResponse)
async def preview_import_standard_article_costs(
    file: UploadFile = File(...),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide")
    return await svc.preview_import_standard_article_costs(db, file_bytes=content, source_file=file.filename or "article_costs.xlsx")


@router.post("/standard-article-costs/import/apply")
async def apply_import_standard_article_costs(
    file: UploadFile = File(...),
    _: object = Depends(require_module_enabled("quoting")),
    current_user=Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide")
    return await svc.apply_import_standard_article_costs(db, file_bytes=content, source_file=file.filename or "article_costs.xlsx", actor_user_id=current_user.id)


# ----------------------------
# Catalogue articles (base article)
# ----------------------------

@router.get("/catalogue-articles", response_model=CatalogueArticleListResponse)
async def list_catalogue_articles(
    q: str | None = None,
    category: str | None = None,
    territory: str | None = None,
    supplier: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    items, total = await svc.list_catalogue_articles(
        db, q=q, category=category, territory=territory, supplier=supplier, page=page, page_size=page_size
    )
    return CatalogueArticleListResponse(
        items=[CatalogueArticleResponse.model_validate(x) for x in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/catalogue-articles/import/preview", response_model=CatalogueArticleImportPreviewResponse)
async def preview_import_catalogue_articles(
    file: UploadFile = File(...),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide")
    return await svc.preview_import_catalogue_articles(db, file_bytes=content, source_file=file.filename or "catalogue.xlsx")


@router.post("/catalogue-articles/import/apply")
async def apply_import_catalogue_articles(
    file: UploadFile = File(...),
    _: object = Depends(require_module_enabled("quoting")),
    current_user=Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide")
    return await svc.apply_import_catalogue_articles(db, file_bytes=content, source_file=file.filename or "catalogue.xlsx", actor_user_id=current_user.id)



@router.get("/ratios")
async def list_ratios(
    q: str | None = Query(default=None),
    group_code: str | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    return await svc.list_ratios(db, q=q, group_code=group_code, limit=limit, offset=offset)


@router.post("/ratios/import/preview")
async def preview_import_ratios(
    file: UploadFile = File(...),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide")
    return await svc.preview_import_ratios(db, file_bytes=content, source_file=file.filename or "ratios.xlsx")


@router.post("/ratios/import/apply")
async def apply_import_ratios(
    file: UploadFile = File(...),
    _: object = Depends(require_module_enabled("quoting")),
    current_user=Depends(require_permission("chiffrage.import")),
    db: AsyncSession = Depends(get_db),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide")
    return await svc.apply_import_ratios(db, file_bytes=content, source_file=file.filename or "ratios.xlsx", actor_user_id=current_user.id)


@router.get("/unit-conversions", response_model=list[ArticleUnitConversionResponse])
async def list_article_unit_conversions(
    q: str | None = Query(default=None),
    active_only: bool = Query(default=False),
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = await svc.list_article_unit_conversions(db, q=q, active_only=active_only)
    return rows


@router.post("/unit-conversions", response_model=ArticleUnitConversionResponse)
async def create_article_unit_conversion(
    payload: ArticleUnitConversionCreate,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.update")),
    db: AsyncSession = Depends(get_db),
):
    row = await svc.create_article_unit_conversion(db, payload=payload.model_dump())
    return row


@router.put("/unit-conversions/{conv_id}", response_model=ArticleUnitConversionResponse)
async def update_article_unit_conversion(
    conv_id: int,
    payload: ArticleUnitConversionUpdate,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.update")),
    db: AsyncSession = Depends(get_db),
):
    row = await svc.update_article_unit_conversion(db, conv_id=conv_id, payload=payload.model_dump(exclude_unset=True))
    if not row:
        raise HTTPException(status_code=404, detail="Conversion introuvable")
    return row


@router.delete("/unit-conversions/{conv_id}")
async def delete_article_unit_conversion(
    conv_id: int,
    _: object = Depends(require_module_enabled("quoting")),
    __: object = Depends(require_permission("chiffrage.project.update")),
    db: AsyncSession = Depends(get_db),
):
    ok = await svc.delete_article_unit_conversion(db, conv_id=conv_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversion introuvable")
    return {"ok": True}
