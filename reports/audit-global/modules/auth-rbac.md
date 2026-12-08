# Module Auth / RBAC

## Rôle
- Authentification locale, SSO Kerberos/SPNEGO et synchronisation AD.
- Gestion des utilisateurs, groupes, rôles, permissions et mappings groupes AD -> rôles.
- Fournit les dépendances FastAPI de contrôle d'accès (`get_current_user`, `require_permission`, `require_module_enabled`).

## Routes/API principales
- `app/api/auth.py` (prefix `/auth`): login/logout/refresh (`POST /auth/login`, `/logout`, `/refresh`), SSO (`POST /auth/sso`, `GET /auth/sso/csrf-token`), profil (`GET/PATCH /auth/me`, `POST /auth/me/password`), CRUD users admin (`/auth/users*`), config AD (`/auth/ad-configs*`, test/sync/logs), settings auth (`GET /auth/settings`).
- `app/api/admin.py` (prefix `/admin/users`): CRUD groupes (`/groups*`), rôles (`/roles*`), permissions (`/permissions*`), users admin (`/admin/users*`), affectations user-role / group-role / role-permission.
- `app/api/deps.py`: dépendances `get_current_user`, `get_current_active_user`, `require_admin`, `require_permission`, `require_any_permission`, `require_all_permissions`, `require_module_enabled`, `get_optional_user`, SSO/CSRF helpers.

## Services / composants clés
- Backend: `app/services/auth.py` (hash bcrypt_sha256, JWT access/refresh, auth locale/AD/SSO, provisioning utilisateur AD), `app/services/rbac.py` (résolution permissions via rôles directs + groupes, assignations), `app/services/ad.py` (intégration AD), `app/services/admin.py` (logique admin users/roles/groups).
- Modèles: `app/models/user.py`, `app/models/rbac.py`, `app/models/ad_integration.py`.
- Frontend: `src/public/js/pages/LoginPage.js`, `RegisterPage.js`, `ProfilePage.js`, `UsersPage.js`, `RolesPage.js`, `GroupsPage.js`, `PermissionsPage.js`.

## Dépendances
- DB SQLAlchemy async (`app/db/session.py`), config `app/core/config.py`.
- AD/LDAP (`ldap3`) pour SSO/AD sync.
- JWT (`python-jose`), mots de passe (`passlib`).
- Audit via `app/services/audit.py` (logs login/assignations).

## Problèmes / risques / dettes
- **Surface d'auth étendue**: logique auth dupliquée/répartie entre `api/auth.py`, `api/admin.py` et `services/auth.py` (gestion users présente côté auth et côté admin) -> risque d'incohérence de règles.
- **SSO/CSRF complexe**: `deps.py` implémente double-submit CSRF + confiance proxy; tout changement proxy/header peut ouvrir un bypass ou casser le login (zone sensible).
- **Contrôle module au niveau dépendance**: `require_module_enabled` lit la DB à chaque requête; pas de cache visible -> coût et couplage fort au statut module.
- **Gestion erreurs AD/JWT**: plusieurs retours `None`/exceptions génériques (vu dans `auth.py`) peuvent masquer la cause réelle (diagnostic difficile).
- **Dette legacy**: coexistence de rôles simples (`UserRole`) et RBAC riche (rôles/groupes/permissions) dans `models/user.py` / schémas.

## Recommandations concrètes
1. Unifier la gestion utilisateurs admin (une seule source: `admin` ou `auth`) et déprécier les endpoints redondants.
2. Ajouter tests d'intégration SSO/CSRF (cookie absent/mismatch, proxy non fiable, header forgé).
3. Documenter le contrat de confiance proxy (headers requis, IP trusted) dans `docs/` et valider au démarrage.
4. Introduire un cache court pour `require_module_enabled` et centraliser la résolution des permissions.
5. Plan de migration pour retirer le champ/enum rôle legacy au profit RBAC.

## Priorité
- **P1** (sécurité/auth = critique, mais module existant et structuré).

## Tests existants / manquants
- Existants: `tests/test_auth.py`, `tests/test_rbac_effective_permissions.py`, `tests/test_role_crud.py`, `tests/test_admin_users.py`, `tests/test_ad_config.py`, `tests/test_ad_config_edge.py`, `tests/test_ad_config_flow.py`, `tests/test_ad_sync.py`, `tests/test_security_fixes.py`.
- Manquants: tests bout-en-bout SSO Kerberos réel/proxy, tests de charge sur résolution permissions, tests de non-régression sur endpoints users dupliqués (`/auth/users` vs `/admin/users`).
