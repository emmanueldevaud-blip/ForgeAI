import pytest
from sqlalchemy import select

from app.models.chiffrage import ChiffrageNomenclatureNode
from app.models.module import Module, ModuleStatus
from app.models.rbac import PermissionModel, Role
from app.services.rbac import RBACService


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
    role = Role(code=f"role_nom_{user.id}", name=f"Role nom {user.id}", is_active=True)
    db_session.add(role); await db_session.commit(); await db_session.refresh(role)
    for code in codes:
        perm = (await db_session.execute(select(PermissionModel).where(PermissionModel.code == code))).scalar_one()
        await rbac.assign_permission_to_role(role.id, perm.id)
    await rbac.assign_role_to_user(user.id, role.id)
    await db_session.commit()


async def _seed_nodes(db_session):
    nodes = [
        ChiffrageNomenclatureNode(level=2, code="60", full_code="AR:60", label_fr="60-Salle du Royaume", label_en="Kingdom Hall", typology_scope="SALLE_DE_CULTE", is_active_for_creation=True, sort_order=10, source="excel_data"),
        ChiffrageNomenclatureNode(level=2, code="30", full_code="AR:30", label_fr="30-Résidence", label_en="Residence", typology_scope="LOGEMENT", is_active_for_creation=True, sort_order=20, source="excel_data"),
        ChiffrageNomenclatureNode(level=2, code="40", full_code="AR:40", label_fr="40-Bâtiments de bureaux", label_en="Office Building", typology_scope="HORS_MVP", is_active_for_creation=False, sort_order=30, source="excel_data"),
        ChiffrageNomenclatureNode(level=3, code="A", full_code="EL:A", label_fr="A-Infrastructure", label_en="Substructure", typology_scope="COMMON", is_active_for_creation=True, sort_order=10, source="excel_data"),
    ]
    db_session.add_all(nodes)
    await db_session.commit()
    for n in nodes:
        await db_session.refresh(n)
    # subelement
    parent = [n for n in nodes if n.full_code == "EL:A"][0]
    db_session.add(ChiffrageNomenclatureNode(parent_id=parent.id, level=4, code="1010", full_code="SE:A:1010", label_fr="1010-Fondations standard", label_en=None, typology_scope="COMMON", is_active_for_creation=True, sort_order=10, source="excel_data"))
    await db_session.commit()


@pytest.mark.asyncio
async def test_nomenclature_list_and_filters(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    await _seed_nodes(db_session)

    r = await client.get("/chiffrage/nomenclature", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 5

    r = await client.get("/chiffrage/nomenclature?level=2", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["total"] == 3

    r = await client.get("/chiffrage/nomenclature?typology_scope=HORS_MVP", headers=admin_headers)
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["code"] == "40"
    assert items[0]["is_active_for_creation"] is False

    r = await client.get("/chiffrage/nomenclature?search=Fondations", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["full_code"] == "SE:A:1010"


@pytest.mark.asyncio
async def test_nomenclature_requires_permission(client, db_session, auth_headers, auth_user):
    await _set_module_active(db_session, "quoting", True)
    await _seed_nodes(db_session)

    r = await client.get("/chiffrage/nomenclature", headers=auth_headers)
    assert r.status_code == 403

    await _grant(db_session, auth_user, ["chiffrage.referential.view"])
    db_session.expire_all()
    r = await client.get("/chiffrage/nomenclature", headers=auth_headers)
    assert r.status_code == 200
