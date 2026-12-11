import pytest
from pathlib import Path
from sqlalchemy import select

from app.models.chiffrage import ChiffrageArticleReference, ChiffrageRatioReference
from app.models.module import Module, ModuleStatus
from app.models.rbac import PermissionModel, Role
from app.services.rbac import RBACService

REAL_XLSX = Path(r"C:\Users\e.devaud\AppData\Roaming\orca\agent-session-attachments\6a663d26-b01c-40d5-99f8-917043624e1f\FRA10143-COST_PLAN.xlsx")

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
    role = Role(code=f"role_l8_{user.id}", name="Role l8", is_active=True)
    db_session.add(role); await db_session.commit(); await db_session.refresh(role)
    for code in codes:
        perm = (await db_session.execute(select(PermissionModel).where(PermissionModel.code == code))).scalar_one_or_none()
        if perm is None:
            perm = PermissionModel(code=code, name=code, module='chiffrage')
            db_session.add(perm); await db_session.commit(); await db_session.refresh(perm)
        await rbac.assign_permission_to_role(role.id, perm.id)
    await rbac.assign_role_to_user(user.id, role.id)
    await db_session.commit()

@pytest.mark.asyncio
async def test_import_references_real_workbook(client, db_session, admin_headers, auth_headers, auth_user):
    if not REAL_XLSX.exists():
        pytest.skip("Fixture Excel réelle absente")
    await _set_module_active(db_session, "quoting", True)
    await _grant(db_session, auth_user, ["chiffrage.referential.manage", "chiffrage.view"])
    db_session.expire_all()
    content = REAL_XLSX.read_bytes()
    r = await client.post('/chiffrage/references/import?replace_source=true', files={'file': (REAL_XLSX.name, content, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}, headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['ratios'] > 0
    assert body['articles'] > 0

    r = await client.get('/chiffrage/references/ratios?q=A1010', headers=auth_headers)
    assert r.status_code == 200
    items = r.json()['items']
    assert len(items) > 0
    assert any('A1010' in (i.get('code') or '') for i in items)

    r = await client.get('/chiffrage/references/articles?q=Toilet', headers=auth_headers)
    assert r.status_code == 200
    assert len(r.json()['items']) > 0
