# Module Dashboard / Admin UI

## Rôle
- Dashboard principal (widgets) et navigation pilotée par modules.
- Administration UI/config: modules, paramètres SMTP/Meta/AI, gestion utilisateurs/RBAC (UI), supervision/audit.

## Routes/API principales
- `app/api/dashboard.py` (prefix `/dashboard`): `GET /dashboard/widgets`, `GET /dashboard/widgets/{widget_id}`.
- `app/api/modules.py` (prefix `/modules`): listing modules (`/`, `/available`, `/active`, `/enabled`), navigation (`/navigation`), sync/enable/disable/dashboard/config/permissions.
- `app/api/admin.py` (`settings_router`, prefix `/admin/settings`): SMTP (`GET/PUT/POST /admin/settings/smtp*`), Meta (`GET/PUT/POST /admin/settings/meta*`), paramètres AI (endpoints dans le même routeur, voir code).
- `app/api/audit.py` (prefix `/admin/audit-logs`): `GET /admin/audit-logs`, `/filter-values`, `/{log_id}`.

## Services / composants clés
- Backend: `app/services/dashboard.py`, `app/services/dashboard_widgets.py`, `app/services/modules.py`, `app/services/config_modules.py`, `app/services/admin.py`, `app/services/audit.py`.
- Frontend: `src/public/js/pages/DashboardPage.js`, `AdministrationPage.js`, `ModulesPage.js`, `AiSettingsPage.js`, `SmtpSettingsPage.js`, `AuditPage.js`, `ModulePlaceholder.js`, `UserSettingsPage.js`.

## Dépendances
- RBAC (`settings_view/update`, `admin.access`, permissions module).
- Tables config/module (`app/models/module.py`) et audit (`app/models/audit.py`).
- Services externes: SMTP, Meta.

## Problèmes / risques / dettes
- **Admin settings monolithique**: `app/api/admin.py` mélange users RBAC + SMTP + Meta + AI settings (fichier volumineux, responsabilités mélangées).
- **Configuration en DB (ModuleConfig) peu typée**: valeurs string/boolean sérialisées manuellement -> risque d'incohérence.
- **Dashboard/widgets**: mécanisme de widgets (`dashboard_widgets.py`) à vérifier pour isolation des erreurs par widget (un widget cassé peut impacter la page).
- **Audit**: endpoints lecture seuls mais volume/logs potentiellement élevés; pagination/filtrage à sécuriser côté perf.

## Recommandations concrètes
1. Scinder `admin.py` en routeurs dédiés (`admin_users.py`, `admin_settings.py`, `admin_ai.py`, `admin_meta.py`).
2. Typage/validation centralisée des configs (schéma par clé, defaults, migration).
3. Ajouter tests de navigation/modules (enable/disable/sync/dashboard) et de rendu widgets en échec isolé.
4. Ajouter limites/pagination stricte sur audit logs et index DB adaptés.

## Priorité
- **P2** (administration transverse, dette structurelle).

## Tests existants / manquants
- Existants: `tests/test_admin_ai_settings.py`, `tests/test_admin_meta_settings.py`, `tests/test_vapid_config.py`, `tests/test_navigation.py`, `tests/test_modules_management.py` (partiel), `tests/test_audit` absent (non vu) mais audit service utilisé.
- Manquants: tests dashboard widgets, tests settings SMTP/Meta bout-en-bout, tests permissions UI admin, tests perf/pagination audit.
