import pytest
from decimal import Decimal
from sqlalchemy import select

from app.models.chiffrage import (
    ChiffrageBudget, ChiffrageLine, ChiffrageProject, ChiffrageProjectHousing,
    ChiffrageStandardCostLine, ChiffrageStandardCostSet, ChiffrageVersion,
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
    role = Role(code=f"role_l6_{user.id}_{len(codes)}_{'-'.join(c.replace('.','_') for c in codes)[:20]}", name="Role l6", is_active=True)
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
    p = ChiffrageProject(name="P std", typology="LOGEMENT", status="active", currency_code="EUR", building_area_m2=Decimal("100"))
    db_session.add(p); await db_session.flush()
    db_session.add(ChiffrageProjectHousing(project_id=p.id, housing_units_count=2, total_habitable_area_m2=Decimal("80")))
    b = ChiffrageBudget(project_id=p.id, name="B1", status="active")
    db_session.add(b); await db_session.flush()
    v = ChiffrageVersion(budget_id=b.id, project_id=p.id, version_number=1, label="V1", source_type="manual", status="draft", is_baseline=False, currency_code="EUR", total_excl_inflation=Decimal("1000"), total_inflation=Decimal("0"), total_incl_inflation=Decimal("1000"))
    db_session.add(v); await db_session.flush()
    db_session.add(ChiffrageLine(version_id=v.id, budget_id=b.id, project_id=p.id, level=1, sort_order=-1, label="TOTAL", is_computed=True, amount_excl_inflation=Decimal("1000")))
    db_session.add(ChiffrageLine(version_id=v.id, budget_id=b.id, project_id=p.id, level=4, sort_order=1, area_code="30", element_code="A", subelement_code="1010", label="Fondations", is_computed=True, amount_excl_inflation=Decimal("1000")))
    await db_session.commit(); await db_session.refresh(v)
    return p, v

@pytest.mark.asyncio
async def test_standard_create_and_compare(client, db_session, admin_headers, auth_headers, auth_user):
    await _set_module_active(db_session, "quoting", True)
    await _grant(db_session, auth_user, ["chiffrage.referential.manage", "chiffrage.compare", "chiffrage.view"]) 
    db_session.expire_all()
    p, v = await _mk_project_version(db_session)
    payload = {
        "name":"Std logement", "typology":"LOGEMENT", "unit_code":"m2_batiment", "currency_code":"EUR", "version_label":"2026",
        "lines":[{"area_code":"30","element_code":"A","subelement_code":"1010","label":"Fondations","amount":8,"unit_code":"m2_batiment"}]
    }
    r = await client.post('/chiffrage/standards', json=payload, headers=auth_headers)
    assert r.status_code == 201, r.text
    std_id = r.json()['id']

    r = await client.get(f'/chiffrage/versions/{v.id}/compare-standard/{std_id}?level=4', headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['is_comparable'] is True
    row = body['rows'][0]
    assert row['expected_amount'] == 800.0
    assert row['actual_amount'] == 1000.0
    assert row['delta_amount'] == 200.0
    assert row['delta_percent'] == 25.0
    assert row['severity'] == 'critical'

@pytest.mark.asyncio
async def test_standard_incompatible_typology(client, db_session, admin_headers, auth_headers, auth_user):
    await _set_module_active(db_session, "quoting", True)
    await _grant(db_session, auth_user, ["chiffrage.referential.manage", "chiffrage.compare", "chiffrage.view"]) 
    db_session.expire_all()
    p, v = await _mk_project_version(db_session)
    payload = {"name":"Std culte","typology":"SALLE_DE_CULTE","unit_code":"m2_batiment","currency_code":"EUR","lines":[{"area_code":"30","element_code":"A","subelement_code":"1010","label":"Fondations","amount":8,"unit_code":"m2_batiment"}]}
    r = await client.post('/chiffrage/standards', json=payload, headers=auth_headers)
    std_id = r.json()['id']
    r = await client.get(f'/chiffrage/versions/{v.id}/compare-standard/{std_id}?level=4', headers=auth_headers)
    body = r.json()
    assert body['is_comparable'] is False
    assert 'Typologie' in (body['incomparability_reason'] or '')

@pytest.mark.asyncio
async def test_export_version_csv(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    p, v = await _mk_project_version(db_session)
    r = await client.get(f'/chiffrage/versions/{v.id}/export.csv', headers=admin_headers)
    assert r.status_code == 200
    assert 'text/csv' in r.headers.get('content-type','')
    assert 'area_code' in r.text
    assert '1010' in r.text
