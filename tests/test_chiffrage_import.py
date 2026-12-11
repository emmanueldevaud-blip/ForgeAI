import io
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models.chiffrage import ChiffrageBudget, ChiffrageImportBatch, ChiffrageImportStagedRow, ChiffrageProject, ChiffrageVersion
from app.models.module import Module, ModuleStatus
from app.models.rbac import PermissionModel, Role
from app.services.rbac import RBACService

REAL_XLSX = Path(r"C:\Users\e.devaud\AppData\Roaming\orca\agent-session-attachments\6a663d26-b01c-40d5-99f8-917043624e1f\FRA10143-COST_PLAN.xlsx")


async def _set_module_active(db_session, code: str = "quoting", active: bool = True):
    res = await db_session.execute(select(Module).where(Module.code == code))
    mod = res.scalar_one_or_none()
    if mod is None:
        mod = Module(code=code, name="Chiffrage", status=ModuleStatus.ACTIVE if active else ModuleStatus.INACTIVE)
        db_session.add(mod)
    else:
        mod.status = ModuleStatus.ACTIVE if active else ModuleStatus.INACTIVE
    await db_session.commit()


async def _grant(db_session, user, codes):
    rbac = RBACService(db_session)
    role = Role(code=f"role_imp_{user.id}", name=f"Role imp {user.id}", is_active=True)
    db_session.add(role); await db_session.commit(); await db_session.refresh(role)
    for code in codes:
        perm = (await db_session.execute(select(PermissionModel).where(PermissionModel.code == code))).scalar_one()
        await rbac.assign_permission_to_role(role.id, perm.id)
    await rbac.assign_role_to_user(user.id, role.id)
    await db_session.commit()


async def _make_project_budget(db_session):
    p = ChiffrageProject(name="Projet Import", typology="SALLE_DE_CULTE", status="active", currency_code="EUR")
    db_session.add(p); await db_session.flush()
    b = ChiffrageBudget(project_id=p.id, name="Budget APS", phase="APS", status="active")
    db_session.add(b); await db_session.commit(); await db_session.refresh(p); await db_session.refresh(b)
    return p, b


def _xlsx_bytes_minimal(with_tab=True, with_formula_cache=True):
    from openpyxl import Workbook
    wb = Workbook()
    # remove default
    ws = wb.active
    ws.title = "Budget Details" if with_tab else "Autre"
    headers = ["Lvl.", "Ar.", "El.", "Se.", "Code ratio", "Description de l'article", "Option", "Quantité", "UdM base", "Coût unitaire", "Total sans inflation", "Inflation", "Total avec inflation"]
    ws.append(headers)
    # L1
    ws.append([1, None, None, None, None, "Total", "Sans Option", None, None, None, 1000, 100, 1100])
    # L2
    ws.append([2, "60-Salle du Royaume", None, None, None, "Salle du Royaume", "Sans Option", None, None, None, 1000, 100, 1100])
    # L5 line
    if with_formula_cache:
        ws.append([5, "60-Salle du Royaume", "G", "1010", "S1010-001", "Poste test", "Sans Option", 2, "m2", 50, 100, 10, 110])
    else:
        # formula with no cached value - simulate by writing formula string in quantity cell
        ws.append([5, "60-Salle du Royaume", "G", "1010", "S1010-002", "Poste formule", "Sans Option", "=1+1", "m2", 50, 100, 10, 110])
    bio = io.BytesIO(); wb.save(bio); return bio.getvalue()


