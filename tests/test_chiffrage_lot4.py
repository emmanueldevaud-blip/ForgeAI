from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models.chiffrage import (
    ChiffrageBudget, ChiffrageImportBatch, ChiffrageImportStagedRow,
    ChiffrageLine, ChiffrageNomenclatureNode, ChiffrageProject, ChiffrageVersion,
)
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
    role = Role(code=f"role_l4_{user.id}", name=f"Role l4 {user.id}", is_active=True)
    db_session.add(role); await db_session.commit(); await db_session.refresh(role)
    for code in codes:
        perm = (await db_session.execute(select(PermissionModel).where(PermissionModel.code == code))).scalar_one()
        await rbac.assign_permission_to_role(role.id, perm.id)
    await rbac.assign_role_to_user(user.id, role.id)
    await db_session.commit()


async def _seed_min_nom(db_session):
    # minimal nomenclature to test mapping
    nodes = [
        ChiffrageNomenclatureNode(level=2, code="60", full_code="AR:60", label_fr="60-Salle du Royaume", typology_scope="SALLE_DE_CULTE", is_active_for_creation=True, sort_order=10, source="excel_data"),
        ChiffrageNomenclatureNode(level=2, code="10", full_code="AR:10", label_fr="10-Frais de mise en oeuvre", typology_scope="COMMON", is_active_for_creation=True, sort_order=20, source="excel_data"),
        ChiffrageNomenclatureNode(level=3, code="A", full_code="EL:A", label_fr="A-Infrastructure", typology_scope="COMMON", is_active_for_creation=True, sort_order=10, source="excel_data"),
        ChiffrageNomenclatureNode(level=3, code="S1", full_code="EL:S1", label_fr="S1-Etudes et frais de chantier", typology_scope="COMMON", is_active_for_creation=True, sort_order=20, source="excel_data"),
    ]
    db_session.add_all(nodes); await db_session.flush()
    by = {n.full_code: n for n in nodes}
    subs = [
        ChiffrageNomenclatureNode(parent_id=by["EL:A"].id, level=4, code="1010", full_code="SE:A:1010", label_fr="1010-Fondations standard", typology_scope="COMMON", is_active_for_creation=True, sort_order=10, source="excel_data"),
        ChiffrageNomenclatureNode(parent_id=by["EL:S1"].id, level=4, code="110", full_code="SE:S1:110", label_fr="110-Ingénierie et contrôle qualité", typology_scope="COMMON", is_active_for_creation=True, sort_order=20, source="excel_data"),
    ]
    db_session.add_all(subs); await db_session.commit()


async def _make_project_budget(db_session):
    p = ChiffrageProject(name="Projet Lot4", typology="SALLE_DE_CULTE", status="active", currency_code="EUR")
    db_session.add(p); await db_session.flush()
    b = ChiffrageBudget(project_id=p.id, name="Budget APS", phase="APS", status="active")
    db_session.add(b); await db_session.commit(); await db_session.refresh(p); await db_session.refresh(b)
    return p, b


@pytest.mark.asyncio
async def test_materialize_real_xlsx_creates_lines_and_aggregates(client, db_session, admin_headers):
    if not REAL_XLSX.exists():
        pytest.skip("Fixture Excel réelle absente")
    await _set_module_active(db_session, "quoting", True)
    await _seed_min_nom(db_session)
    p, b = await _make_project_budget(db_session)
    p_id, b_id = p.id, b.id
    content = REAL_XLSX.read_bytes()
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p_id}&budget_id={b_id}", files={"file": (REAL_XLSX.name, content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    assert r.status_code == 201, r.text
    batch = r.json()
    # Real file may contain a few unresolved formulas -> blocking (correct). Resolve them explicitly in staging for test materialization.
    if batch["rows_blocking"] > 0:
        rows = (await db_session.execute(select(ChiffrageImportStagedRow).where(ChiffrageImportStagedRow.batch_id == batch["id"], ChiffrageImportStagedRow.is_blocking.is_(True)))).scalars().all()
        for row in rows:
            # keep trace but mark as explicitly accepted for test (simulates user resolution)
            row.is_blocking = False
            row.anomaly_codes = (row.anomaly_codes or []) + ["ACCEPTED_FOR_TEST"]
        batch_db = (await db_session.execute(select(ChiffrageImportBatch).where(ChiffrageImportBatch.id == batch["id"]))).scalar_one()
        batch_db.rows_blocking = 0
        await db_session.commit()
    r = await client.post(f"/chiffrage/imports/{batch['id']}/validate", headers=admin_headers)
    assert r.status_code == 200, r.text
    v = r.json()
    version_id = v["version_id"]

    # lines exist
    lines_res = await client.get(f"/chiffrage/versions/{version_id}/lines?limit=5000", headers=admin_headers)
    assert lines_res.status_code == 200
    lines = lines_res.json()["items"]
    assert len(lines) > 0
    levels = {l["level"] for l in lines}
    assert 5 in levels
    assert 1 in levels  # total aggregate
    assert 2 in levels or 3 in levels or 4 in levels

    l5 = [l for l in lines if l["level"] == 5]
    agg = [l for l in lines if l["level"] < 5]
    assert len(l5) > 0
    assert len(agg) > 0

    # totals on version updated
    ver_res = await client.get(f"/chiffrage/versions/{version_id}", headers=admin_headers)
    assert ver_res.status_code == 200
    ver = ver_res.json()
    assert ver["total_excl_inflation"] is not None
    # baseline unchanged
    assert ver["is_baseline"] is False
    assert ver["status"] == "draft"

    # source values preserved
    sample = next((l for l in l5 if l["source_row_number"] is not None), None)
    assert sample is not None
    # at least one source field or amount present
    assert sample["source_amount_excl_inflation"] is not None or sample["amount_excl_inflation"] is not None

    # no duplicate materialization (idempotent)
    r2 = await client.post(f"/chiffrage/imports/{batch['id']}/materialize", headers=admin_headers)
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["created"] is False
    lines_res2 = await client.get(f"/chiffrage/versions/{version_id}/lines?limit=5000", headers=admin_headers)
    assert len(lines_res2.json()["items"]) == len(lines)

    # second validation does not duplicate
    r3 = await client.post(f"/chiffrage/imports/{batch['id']}/validate", headers=admin_headers)
    assert r3.status_code == 200
    lines_res3 = await client.get(f"/chiffrage/versions/{version_id}/lines?limit=5000", headers=admin_headers)
    assert len(lines_res3.json()["items"]) == len(lines)


