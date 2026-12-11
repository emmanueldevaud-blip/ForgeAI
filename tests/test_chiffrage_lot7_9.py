import pytest
from decimal import Decimal
from sqlalchemy import select

from app.models.chiffrage import (
    ChiffrageBudget, ChiffrageImportBatch, ChiffrageImportStagedRow,
    ChiffrageLine, ChiffrageProject, ChiffrageProjectHousing,
    ChiffrageRatioReference, ChiffrageVersion,
)
from app.models.module import Module, ModuleStatus
from app.models.rbac import PermissionModel, Role
from app.services.rbac import RBACService


async def _set_module_active(db_session, code="quoting", active=True):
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
    role = Role(code=f"role_l79_{user.id}_{abs(hash(tuple(sorted(codes)))) % 100000}", name="Role l79", is_active=True)
    db_session.add(role); await db_session.commit(); await db_session.refresh(role)
    for code in codes:
        perm = (await db_session.execute(select(PermissionModel).where(PermissionModel.code == code))).scalar_one_or_none()
        if perm is None:
            perm = PermissionModel(code=code, name=code, module='chiffrage')
            db_session.add(perm); await db_session.commit(); await db_session.refresh(perm)
        await rbac.assign_permission_to_role(role.id, perm.id)
    await rbac.assign_role_to_user(user.id, role.id)
    await db_session.commit()


async def _mk_project_version(db_session):
    p = ChiffrageProject(name="P analytics", typology="LOGEMENT", status="active", currency_code="EUR", building_area_m2=Decimal("100"))
    db_session.add(p); await db_session.flush()
    db_session.add(ChiffrageProjectHousing(project_id=p.id, housing_units_count=2, total_habitable_area_m2=Decimal("80")))
    b = ChiffrageBudget(project_id=p.id, name="B1", status="active")
    db_session.add(b); await db_session.flush()
    v = ChiffrageVersion(budget_id=b.id, project_id=p.id, version_number=1, label="V1", source_type="manual", status="validated", is_baseline=True, currency_code="EUR", total_excl_inflation=Decimal("1000"), total_inflation=Decimal("0"), total_incl_inflation=Decimal("1000"))
    db_session.add(v); await db_session.flush()
    db_session.add(ChiffrageLine(version_id=v.id, budget_id=b.id, project_id=p.id, level=1, sort_order=-1, label="TOTAL", is_computed=True, amount_excl_inflation=Decimal("1000")))
    db_session.add(ChiffrageLine(version_id=v.id, budget_id=b.id, project_id=p.id, level=5, sort_order=1, area_code="30", element_code="A", subelement_code="1010", ratio_code="A1010-001", label="Fondations", quantity=Decimal("10"), unit_code="m2", unit_cost=Decimal("100"), amount_excl_inflation=Decimal("1000"), is_computed=False))
    await db_session.commit(); await db_session.refresh(v); await db_session.refresh(p)
    return p, b, v


@pytest.mark.asyncio
async def test_correction_audit_created_on_resolve(client, db_session, admin_headers, auth_headers, auth_user):
    await _set_module_active(db_session, "quoting", True)
    await _grant(db_session, auth_user, ["chiffrage.import", "chiffrage.view"])
    db_session.expire_all()
    p = ChiffrageProject(name="P import", typology="LOGEMENT", status="active", currency_code="EUR")
    db_session.add(p); await db_session.flush()
    b = ChiffrageBudget(project_id=p.id, name="B", status="active")
    db_session.add(b); await db_session.flush()
    batch = ChiffrageImportBatch(reference="IMP-TEST-001", project_id=p.id, budget_id=b.id, file_name="test.xlsx", file_storage_path="uploads/test.xlsx", file_hash_sha256="h1", status="analyzed", rows_total=1, rows_level5=1, rows_importable=0, rows_warning=0, rows_blocking=1)
    db_session.add(batch); await db_session.flush()
    row = ChiffrageImportStagedRow(batch_id=batch.id, row_number=1, level=5, label_raw="L1", quantity_raw="1", unit_raw="m2", unit_cost_raw="10", computed_value_in_file="10", imported_value=None, resolution_status="unresolved_formula", anomaly_codes=["MISSING_VALUE"], anomaly_messages=["Valeur manquante"], is_blocking=True)
    db_session.add(row); await db_session.commit(); await db_session.refresh(batch); await db_session.refresh(row)

    r = await client.post(f"/chiffrage/imports/{batch.id}/rows/{row.id}/resolve", json={"imported_value": "12.5", "note": "correction test"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_blocking"] is False
    assert body["audit_id"] is not None

    r = await client.get(f"/chiffrage/imports/{batch.id}/corrections", headers=auth_headers)
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["original_value"] in (None, "10")
    assert items[0]["corrected_value"] == "12.5"
    assert items[0]["reason"] == "correction test"
    assert items[0]["source_row_number"] == 1


@pytest.mark.asyncio
async def test_reference_match_workflow(client, db_session, admin_headers, auth_headers, auth_user):
    await _set_module_active(db_session, "quoting", True)
    await _grant(db_session, auth_user, ["chiffrage.view", "chiffrage.referential.manage"])
    db_session.expire_all()
    p, b, v = await _mk_project_version(db_session)
    ref = ChiffrageRatioReference(source_name="test", code="A1010-001", label="Fondations", unit_code="m2", value=Decimal("95.00"), currency_code="EUR")
    db_session.add(ref); await db_session.commit(); await db_session.refresh(ref)
    # get line id
    line_id = (await db_session.execute(select(ChiffrageLine.id).where(ChiffrageLine.version_id == v.id, ChiffrageLine.level == 5))).scalar_one()

    r = await client.get(f"/chiffrage/versions/{v.id}/reference-matches/suggest", headers=auth_headers)
    assert r.status_code == 200, r.text
    sugg = r.json()
    assert sugg["total_proposals"] >= 1

    r = await client.post(f"/chiffrage/versions/{v.id}/reference-matches", json={"line_id": line_id, "ref_type": "ratio", "ref_id": ref.id, "note": "proposition test"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    match_id = r.json()["id"]

    r = await client.post(f"/chiffrage/reference-matches/{match_id}/confirm", json={"note": "ok"}, headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "confirmed"

    r = await client.post(f"/chiffrage/reference-matches/{match_id}/revert", json={"note": "annulation"}, headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "reverted"

    r = await client.get(f"/chiffrage/versions/{v.id}/reference-matches", headers=auth_headers)
    assert r.status_code == 200
    assert any(m["status"] == "reverted" for m in r.json()["items"])


@pytest.mark.asyncio
async def test_project_pdf_export(client, db_session, admin_headers, auth_headers, auth_user):
    await _set_module_active(db_session, "quoting", True)
    await _grant(db_session, auth_user, ["chiffrage.view"])
    db_session.expire_all()
    p, b, v = await _mk_project_version(db_session)

    r = await client.get(f"/chiffrage/projects/{p.id}/export.pdf", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content[:4] == b"%PDF"
