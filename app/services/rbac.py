
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Group, GroupRole, PermissionModel, Role, User, UserGroup, UserRoleAssignment
from app.services.audit import AuditService, get_audit_service


class RBACService:
    def __init__(self, db: AsyncSession, audit: AuditService | None = None, current_user: User | None = None):
        self.db = db
        self.audit = audit
        self.current_user = current_user

    async def get_user_permissions(self, user: User) -> set[str]:
        permissions = set()
        result = await self.db.execute(
            select(User).options(
                selectinload(User.roles).selectinload(Role.permissions),
                selectinload(User.groups).selectinload(Group.roles).selectinload(Role.permissions),
            ).where(User.id == user.id)
        )
        loaded_user = result.scalar_one_or_none() or user

        for role in loaded_user.roles:
            if role.is_active:
                for perm in role.permissions:
                    permissions.add(perm.code)

        for group in loaded_user.groups:
            if group.is_active:
                for role in group.roles:
                    if role.is_active:
                        for perm in role.permissions:
                            permissions.add(perm.code)

        return permissions

    async def user_has_permission(self, user: User, permission_code: str) -> bool:
        permissions = await self.get_user_permissions(user)
        return "*" in permissions or permission_code in permissions

    async def user_has_any_permission(self, user: User, permission_codes: list[str]) -> bool:
        permissions = await self.get_user_permissions(user)
        return "*" in permissions or any(p in permissions for p in permission_codes)

    async def user_has_all_permissions(self, user: User, permission_codes: list[str]) -> bool:
        permissions = await self.get_user_permissions(user)
        return "*" in permissions or all(p in permissions for p in permission_codes)

    async def get_user_roles(self, user: User) -> list[Role]:
        return [r for r in user.roles if r.is_active]

    async def get_user_groups(self, user: User) -> list[Group]:
        return [g for g in user.groups if g.is_active]

    async def assign_role_to_user(self, user_id: int, role_id: int, assigned_by: int | None = None) -> UserRoleAssignment:
        existing = await self.db.execute(
            select(UserRoleAssignment).where(
                UserRoleAssignment.user_id == user_id,
                UserRoleAssignment.role_id == role_id
            )
        )
        if existing.scalar_one_or_none():
            raise ValueError("Role already assigned to user")

        user = await self.db.get(User, user_id)
        role = await self.db.get(Role, role_id)

        assignment = UserRoleAssignment(
            user_id=user_id,
            role_id=role_id,
            assigned_by=assigned_by
        )
        self.db.add(assignment)
        await self.db.commit()
        await self.db.refresh(assignment)

        if self.audit and user and role:
            await self.audit.log(
                action="role_assign",
                module="rbac",
                user=self.current_user,
                object_type="user_role",
                object_id=str(user_id),
                object_repr=f"{user.username} -> {role.code}",
                new_values={
                    "user_id": user_id,
                    "user_username": user.username,
                    "role_id": role_id,
                    "role_code": role.code,
                    "assigned_by": assigned_by,
                },
                status="success",
            )
        return assignment

    async def remove_role_from_user(self, user_id: int, role_id: int) -> bool:
        result = await self.db.execute(
            select(UserRoleAssignment).where(
                UserRoleAssignment.user_id == user_id,
                UserRoleAssignment.role_id == role_id
            )
        )
        assignment = result.scalar_one_or_none()
        if assignment:
            user = await self.db.get(User, user_id)
            role = await self.db.get(Role, role_id)
            await self.db.delete(assignment)
            await self.db.commit()

            if self.audit and user and role:
                await self.audit.log(
                    action="role_remove",
                    module="rbac",
                    user=self.current_user,
                    object_type="user_role",
                    object_id=str(user_id),
                    object_repr=f"{user.username} -> {role.code}",
                    old_values={
                        "user_id": user_id,
                        "user_username": user.username,
                        "role_id": role_id,
                        "role_code": role.code,
                    },
                    status="success",
                )
            return True
        return False

    async def add_user_to_group(self, user_id: int, group_id: int) -> UserGroup:
        existing = await self.db.execute(
            select(UserGroup).where(
                UserGroup.user_id == user_id,
                UserGroup.group_id == group_id
            )
        )
        if existing.scalar_one_or_none():
            raise ValueError("User already in group")

        user = await self.db.get(User, user_id)
        group = await self.db.get(Group, group_id)

        membership = UserGroup(user_id=user_id, group_id=group_id)
        self.db.add(membership)
        await self.db.commit()
        await self.db.refresh(membership)

        if self.audit and user and group:
            await self.audit.log(
                action="group_add_user",
                module="rbac",
                user=self.current_user,
                object_type="user_group",
                object_id=str(user_id),
                object_repr=f"{user.username} -> {group.code}",
                new_values={
                    "user_id": user_id,
                    "user_username": user.username,
                    "group_id": group_id,
                    "group_code": group.code,
                },
                status="success",
            )
        return membership

    async def remove_user_from_group(self, user_id: int, group_id: int) -> bool:
        result = await self.db.execute(
            select(UserGroup).where(
                UserGroup.user_id == user_id,
                UserGroup.group_id == group_id
            )
        )
        membership = result.scalar_one_or_none()
        if membership:
            user = await self.db.get(User, user_id)
            group = await self.db.get(Group, group_id)
            await self.db.delete(membership)
            await self.db.commit()

            if self.audit and user and group:
                await self.audit.log(
                    action="group_remove_user",
                    module="rbac",
                    user=self.current_user,
                    object_type="user_group",
                    object_id=str(user_id),
                    object_repr=f"{user.username} -> {group.code}",
                    old_values={
                        "user_id": user_id,
                        "user_username": user.username,
                        "group_id": group_id,
                        "group_code": group.code,
                    },
                    status="success",
                )
            return True
        return False

    async def assign_role_to_group(self, group_id: int, role_id: int) -> GroupRole:
        existing = await self.db.execute(
            select(GroupRole).where(
                GroupRole.group_id == group_id,
                GroupRole.role_id == role_id
            )
        )
        if existing.scalar_one_or_none():
            raise ValueError("Role already assigned to group")

        group = await self.db.get(Group, group_id)
        role = await self.db.get(Role, role_id)

        assignment = GroupRole(group_id=group_id, role_id=role_id)
        self.db.add(assignment)
        await self.db.commit()
        await self.db.refresh(assignment)

        if self.audit and group and role:
            await self.audit.log(
                action="group_role_assign",
                module="rbac",
                user=self.current_user,
                object_type="group_role",
                object_id=str(group_id),
                object_repr=f"{group.code} -> {role.code}",
                new_values={
                    "group_id": group_id,
                    "group_code": group.code,
                    "role_id": role_id,
                    "role_code": role.code,
                },
                status="success",
            )
        return assignment

    async def remove_role_from_group(self, group_id: int, role_id: int) -> bool:
        result = await self.db.execute(
            select(GroupRole).where(
                GroupRole.group_id == group_id,
                GroupRole.role_id == role_id
            )
        )
        assignment = result.scalar_one_or_none()
        if assignment:
            group = await self.db.get(Group, group_id)
            role = await self.db.get(Role, role_id)
            await self.db.delete(assignment)
            await self.db.commit()

            if self.audit and group and role:
                await self.audit.log(
                    action="group_role_remove",
                    module="rbac",
                    user=self.current_user,
                    object_type="group_role",
                    object_id=str(group_id),
                    object_repr=f"{group.code} -> {role.code}",
                    old_values={
                        "group_id": group_id,
                        "group_code": group.code,
                        "role_id": role_id,
                        "role_code": role.code,
                    },
                    status="success",
                )
            return True
        return False

    async def get_role_by_code(self, code: str) -> Role | None:
        result = await self.db.execute(
            select(Role)
            .options(selectinload(Role.permissions))
            .where(Role.code == code)
        )
        return result.scalar_one_or_none()

    async def get_permission_by_code(self, code: str) -> PermissionModel | None:
        result = await self.db.execute(
            select(PermissionModel).where(PermissionModel.code == code)
        )
        return result.scalar_one_or_none()

    async def create_role(self, code: str, name: str, description: str | None = None, is_system: bool = False) -> Role:
        role = Role(code=code, name=name, description=description, is_system=is_system)
        self.db.add(role)
        await self.db.commit()
        await self.db.refresh(role)

        if self.audit:
            await self.audit.log(
                action="role_create",
                module="rbac",
                user=self.current_user,
                object_type="role",
                object_id=str(role.id),
                object_repr=role.code,
                new_values={
                    "code": role.code,
                    "name": role.name,
                    "description": role.description,
                    "is_system": role.is_system,
                },
                status="success",
            )
        return role

    async def create_permission(self, code: str, name: str, description: str | None = None, module: str | None = None, is_system: bool = False) -> PermissionModel:
        perm = PermissionModel(code=code, name=name, description=description, module=module, is_system=is_system)
        self.db.add(perm)
        await self.db.commit()
        await self.db.refresh(perm)

        if self.audit:
            await self.audit.log(
                action="permission_create",
                module="rbac",
                user=self.current_user,
                object_type="permission",
                object_id=str(perm.id),
                object_repr=perm.code,
                new_values={
                    "code": perm.code,
                    "name": perm.name,
                    "description": perm.description,
                    "module": perm.module,
                    "is_system": perm.is_system,
                },
                status="success",
            )
        return perm

    async def assign_permission_to_role(self, role_id: int, permission_id: int):
        from app.models import RolePermission
        existing = await self.db.execute(
            select(RolePermission).where(
                RolePermission.role_id == role_id,
                RolePermission.permission_id == permission_id
            )
        )
        if existing.scalar_one_or_none():
            return

        role = await self.db.get(Role, role_id)
        permission = await self.db.get(PermissionModel, permission_id)

        assignment = RolePermission(role_id=role_id, permission_id=permission_id)
        self.db.add(assignment)
        await self.db.commit()

        if self.audit and role and permission:
            await self.audit.log(
                action="permission_assign",
                module="rbac",
                user=self.current_user,
                object_type="role_permission",
                object_id=str(role_id),
                object_repr=f"{role.code} -> {permission.code}",
                new_values={
                    "role_id": role_id,
                    "role_code": role.code,
                    "permission_id": permission_id,
                    "permission_code": permission.code,
                },
                status="success",
            )

    async def remove_permission_from_role(self, role_id: int, permission_id: int) -> bool:
        from app.models import RolePermission
        result = await self.db.execute(
            select(RolePermission).where(
                RolePermission.role_id == role_id,
                RolePermission.permission_id == permission_id
            )
        )
        assignment = result.scalar_one_or_none()
        if assignment:
            role = await self.db.get(Role, role_id)
            permission = await self.db.get(PermissionModel, permission_id)
            await self.db.delete(assignment)
            await self.db.commit()

            if self.audit and role and permission:
                await self.audit.log(
                    action="permission_remove",
                    module="rbac",
                    user=self.current_user,
                    object_type="role_permission",
                    object_id=str(role_id),
                    object_repr=f"{role.code} -> {permission.code}",
                    old_values={
                        "role_id": role_id,
                        "role_code": role.code,
                        "permission_id": permission_id,
                        "permission_code": permission.code,
                    },
                    status="success",
                )
            return True
        return False