@pytest.mark.asyncio
async def test_materialize_unknown_codes_kept_as_anomaly(client, db_session, admin_headers):
    if not REAL_XLSX.exists():
        pytest.skip("Fixture Excel réelle absente")
    await _set_module_active(db_session, "quoting", True)
    # no nomenclature seeded -> unknown codes expected
    p, b = await _make_project_budget(db_session)
    p_id, b_id = p.id, b.id
    content = REAL_XLSX.read_bytes()
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p_id}&budget_id={b_id}", files={"file": (REAL_XLSX.name, content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    assert r.status_code == 201
    batch = r.json()
    if batch["rows_blocking"] > 0:
        rows = (await db_session.execute(select(ChiffrageImportStagedRow).where(ChiffrageImportStagedRow.batch_id == batch["id"], ChiffrageImportStagedRow.is_blocking.is_(True)))).scalars().all()
        for row in rows:
            row.is_blocking = False
            row.anomaly_codes = (row.anomaly_codes or []) + ["ACCEPTED_FOR_TEST"]
        batch_db = (await db_session.execute(select(ChiffrageImportBatch).where(ChiffrageImportBatch.id == batch["id"]))).scalar_one()
        batch_db.rows_blocking = 0
        await db_session.commit()
    r = await client.post(f"/chiffrage/imports/{batch['id']}/validate", headers=admin_headers)
    assert r.status_code == 200
    version_id = r.json()["version_id"]
    lines_res = await client.get(f"/chiffrage/versions/{version_id}/lines?level=5&limit=5000", headers=admin_headers)
    l5 = lines_res.json()["items"]
    assert len(l5) > 0
    # unknown codes flagged but line preserved
    flagged = [l for l in l5 if l.get("anomaly_flags")]
    assert len(flagged) > 0
    # original codes preserved
    assert any(l.get("area_code") for l in l5)


@pytest.mark.asyncio
async def test_lines_permissions_and_isolation(client, db_session, auth_headers, auth_user, admin_headers):
    if not REAL_XLSX.exists():
        pytest.skip("Fixture Excel réelle absente")
    await _set_module_active(db_session, "quoting", True)
    p, b = await _make_project_budget(db_session)
    p_id, b_id = p.id, b.id
    content = REAL_XLSX.read_bytes()
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p_id}&budget_id={b_id}", files={"file": (REAL_XLSX.name, content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    batch = r.json()
    if batch["rows_blocking"] > 0:
        rows = (await db_session.execute(select(ChiffrageImportStagedRow).where(ChiffrageImportStagedRow.batch_id == batch["id"], ChiffrageImportStagedRow.is_blocking.is_(True)))).scalars().all()
        for row in rows:
            row.is_blocking = False
            row.anomaly_codes = (row.anomaly_codes or []) + ["ACCEPTED_FOR_TEST"]
        batch_db = (await db_session.execute(select(ChiffrageImportBatch).where(ChiffrageImportBatch.id == batch["id"]))).scalar_one()
        batch_db.rows_blocking = 0
        await db_session.commit()
    r = await client.post(f"/chiffrage/imports/{batch['id']}/validate", headers=admin_headers)
    version_id = r.json()["version_id"]

    # no permission
    r = await client.get(f"/chiffrage/versions/{version_id}/lines", headers=auth_headers)
    assert r.status_code == 403

    await _grant(db_session, auth_user, ["chiffrage.view"])
    db_session.expire_all()
    r = await client.get(f"/chiffrage/versions/{version_id}/lines", headers=auth_headers)
    assert r.status_code == 200

    # isolation by project on imports
    p2 = ChiffrageProject(name="Autre", typology="LOGEMENT", status="active", currency_code="EUR")
    db_session.add(p2); await db_session.flush()
    b2 = ChiffrageBudget(project_id=p2.id, name="B2", status="active")
    db_session.add(b2); await db_session.flush()
    b2_id = b2.id
    await db_session.commit()
    r = await client.post(f"/chiffrage/imports/analyze?project_id={p_id}&budget_id={b2_id}", files={"file": (REAL_XLSX.name, content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}, headers=admin_headers)
    assert r.status_code == 404