@pytest.mark.asyncio
async def test_import_analyze_valid_and_staging(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p, b = await _make_project_budget(db_session)
    content = _xlsx_bytes_minimal(with_tab=True, with_formula_cache=True)
    files = {"file": ("budget.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p.id}&budget_id={b.id}", files=files, headers=admin_headers)
    assert r.status_code == 201, r.text
    batch = r.json()
    assert batch["source_sheet"] == "Budget Details"
    assert batch["rows_total"] >= 3
    assert batch["rows_level5"] == 1
    assert batch["status"] == "analyzed"
    # no business write before validation
    versions = (await db_session.execute(select(func.count()).select_from(ChiffrageVersion))).scalar_one()
    assert versions == 0
    # staged rows exist
    rows = (await db_session.execute(select(func.count()).select_from(ChiffrageImportStagedRow).where(ChiffrageImportStagedRow.batch_id == batch["id"]))).scalar_one()
    assert rows >= 3
    # source file conserved
    stored = Path(batch["file_hash_sha256"])  # not path; check DB
    db_batch = (await db_session.execute(select(ChiffrageImportBatch).where(ChiffrageImportBatch.id == batch["id"]))).scalar_one()
    assert Path(db_batch.file_storage_path).exists()


@pytest.mark.asyncio
async def test_import_invalid_format_and_missing_sheet(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p, b = await _make_project_budget(db_session)
    # wrong format
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p.id}&budget_id={b.id}", files={"file": ("bad.txt", b"abc", "text/plain")}, headers=admin_headers)
    assert r.status_code == 400
    # missing target sheet
    content = _xlsx_bytes_minimal(with_tab=False)
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p.id}&budget_id={b.id}", files={"file": ("bad.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    assert r.status_code == 400
    assert "Budget Details" in r.json()["detail"] or "Tab_Chiffrage" in r.json()["detail"]


@pytest.mark.asyncio
async def test_import_formula_no_cached_value_is_blocking_and_not_zero(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p, b = await _make_project_budget(db_session)
    content = _xlsx_bytes_minimal(with_tab=True, with_formula_cache=False)
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p.id}&budget_id={b.id}", files={"file": ("formula.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    assert r.status_code == 201
    batch = r.json()
    # unresolved formula counted
    assert batch["rows_unresolved_formula"] >= 1
    assert batch["rows_blocking"] >= 1
    # check staged row value is not zero
    rows_res = await client.get(f"/chiffrage/imports/{batch['id']}/rows?level=5", headers=admin_headers)
    assert rows_res.status_code == 200
    rows = rows_res.json()["items"]
    formula_rows = [row for row in rows if row["formula_origin"]]
    assert formula_rows
    for row in formula_rows:
        assert row["imported_value"] is None
        assert row["resolution_status"] == "unresolved_formula"


@pytest.mark.asyncio
async def test_import_validate_refuses_blocking_anomalies(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p, b = await _make_project_budget(db_session)
    content = _xlsx_bytes_minimal(with_tab=True, with_formula_cache=False)
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p.id}&budget_id={b.id}", files={"file": ("formula.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    batch = r.json()
    assert batch["rows_blocking"] >= 1
    r = await client.post(f"/chiffrage/imports/{batch['id']}/validate", headers=admin_headers)
    assert r.status_code == 400
    versions = (await db_session.execute(select(func.count()).select_from(ChiffrageVersion))).scalar_one()
    assert versions == 0


@pytest.mark.asyncio
async def test_import_validate_creates_version_and_blocks_double_validation(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p, b = await _make_project_budget(db_session)
    content = _xlsx_bytes_minimal(with_tab=True, with_formula_cache=True)
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p.id}&budget_id={b.id}", files={"file": ("ok.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    batch = r.json()
    r = await client.post(f"/chiffrage/imports/{batch['id']}/validate", headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["version_number"] == 1
    # version exists and is linked to project/budget/batch
    versions = (await db_session.execute(select(ChiffrageVersion).where(ChiffrageVersion.budget_id == b.id))).scalars().all()
    assert len(versions) == 1
    assert versions[0].project_id == p.id
    assert versions[0].budget_id == b.id
    assert versions[0].import_batch_id == batch["id"]
    assert versions[0].is_baseline is False
    assert versions[0].source_type == "excel_import"
    # double validation
    r2 = await client.post(f"/chiffrage/imports/{batch['id']}/validate", headers=admin_headers)
    assert r2.status_code in (200, 400)  # idempotent or explicit refusal
    versions2 = (await db_session.execute(select(ChiffrageVersion).where(ChiffrageVersion.budget_id == b.id))).scalars().all()
    assert len(versions2) == 1


@pytest.mark.asyncio
async def test_import_permissions_and_project_isolation(client, db_session, auth_headers, auth_user, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p, b = await _make_project_budget(db_session)
    content = _xlsx_bytes_minimal()
    # no permission
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p.id}&budget_id={b.id}", files={"file": ("ok.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=auth_headers)
    assert r.status_code == 403
    # grant import
    await _grant(db_session, auth_user, ["chiffrage.import", "chiffrage.view"])
    p_id, b_id = p.id, b.id
    db_session.expire_all()
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p_id}&budget_id={b_id}", files={"file": ("ok.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=auth_headers)
    assert r.status_code == 201, r.text
    # isolation: budget of another project
    p2 = ChiffrageProject(name="Autre", typology="LOGEMENT", status="active", currency_code="EUR")
    db_session.add(p2); await db_session.flush()
    b2 = ChiffrageBudget(project_id=p2.id, name="B2", status="active")
    db_session.add(b2); await db_session.commit()
    p2_id, b2_id = p2.id, b2.id
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p_id}&budget_id={b2_id}", files={"file": ("ok.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_import_real_xlsx_fixture_if_present(client, db_session, admin_headers):
    if not REAL_XLSX.exists():
        pytest.skip("Fixture Excel réelle absente")
    await _set_module_active(db_session, "quoting", True)
    p, b = await _make_project_budget(db_session)
    content = REAL_XLSX.read_bytes()
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p.id}&budget_id={b.id}", files={"file": (REAL_XLSX.name, content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    assert r.status_code == 201, r.text
    batch = r.json()
    assert batch["source_sheet"] in ("Budget Details", "Budget details")
    assert batch["rows_total"] > 0
    assert batch["rows_level5"] > 0