async def get_rbac_service(
    db: AsyncSession,
    current_user: User,
) -> RBACService:
    audit = await get_audit_service(db)
    return RBACService(db, audit=audit, current_user=current_user)


async def seed_default_rbac(db: AsyncSession) -> None:
    """Seed default roles and permissions if they don't exist."""
    rbac = RBACService(db)
    
    default_permissions = [
        ("user_view", "Voir les utilisateurs", "rbac"),
        ("user_create", "Créer des utilisateurs", "rbac"),
        ("user_update", "Modifier des utilisateurs", "rbac"),
        ("user_delete", "Supprimer des utilisateurs", "rbac"),
        ("user_manage_roles", "Gérer les rôles utilisateurs", "rbac"),
        ("group_view", "Voir les groupes", "rbac"),
        ("group_create", "Créer des groupes", "rbac"),
        ("group_update", "Modifier des groupes", "rbac"),
        ("group_delete", "Supprimer des groupes", "rbac"),
        ("group_manage_members", "Gérer les membres des groupes", "rbac"),
        ("role_view", "Voir les rôles", "rbac"),
        ("role_create", "Créer des rôles", "rbac"),
        ("role_update", "Modifier des rôles", "rbac"),
        ("role_delete", "Supprimer des rôles", "rbac"),
        ("role_manage_permissions", "Gérer les permissions des rôles", "rbac"),
        ("permission_view", "Voir les permissions", "rbac"),
        ("permission_create", "Créer des permissions", "rbac"),
        ("permission_update", "Modifier des permissions", "rbac"),
        ("permission_delete", "Supprimer des permissions", "rbac"),
        ("module_view", "Voir les modules", "module"),
        ("module_enable", "Activer des modules", "module"),
        ("module_disable", "Désactiver des modules", "module"),
        ("module_configure", "Configurer des modules", "module"),
        ("ad_config", "Configurer l'AD", "ad"),
        ("ad_sync", "Synchroniser l'AD", "ad"),
        ("ad_test", "Tester la connexion AD", "ad"),
        ("audit_log_view", "Voir les logs d'audit", "audit"),
        ("settings_view", "Voir les paramètres", "settings"),
        ("settings_update", "Modifier les paramètres", "settings"),
        ("admin.access", "Accès à l'administration", "admin"),
        ("dashboard.view", "Voir le tableau de bord", "dashboard"),
        ("building.view", "Consulter les bâtiments", "building"),
        ("building.create", "Créer des bâtiments", "building"),
        ("building.update", "Modifier des bâtiments", "building"),
        ("building.delete", "Supprimer des bâtiments", "building"),
        ("building.manage_refs", "Gérer les référentiels bâtiment", "building"),
        ("intendance.expenses.view", "Consulter le suivi des dépenses", "intendance"),
        ("intendance.expenses.edit", "Modifier les dépenses", "intendance"),
        ("intendance.expenses.import", "Importer les dépenses", "intendance"),
        ("intendance.expenses.manage_refs", "Gérer les référentiels des dépenses", "intendance"),
        ("documents.view", "Consulter les documents", "documents"),
        ("cleaning.view", "Consulter le ménage", "cleaning"),
        ("people.view", "Consulter les personnes", "people"),
        ("studies.view", "Consulter les études", "studies"),
        ("surveys.view", "Consulter les enquêtes", "surveys"),
        ("quoting.view", "Consulter le chiffrage (legacy)", "quoting"),
        ("chiffrage.view", "Consulter le module Chiffrage", "chiffrage"),
        ("chiffrage.project.create", "Créer un projet de chiffrage", "chiffrage"),
        ("chiffrage.project.update", "Modifier un projet de chiffrage", "chiffrage"),
        ("chiffrage.project.archive", "Archiver un projet de chiffrage", "chiffrage"),
        ("chiffrage.import", "Importer un budget Excel (Chiffrage)", "chiffrage"),
        ("chiffrage.referential.view", "Consulter le référentiel de chiffrage", "chiffrage"),
        ("chiffrage.compare", "Comparer les budgets/chiffrages", "chiffrage"),
        ("chiffrage.version.validate", "Valider une version de chiffrage", "chiffrage"),
        ("chiffrage.version.baseline", "Définir la baseline d'un chiffrage", "chiffrage"),
        ("inventory.view", "Consulter l'inventaire", "inventory"),
        ("purchasing.view", "Consulter les achats", "purchasing"),
        ("suppliers.view", "Consulter les fournisseurs", "suppliers"),
        ("reports.view", "Consulter les rapports", "reports"),
        ("photos.view", "Consulter les photos", "photos"),
        ("photos.upload", "Importer des photos", "photos"),
        ("photos.update", "Modifier les photos", "photos"),
        ("photos.delete", "Supprimer des photos", "photos"),
        ("photos.edit", "Retoucher les photos", "photos"),
        ("photos.analyze", "Lancer les analyses IA photo", "photos"),
        ("photos.people.manage", "Gérer les personnes identifiées", "photos"),
        ("photos.albums.manage", "Gérer les albums photo", "photos"),
        ("photos.manage_all", "Accéder aux photos de tous les utilisateurs", "photos"),
        ("equipment.view", "Consulter les équipements", "equipment"),
        ("equipment.create", "Créer des équipements", "equipment"),
        ("equipment.update", "Modifier des équipements", "equipment"),
        ("equipment.delete", "Supprimer des équipements", "equipment"),
        ("equipment.manage_referentials", "Gérer les référentiels équipement", "equipment"),
        # IT Asset Management
        ("it_asset.view", "Consulter le parc informatique", "it_asset"),
        ("it_asset.create", "Créer des assets IT", "it_asset"),
        ("it_asset.update", "Modifier des assets IT", "it_asset"),
        ("it_asset.delete", "Supprimer des assets IT", "it_asset"),
        ("it_asset.import", "Importer des assets IT", "it_asset"),
        ("it_asset.manage_discovery", "Gérer la découverte réseau", "it_asset"),
        ("it_asset.manage_alerts", "Gérer les alertes IT", "it_asset"),
        ("it_asset.manage_network_ranges", "Gérer les plages réseau", "it_asset"),
        ("maintenance.view", "Consulter la maintenance", "maintenance"),
        ("maintenance.create", "Créer des demandes de maintenance", "maintenance"),
        ("maintenance.update", "Modifier la maintenance", "maintenance"),
        ("maintenance.delete", "Supprimer la maintenance", "maintenance"),
        ("maintenance.plan", "Planifier les interventions", "maintenance"),
        ("maintenance.execute", "Exécuter les interventions", "maintenance"),
        ("maintenance.manage_referentials", "Gérer les référentiels maintenance", "maintenance"),
        ("maintenance.manage_contracts", "Gérer les contrats de maintenance", "maintenance"),
        ("maintenance.manage_providers", "Gérer les prestataires", "maintenance"),
        ("maintenance.view_costs", "Voir les coûts de maintenance", "maintenance"),
        ("maintenance.manage", "Administrer le module maintenance", "maintenance"),
        ("housing.view", "Consulter les hébergements", "housing"),
        ("housing.manage", "Gérer les hébergements", "housing"),
        ("housing.manage_occupancies", "Gérer les occupations", "housing"),
        ("housing.manage_occupants", "Gérer les occupants", "housing"),
        ("housing.manage_cleaning", "Gérer le ménage", "housing"),
        ("housing.manage_unavailabilities", "Gérer les indisponibilités", "housing"),
        ("housing.manage_planning", "Gérer le planning", "housing"),
        ("housing.manage_email_templates", "Gérer les modèles d'emails", "housing"),
        ("housing.send_emails", "Envoyer des emails", "housing"),
        ("volunteers.view", "Consulter les volontaires", "volunteers"),
        ("volunteers.manage", "Gérer les volontaires", "volunteers"),
        ("ai.use", "Utiliser l'assistant IA", "ai"),
        ("sport.access", "Accéder au module Sport", "sport"),
        ("sport.activities.read", "Consulter les activités sportives", "sport"),
        ("sport.activities.write", "Importer et créer des activités sportives", "sport"),
        ("sport.goals.read", "Consulter les objectifs sportifs", "sport"),
        ("sport.goals.write", "Gérer les objectifs sportifs", "sport"),
        ("sport.analysis.read", "Consulter les analyses sportives", "sport"),
        ("sport.publications.read", "Consulter les publications Instagram", "sport"),
        ("sport.publications.write", "Generer et gerer les publications Instagram", "sport"),
        ("sport.admin", "Administrer le module Sport", "sport"),
        # Community Manager IA
        ("community_manager.strategy_view", "Voir la stratégie éditoriale", "community_manager"),
        ("community_manager.strategy_update", "Modifier la stratégie éditoriale", "community_manager"),
        ("community_manager.calendar_generate", "Générer le calendrier éditorial", "community_manager"),
        ("community_manager.calendar_view", "Voir le calendrier éditorial", "community_manager"),
        ("administration.programs.view", "Consulter les programmes administratifs", "administration"),
        ("administration.programs.manage", "Gérer les séances et affectations", "administration"),
        ("administration.programs.configure", "Configurer les programmes administratifs", "administration"),
        ("administration.programs.validate", "Valider les programmes administratifs", "administration"),
        ("agenda.access", "Accéder au module Agenda", "agenda"),
        ("agenda.manage", "Gérer les présences d'autres personnes", "agenda"),
        ("agenda.settings", "Configurer les paramètres de l'agenda", "agenda"),
        ("domotique.access", "Accéder au module Domotique", "domotique"),
        ("domotique.view", "Consulter les installations domotiques", "domotique"),
        ("domotique.control", "Commander les équipements domotiques", "domotique"),
        ("domotique.configure", "Configurer les installations domotiques", "domotique"),
        ("domotique.admin", "Administrer le module Domotique", "domotique"),
        # Development Agent
        ("development.view", "Consulter les tâches de développement", "development"),
        ("development.read", "Consulter le code du repository", "development"),
        ("development.execute", "Exécuter des tâches de développement", "development"),
        ("development.commit", "Créer des commits", "development"),
        ("development.push", "Pousser des branches", "development"),
        ("development.deploy", "Déployer en production", "development"),
        ("development.admin", "Administrer l'Agent Développement", "development"),
        # Meta Analytics & Intelligence (Community Manager IA)
        ("meta_analytics.view", "Voir les analytics Meta", "meta_analytics"),
        ("meta_analytics.sync", "Synchroniser les donnees Meta", "meta_analytics"),
        ("meta_analytics.analyze", "Analyser les donnees Meta (IA)", "meta_analytics"),
        ("meta_analytics.reports", "Generer les rapports Meta", "meta_analytics"),
        ("meta_analytics.configure", "Configurer Meta Analytics", "meta_analytics"),
    ]
    
    for code, name, module in default_permissions:
        perm = await rbac.get_permission_by_code(code)
        if not perm:
            await rbac.create_permission(code, name, module=module, is_system=True)
    
    default_roles = [
        ("admin", "Administrateur", "Rôle administrateur avec tous les droits", True),
        ("user", "Utilisateur", "Rôle utilisateur standard", True),
    ]

    for code, name, description, is_system in default_roles:
        role = await rbac.get_role_by_code(code)
        if not role:
            role = await rbac.create_role(code, name, description=description, is_system=is_system)

        if code == "admin":
            all_perms = await db.execute(select(PermissionModel))
            all_perms = all_perms.scalars().all()
            for perm in all_perms:
                await rbac.assign_permission_to_role(role.id, perm.id)

        # Seed default groups
        default_groups = [
            ("administrators", "Administrateurs", "Groupe des administrateurs système"),
            ("users", "Utilisateurs", "Groupe des utilisateurs standards"),
        ]

        for code, name, description in default_groups:
            result = await db.execute(select(Group).where(Group.code == code))
            group = result.scalar_one_or_none()
            if not group:
                group = Group(code=code, name=name, description=description)
                db.add(group)
                await db.commit()
                await db.refresh(group)

            if code == "administrators":
                admin_role = await rbac.get_role_by_code("admin")
                if admin_role:
                    try:
                        await rbac.assign_role_to_group(group.id, admin_role.id)
                    except ValueError:
                        # Role already assigned to group, ignore
                        pass

    # Compat transition: keep quoting.view and grant chiffrage.view to roles that already have it.
    quoting_perm = await rbac.get_permission_by_code("quoting.view")
    chiffrage_view_perm = await rbac.get_permission_by_code("chiffrage.view")
    if quoting_perm and chiffrage_view_perm:
        from app.models.rbac import RolePermission
        roles_res = await db.execute(select(Role).options(selectinload(Role.permissions)))
        for role_obj in roles_res.scalars().all():
            role_codes = {p.code for p in role_obj.permissions}
            if "quoting.view" in role_codes and "chiffrage.view" not in role_codes:
                existing = await db.execute(
                    select(RolePermission).where(
                        RolePermission.role_id == role_obj.id,
                        RolePermission.permission_id == chiffrage_view_perm.id,
                    )
                )
                if existing.scalar_one_or_none() is None:
                    db.add(RolePermission(role_id=role_obj.id, permission_id=chiffrage_view_perm.id))
        await db.commit()

async def require_permission(permission_code: str, current_user: User = None, db: AsyncSession = None):
    if current_user is None or db is None:
        raise RuntimeError("require_permission should be used as a FastAPI dependency")

    rbac = RBACService(db)
    has_perm = await rbac.user_has_permission(current_user, permission_code)
    if not has_perm:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission '{permission_code}' required"
        )
    return current_user


def require_permissions(*permission_codes: str):
    async def dependency(
        current_user: User = None,
        db: AsyncSession = None
    ):
        if current_user is None or db is None:
            raise RuntimeError("require_permissions should be used as a FastAPI dependency")

        rbac = RBACService(db)
        has_perm = await rbac.user_has_all_permissions(current_user, list(permission_codes))
        if not has_perm:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permissions required: {', '.join(permission_codes)}"
            )
        return current_user
    return dependency
