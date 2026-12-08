"""
Seed environnement de recette ForgeAI (DONNÉES FICTIVES UNIQUEMENT).
- Refuse de s'exécuter si DATABASE_URL ne contient pas "forgeai_recette".
- Crée des comptes de recette (idempotent).

Usage (dans le conteneur recette):
  python scripts/seed_recette.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.getcwd())

from sqlalchemy import select
from app.db.session import AsyncSessionLocal, init_db
from app.services.auth import hash_password
from app.models.user import User, UserRole
from app.services.rbac import seed_default_rbac, RBACService
from app.core.background_tasks import _sync_module_statuses
from app.modules import register_all_modules

USERS = [
    {"username": "recette_admin", "email": "recette.admin@example.local", "first_name": "Admin", "last_name": "Recette", "password": "Recette!Admin2026", "role": UserRole.ADMIN, "roles": ["admin"]},
    {"username": "recette_housing", "email": "recette.housing@example.local", "first_name": "Housing", "last_name": "Recette", "password": "Recette!Housing2026", "role": UserRole.USER, "roles": ["housing_manager"]},
    {"username": "recette_maintenance", "email": "recette.maintenance@example.local", "first_name": "Maintenance", "last_name": "Recette", "password": "Recette!Maint2026", "role": UserRole.USER, "roles": ["maintenance_manager"]},
    {"username": "recette_readonly", "email": "recette.readonly@example.local", "first_name": "Lecture", "last_name": "Recette", "password": "Recette!Read2026", "role": UserRole.USER, "roles": []},
    {"username": "recette_noaccess", "email": "recette.noaccess@example.local", "first_name": "SansAcces", "last_name": "Recette", "password": "Recette!NoAccess2026", "role": UserRole.USER, "roles": []},
]

async def main():
    db_url = os.environ.get("DATABASE_URL", "")
    if "forgeai_recette" not in db_url and os.environ.get("ALLOW_RECETTE_SEED") != "1":
        print("REFUS: DATABASE_URL ne semble pas être la base recette (forgeai_recette).")
        sys.exit(2)

    await init_db()
    register_all_modules()
    async with AsyncSessionLocal() as db:
        await seed_default_rbac(db)
        await _sync_module_statuses(db)
        created = []
        rbac = RBACService(db)
        for spec in USERS:
            res = await db.execute(select(User).where(User.username == spec["username"]))
            user = res.scalar_one_or_none()
            if not user:
                user = User(
                    username=spec["username"],
                    email=spec["email"],
                    first_name=spec["first_name"],
                    last_name=spec["last_name"],
                    password_hash=hash_password(spec["password"]),
                    is_active=True,
                    role=spec["role"],
                    source="local",
                )
                db.add(user)
                await db.flush()
                created.append(spec["username"])
            for code in spec["roles"]:
                role = await rbac.get_role_by_code(code)
                if role:
                    try:
                        await rbac.assign_role_to_user(user.id, role.id)
                    except Exception:
                        pass
        await db.commit()

    print("Seed recette terminé.")
    print("Comptes (fictifs, recette uniquement):")
    for spec in USERS:
        print(f" - {spec['username']} / {spec['password']} (role={spec['role'].value}, rbac={','.join(spec['roles']) or 'none'})")
    print("Créés:" , ", ".join(created) if created else "aucun (déjà présents)")

if __name__ == "__main__":
    asyncio.run(main())
