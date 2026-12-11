import pytest
from sqlalchemy import select

from app.models.module import Module, ModuleStatus
from app.models.rbac import PermissionModel, Role
from app.services.rbac import RBACService, seed_default_rbac


async def _set_module_active(db_session, code: str = "quoting", active: bool = True):
    res = await db_session.execute(select(Module).where(Module.code == code))
    mod = res.scalar_one_or_none()
    if mod is None:
        mod = Module(code=code, name="Chiffrage", status=ModuleStatus.ACTIVE if active else ModuleStatus.INACTIVE)
        db_session.add(mod)
    else:
        mod.status = ModuleStatus.ACTIVE if active else ModuleStatus.INACTIVE
    await db_session.commit()
    return mod


async def _grant_permissions(db_session, user, codes: list[str]):
    rbac = RBACService(db_session)
    role = Role(code=f"role_{user.id}", name=f"Role {user.id}", is_active=True)
    db_session.add(role)
    await db_session.commit()
    await db_session.refresh(role)
    for code in codes:
        perm = (await db_session.execute(select(PermissionModel).where(PermissionModel.code == code))).scalar_one()
        await rbac.assign_permission_to_role(role.id, perm.id)
    await rbac.assign_role_to_user(user.id, role.id)
    await db_session.commit()


@pytest.mark.asyncio
async def test_chiffrage_project_crud(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)

    # Create LOGEMENT
    payload = {
        "name": "Résidence Les Pins",
        "reference": "CHIF-001",
        "typology": "LOGEMENT",
        "status": "active",
        "currency_code": "EUR",
        "building_area_m2": 1200.5,
        "housing_detail": {"housing_units_count": 12, "total_habitable_area_m2": 950.0, "buildings_count": 2, "housing_type": "collectif"},
    }
    r = await client.post("/chiffrage/projects", json=payload, headers=admin_headers)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["typology"] == "LOGEMENT"
    assert p["name"] == "Résidence Les Pins"
    assert p["reference"] == "CHIF-001"
    assert p["housing_detail"]["housing_units_count"] == 12
    assert p["worship_detail"] is None

    # List
    r = await client.get("/chiffrage/projects", headers=admin_headers)
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 1
    assert data["items"][0]["id"] == p["id"]

    # Get
    r = await client.get(f"/chiffrage/projects/{p['id']}", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["id"] == p["id"]

    # Update
    r = await client.put(f"/chiffrage/projects/{p['id']}", json={"name": "Résidence Les Pins 2", "study_phase": "APS"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["name"] == "Résidence Les Pins 2"
    assert r.json()["study_phase"] == "APS"

    # Archive
    r = await client.post(f"/chiffrage/projects/{p['id']}/archive?archived=true", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "archived"


@pytest.mark.asyncio
async def test_chiffrage_worship_project_and_typology_validation(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)

    # Create SALLE_DE_CULTE
    payload = {
        "name": "Salle du Royaume",
        "typology": "SALLE_DE_CULTE",
        "worship_detail": {"seating_capacity": 150, "main_hall_area_m2": 220.0, "annex_areas_m2": 40.0},
    }
    r = await client.post("/chiffrage/projects", json=payload, headers=admin_headers)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["typology"] == "SALLE_DE_CULTE"
    assert p["worship_detail"]["seating_capacity"] == 150
    assert p["housing_detail"] is None

    # Refuse unsupported typology
    bad = {"name": "Bureau", "typology": "BUREAU"}
    r = await client.post("/chiffrage/projects", json=bad, headers=admin_headers)
    assert r.status_code == 422  # pydantic literal validation

    # Refuse empty/invalid typology via value not active (zone 61 not creatable => no such typology exposed)
    bad2 = {"name": "Salle assemblée", "typology": "SALLE_ASSEMBLEE"}
    r = await client.post("/chiffrage/projects", json=bad2, headers=admin_headers)
    assert r.status_code == 422


@pytest.mark.asyncio
async def test_chiffrage_reference_unique(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    payload = {"name": "Projet A", "reference": "REF-UNIQ", "typology": "LOGEMENT"}
    r1 = await client.post("/chiffrage/projects", json=payload, headers=admin_headers)
    assert r1.status_code == 201
    r2 = await client.post("/chiffrage/projects", json={"name": "Projet B", "reference": "REF-UNIQ", "typology": "SALLE_DE_CULTE"}, headers=admin_headers)
    assert r2.status_code == 400
    assert "référence" in r2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_chiffrage_typology_change_forbidden_when_budget_exists(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    # create project
    r = await client.post("/chiffrage/projects", json={"name": "Projet Typo", "typology": "LOGEMENT"}, headers=admin_headers)
    assert r.status_code == 201
    project_id = r.json()["id"]

    # create budget
    r = await client.post(f"/chiffrage/projects/{project_id}/budgets", json={"name": "Budget APS", "phase": "APS"}, headers=admin_headers)
    assert r.status_code == 201, r.text

    # attempt typology change
    r = await client.put(f"/chiffrage/projects/{project_id}", json={"typology": "SALLE_DE_CULTE"}, headers=admin_headers)
    assert r.status_code == 400
    assert "typologie" in r.json()["detail"].lower()

    # but other fields can still change
    r = await client.put(f"/chiffrage/projects/{project_id}", json={"name": "Projet Typo modifié"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["name"] == "Projet Typo modifié"


@pytest.mark.asyncio
async def test_chiffrage_budget_crud(client, db_session, admin_headers):
    await _set_module_active(db_session, "quoting", True)
    r = await client.post("/chiffrage/projects", json={"name": "Projet Budget", "typology": "SALLE_DE_CULTE"}, headers=admin_headers)
    project_id = r.json()["id"]

    r = await client.post(f"/chiffrage/projects/{project_id}/budgets", json={"name": "Budget DCE", "phase": "DCE", "status": "active"}, headers=admin_headers)
    assert r.status_code == 201
    b = r.json()
    assert b["name"] == "Budget DCE"
    assert b["project_id"] == project_id

    r = await client.get(f"/chiffrage/projects/{project_id}/budgets", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["total"] == 1

    r = await client.put(f"/chiffrage/budgets/{b['id']}", json={"name": "Budget DCE v2", "status": "closed"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["name"] == "Budget DCE v2"
    assert r.json()["status"] == "closed"


@pytest.mark.asyncio
async def test_chiffrage_permissions_and_module_disabled(client, db_session, auth_headers, auth_user):
    # module inactive => 403
    await _set_module_active(db_session, "quoting", False)
    await _grant_permissions(db_session, auth_user, ["chiffrage.view"])
    r = await client.get("/chiffrage/projects", headers=auth_headers)
    assert r.status_code == 403

    # module active + chiffrage.view => 200
    await _set_module_active(db_session, "quoting", True)
    db_session.expire_all()
    r = await client.get("/chiffrage/projects", headers=auth_headers)
    assert r.status_code == 200, r.text

    # but cannot create without create permission
    r = await client.post("/chiffrage/projects", json={"name": "X", "typology": "LOGEMENT"}, headers=auth_headers)
    assert r.status_code == 403


@pytest.mark.asyncio
async def test_quoting_view_mapping_preserved(db_session):
    """Historical quoting.view role must receive chiffrage.view via idempotent seed mapping."""
    rbac = RBACService(db_session)
    # create role with only quoting.view
    quoting_perm = (await db_session.execute(select(PermissionModel).where(PermissionModel.code == "quoting.view"))).scalar_one()
    chiffrage_perm = (await db_session.execute(select(PermissionModel).where(PermissionModel.code == "chiffrage.view"))).scalar_one()
    role = Role(code="legacy_quoting", name="Legacy quoting", is_active=True)
    db_session.add(role)
    await db_session.commit()
    await db_session.refresh(role)
    await rbac.assign_permission_to_role(role.id, quoting_perm.id)
    await db_session.commit()

    # simulate startup seed again
    await seed_default_rbac(db_session)

    db_session.expire_all()
    from sqlalchemy.orm import selectinload
    res = await db_session.execute(select(Role).options(selectinload(Role.permissions)).where(Role.code == "legacy_quoting"))
    role = res.scalar_one()
    codes = {p.code for p in role.permissions}
    assert "quoting.view" in codes
    assert "chiffrage.view" in codes


@pytest.mark.asyncio
async def test_module_sync_does_not_change_status(db_session):
    """Sync must align metadata but never activate an inactive module."""
    from app.core.background_tasks import _sync_module_statuses
    from app.modules import register_all_modules, module_registry

    # ensure quoting exists inactive in DB
    await _set_module_active(db_session, "quoting", False)
    register_all_modules()
    # run sync
    await _sync_module_statuses(db_session)

    res = await db_session.execute(select(Module).where(Module.code == "quoting"))
    mod = res.scalar_one()
    assert mod.status == ModuleStatus.INACTIVE
    assert mod.route_path == "/chiffrage"
    assert mod.required_permissions == ["chiffrage.view"]
    assert mod.name == "Chiffrage"
