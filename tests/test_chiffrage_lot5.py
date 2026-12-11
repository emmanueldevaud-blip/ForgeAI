import pytest
from decimal import Decimal
from sqlalchemy import select

from app.models.chiffrage import (
    ChiffrageBudget, ChiffrageLine, ChiffrageProject, ChiffrageProjectHousing,
    ChiffrageProjectWorship, ChiffrageVersion,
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
    role = Role(code=f"role_cmp_{user.id}_{len(codes)}", name=f"Role cmp {user.id}", is_active=True)
    db_session.add(role); await db_session.commit(); await db_session.refresh(role)
    for code in codes:
        perm = (await db_session.execute(select(PermissionModel).where(PermissionModel.code == code))).scalar_one()
        await rbac.assign_permission_to_role(role.id, perm.id)
    await rbac.assign_role_to_user(user.id, role.id)
    await db_session.commit()


async def _mk_project(db_session, *, name, typology, building_area=None, floor_area=None, habitable=None, units=None, seats=None):
    p = ChiffrageProject(name=name, typology=typology, status="active", currency_code="EUR", building_area_m2=building_area, floor_area_m2=floor_area)
    db_session.add(p); await db_session.flush()
    if typology == "LOGEMENT":
        db_session.add(ChiffrageProjectHousing(project_id=p.id, housing_units_count=units, total_habitable_area_m2=habitable))
    if typology == "SALLE_DE_CULTE":
        db_session.add(ChiffrageProjectWorship(project_id=p.id, seating_capacity=seats))
    await db_session.commit(); await db_session.refresh(p)
    return p


async def _mk_version(db_session, project, *, number, total=1000, status="draft", baseline=False, currency="EUR"):
    b = ChiffrageBudget(project_id=project.id, name=f"Budget {project.id}", status="active")
    db_session.add(b); await db_session.flush()
    v = ChiffrageVersion(budget_id=b.id, project_id=project.id, version_number=number, label=f"V{number}", source_type="manual", status=status, is_baseline=baseline, currency_code=currency,
                         total_excl_inflation=Decimal(str(total)), total_inflation=Decimal("0"), total_incl_inflation=Decimal(str(total)))
    db_session.add(v); await db_session.flush()
    # minimal lines: L1 + L2
    db_session.add(ChiffrageLine(version_id=v.id, budget_id=b.id, project_id=project.id, level=1, sort_order=-1, label="TOTAL", is_computed=True,
                                 amount_excl_inflation=Decimal(str(total)), inflation_amount=Decimal("0"), amount_incl_inflation=Decimal(str(total))))
    db_session.add(ChiffrageLine(version_id=v.id, budget_id=b.id, project_id=project.id, level=2, sort_order=1, area_code="60", label="60-Salle du Royaume", is_computed=True,
                                 amount_excl_inflation=Decimal(str(total)), inflation_amount=Decimal("0"), amount_incl_inflation=Decimal(str(total))))
    # L5 detail
    db_session.add(ChiffrageLine(version_id=v.id, budget_id=b.id, project_id=project.id, level=5, sort_order=10, area_code="60", element_code="A", subelement_code="1010",
                                 ratio_code="A1010-001", label="Fondations", option_phase="Sans Option", is_option=False,
                                 quantity=Decimal("10"), unit_code="m2", unit_cost=Decimal("100"), amount_excl_inflation=Decimal(str(total)),
                                 inflation_amount=Decimal("0"), amount_incl_inflation=Decimal(str(total)), is_computed=False, source_row_number=10,
                                 source_quantity="10", source_unit_cost="100", source_amount_excl_inflation=str(total)))
    await db_session.commit(); await db_session.refresh(v)
    return b, v


async def _mk_l5_line(db_session, *, version, budget, project, sort_order=10, area="60", element="A", sub="1010", ratio="A1010-001", label="Fondations", option="Sans Option", qty=10, unit="m2", pu=100, amount=1000, row=10):
    line = ChiffrageLine(version_id=version.id, budget_id=budget.id, project_id=project.id, level=5, sort_order=sort_order,
                         area_code=area, element_code=element, subelement_code=sub, ratio_code=ratio, label=label,
                         option_phase=option, is_option=False,
                         quantity=(Decimal(str(qty)) if qty is not None else None), unit_code=unit,
                         unit_cost=(Decimal(str(pu)) if pu is not None else None),
                         amount_excl_inflation=(Decimal(str(amount)) if amount is not None else None),
                         inflation_amount=Decimal("0"),
                         amount_incl_inflation=(Decimal(str(amount)) if amount is not None else None),
                         is_computed=False, source_row_number=row,
                         source_quantity=(str(qty) if qty is not None else None),
                         source_unit_cost=(str(pu) if pu is not None else None),
                         source_amount_excl_inflation=(str(amount) if amount is not None else None))
    db_session.add(line)
    return line



@pytest.mark.asyncio
async def test_compare_versions_baseline_and_delta(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p = await _mk_project(db_session, name="P1", typology="SALLE_DE_CULTE", building_area=100, seats=50)
    b1, v1 = await _mk_version(db_session, p, number=1, total=1000, status="validated", baseline=True)
    # v2 in same budget context? easier create new budget/version
    b2 = ChiffrageBudget(project_id=p.id, name="Budget 2", status="active")
    db_session.add(b2); await db_session.flush()
    v2 = ChiffrageVersion(budget_id=b2.id, project_id=p.id, version_number=2, label="V2", source_type="manual", status="draft", is_baseline=False, currency_code="EUR",
                          total_excl_inflation=Decimal("1200"), total_inflation=Decimal("0"), total_incl_inflation=Decimal("1200"))
    db_session.add(v2); await db_session.flush()
    db_session.add(ChiffrageLine(version_id=v2.id, budget_id=b2.id, project_id=p.id, level=1, sort_order=-1, label="TOTAL", is_computed=True, amount_excl_inflation=Decimal("1200"), inflation_amount=Decimal("0"), amount_incl_inflation=Decimal("1200")))
    db_session.add(ChiffrageLine(version_id=v2.id, budget_id=b2.id, project_id=p.id, level=2, sort_order=1, area_code="60", label="60-Salle du Royaume", is_computed=True, amount_excl_inflation=Decimal("1100"), inflation_amount=Decimal("0"), amount_incl_inflation=Decimal("1100")))
    db_session.add(ChiffrageLine(version_id=v2.id, budget_id=b2.id, project_id=p.id, level=2, sort_order=2, area_code="10", label="10-Frais", is_computed=True, amount_excl_inflation=Decimal("100"), inflation_amount=Decimal("0"), amount_incl_inflation=Decimal("100"))) # added
    await db_session.commit()

    r = await client.get(f"/chiffrage/projects/{p.id}/comparison/versions?reference_version_id={v1.id}&current_version_id={v2.id}&level=2", headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_comparable"] is True
    assert body["total"]["delta_amount"] == 200.0
    assert body["total"]["delta_percent"] == 20.0
    assert body["total"]["severity"] == "critical"
    rows = body["rows"]
    codes = {(row["area_code"], row["change_type"]) for row in rows}
    assert ("10", "added") in codes
    # unchanged/modified for 60
    row60 = [row for row in rows if row["area_code"] == "60"][0]
    assert row60["delta_amount"] == 100.0


@pytest.mark.asyncio
async def test_compare_projects_same_typology_and_na_indicators(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p1 = await _mk_project(db_session, name="P1", typology="SALLE_DE_CULTE", building_area=100, seats=50)
    p2 = await _mk_project(db_session, name="P2", typology="SALLE_DE_CULTE", building_area=None, seats=None) # missing denominators
    _, v1 = await _mk_version(db_session, p1, number=1, total=1000)
    _, v2 = await _mk_version(db_session, p2, number=1, total=800)

    r = await client.post("/chiffrage/compare/projects", json={"project_ids":[p1.id,p2.id], "version_ids":[v1.id,v2.id], "level":2}, headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_comparable"] is True
    cards = {c["project"]["id"]: c for c in body["cards"]}
    assert cards[p1.id]["indicators"]["cost_per_building_m2"]["available"] is True
    assert cards[p1.id]["indicators"]["cost_per_seat"]["available"] is True
    assert cards[p2.id]["indicators"]["cost_per_building_m2"]["available"] is False
    assert cards[p2.id]["indicators"]["cost_per_building_m2"]["reason"] == "surface bâtiment manquante"
    assert cards[p2.id]["indicators"]["cost_per_seat"]["available"] is False


@pytest.mark.asyncio
async def test_compare_projects_incompatible_typology_and_currency(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p1 = await _mk_project(db_session, name="Logement", typology="LOGEMENT", building_area=100, habitable=80, units=2)
    p2 = await _mk_project(db_session, name="Culte", typology="SALLE_DE_CULTE", building_area=100, seats=50)
    _, v1 = await _mk_version(db_session, p1, number=1, total=1000, currency="EUR")
    _, v2 = await _mk_version(db_session, p2, number=1, total=900, currency="USD")

    r = await client.post("/chiffrage/compare/projects", json={"project_ids":[p1.id,p2.id], "version_ids":[v1.id,v2.id], "level":2}, headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["is_comparable"] is False
    assert "Typologies" in (body["incomparability_reason"] or "")
    assert any("Devises" in w for w in body["warnings"])
    # indicators still exposed per project (no fake 0)
    cards = {c["project"]["id"]: c for c in body["cards"]}
    assert cards[p1.id]["indicators"]["cost_per_housing_unit"]["available"] is True
    assert cards[p2.id]["indicators"]["cost_per_housing_unit"]["available"] is False


@pytest.mark.asyncio
async def test_baseline_requires_validation_and_permissions(client, db_session, auth_headers, auth_user, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p = await _mk_project(db_session, name="P1", typology="SALLE_DE_CULTE")
    _, v = await _mk_version(db_session, p, number=1, total=1000, status="draft", baseline=False)
    v_id = v.id

    # no permission
    r = await client.post(f"/chiffrage/versions/{v_id}/set-baseline", headers=auth_headers)
    assert r.status_code == 403

    # admin but not validated
    r = await client.post(f"/chiffrage/versions/{v_id}/set-baseline", headers=admin_headers)
    assert r.status_code == 400
    assert "validée" in r.json()["detail"]

    # validate then baseline (needs permission)
    await _grant(db_session, auth_user, ["chiffrage.version.validate", "chiffrage.version.baseline", "chiffrage.view"])
    db_session.expire_all()
    r = await client.post(f"/chiffrage/versions/{v_id}/validate-version", headers=auth_headers)
    assert r.status_code == 200
    r = await client.post(f"/chiffrage/versions/{v_id}/set-baseline", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["is_baseline"] is True


@pytest.mark.asyncio
async def test_compare_versions_l5_qty_pu_deltas(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p = await _mk_project(db_session, name="P-L5", typology="SALLE_DE_CULTE")
    b1 = ChiffrageBudget(project_id=p.id, name="B1", status="active")
    b2 = ChiffrageBudget(project_id=p.id, name="B2", status="active")
    db_session.add_all([b1, b2]); await db_session.flush()
    v1 = ChiffrageVersion(budget_id=b1.id, project_id=p.id, version_number=1, label="V1", source_type="manual", status="validated", is_baseline=True, currency_code="EUR", total_excl_inflation=Decimal("1000"), total_inflation=Decimal("0"), total_incl_inflation=Decimal("1000"))
    v2 = ChiffrageVersion(budget_id=b2.id, project_id=p.id, version_number=2, label="V2", source_type="manual", status="draft", is_baseline=False, currency_code="EUR", total_excl_inflation=Decimal("1300"), total_inflation=Decimal("0"), total_incl_inflation=Decimal("1300"))
    db_session.add_all([v1, v2]); await db_session.flush()
    # aggregates minimal
    for v,b,tot in [(v1,b1,1000),(v2,b2,1300)]:
        db_session.add(ChiffrageLine(version_id=v.id, budget_id=b.id, project_id=p.id, level=1, sort_order=-1, label="TOTAL", is_computed=True, amount_excl_inflation=Decimal(str(tot)), inflation_amount=Decimal("0"), amount_incl_inflation=Decimal(str(tot))))
        db_session.add(ChiffrageLine(version_id=v.id, budget_id=b.id, project_id=p.id, level=2, sort_order=1, area_code="60", label="60-Salle du Royaume", is_computed=True, amount_excl_inflation=Decimal(str(tot)), inflation_amount=Decimal("0"), amount_incl_inflation=Decimal(str(tot))))

    # L5 ref
    await _mk_l5_line(db_session, version=v1, budget=b1, project=p, sort_order=1, ratio="R1", label="Qté modifiée", qty=10, unit="m2", pu=50, amount=500, row=1)
    await _mk_l5_line(db_session, version=v1, budget=b1, project=p, sort_order=2, ratio="R2", label="PU modifié", qty=10, unit="m2", pu=20, amount=200, row=2)
    await _mk_l5_line(db_session, version=v1, budget=b1, project=p, sort_order=3, ratio="R3", label="Les deux modifiés", qty=10, unit="m2", pu=10, amount=100, row=3)
    await _mk_l5_line(db_session, version=v1, budget=b1, project=p, sort_order=4, ratio="R4", label="Unités incompatibles", qty=10, unit="m2", pu=10, amount=100, row=4)
    await _mk_l5_line(db_session, version=v1, budget=b1, project=p, sort_order=5, ratio="R5", label="Donnée absente", qty=None, unit="m2", pu=10, amount=100, row=5)
    await _mk_l5_line(db_session, version=v1, budget=b1, project=p, sort_order=6, ratio="R6", label="Supprimée", qty=1, unit="u", pu=100, amount=100, row=6)

    # L5 cur
    await _mk_l5_line(db_session, version=v2, budget=b2, project=p, sort_order=1, ratio="R1", label="Qté modifiée", qty=12, unit="m2", pu=50, amount=600, row=1)
    await _mk_l5_line(db_session, version=v2, budget=b2, project=p, sort_order=2, ratio="R2", label="PU modifié", qty=10, unit="m2", pu=25, amount=250, row=2)
    await _mk_l5_line(db_session, version=v2, budget=b2, project=p, sort_order=3, ratio="R3", label="Les deux modifiés", qty=8, unit="m2", pu=15, amount=120, row=3)
    await _mk_l5_line(db_session, version=v2, budget=b2, project=p, sort_order=4, ratio="R4", label="Unités incompatibles", qty=5, unit="ml", pu=10, amount=50, row=4) # incompatible unit
    await _mk_l5_line(db_session, version=v2, budget=b2, project=p, sort_order=5, ratio="R5", label="Donnée absente", qty=5, unit="m2", pu=None, amount=None, row=5)
    await _mk_l5_line(db_session, version=v2, budget=b2, project=p, sort_order=7, ratio="R7", label="Ajoutée", qty=2, unit="u", pu=30, amount=60, row=7)
    await db_session.commit()

    r = await client.get(f"/chiffrage/projects/{p.id}/comparison/versions?reference_version_id={v1.id}&current_version_id={v2.id}&level=2", headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    l5 = {row["ratio_code"]: row for row in body.get("l5_rows", [])}

    r1 = l5["R1"]
    assert r1["change_type"] == "modified"
    assert r1["quantity_reference"] == 10.0
    assert r1["quantity_current"] == 12.0
    assert r1["quantity_delta"] == 2.0
    assert r1["quantity_delta_percent"] == 20.0
    assert r1["unit_cost_reference"] == 50.0
    assert r1["unit_cost_current"] == 50.0
    assert r1["unit_cost_delta"] == 0.0

    r2 = l5["R2"]
    assert r2["quantity_delta"] == 0.0
    assert r2["unit_cost_delta"] == 5.0
    assert r2["unit_cost_delta_percent"] == 25.0

    r3 = l5["R3"]
    assert r3["quantity_delta"] == -2.0
    assert r3["unit_cost_delta"] == 5.0

    r4 = l5["R4"]
    assert r4["quantity_comparable"] is False
    assert r4["unit_cost_comparable"] is False
    assert r4["quantity_delta"] is None
    assert r4["unit_cost_delta"] is None
    assert "incompatible" in (r4["incomparability_reason"] or "").lower()

    r5 = l5["R5"]
    # missing data => no invented delta
    assert r5["quantity_reference"] is None
    assert r5["quantity_current"] == 5.0
    assert r5["quantity_delta"] is None
    assert r5["unit_cost_reference"] == 10.0
    assert r5["unit_cost_current"] is None
    assert r5["unit_cost_delta"] is None

    assert l5["R6"]["change_type"] == "removed"
    assert l5["R7"]["change_type"] == "added"
    assert l5["R7"]["quantity_current"] == 2.0
    assert l5["R7"]["quantity_reference"] is None

    # source versions/baseline unchanged
    v1r = (await db_session.execute(select(ChiffrageVersion).where(ChiffrageVersion.id == v1.id))).scalar_one()
    v2r = (await db_session.execute(select(ChiffrageVersion).where(ChiffrageVersion.id == v2.id))).scalar_one()
    assert v1r.is_baseline is True
    assert v2r.is_baseline is False
    assert str(v1r.total_excl_inflation) in ("1000", "1000.00")
    assert str(v2r.total_excl_inflation) in ("1300", "1300.00")


@pytest.mark.asyncio
async def test_compare_versions_l5_permissions(client, db_session, auth_headers, auth_user):
    await _set_module_active(db_session, "quoting", True)
    p = await _mk_project(db_session, name="P-perm", typology="SALLE_DE_CULTE")
    _, v1 = await _mk_version(db_session, p, number=1, total=100)
    _, v2 = await _mk_version(db_session, p, number=2, total=120)
    r = await client.get(f"/chiffrage/projects/{p.id}/comparison/versions?reference_version_id={v1.id}&current_version_id={v2.id}", headers=auth_headers)
    assert r.status_code == 403
