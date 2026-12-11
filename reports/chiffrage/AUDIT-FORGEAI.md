# Audit ForgeAI — intégration cible du module CHIFFRAGE

## 1. Périmètre audité (lecture seule)
- Références projet : `AGENTS.md`, `README.md`, `pyproject.toml`, arborescence `app/`, `src/public/js/`, `alembic/`, `tests/`, `docs/`.
- Backend inspecté : `app/main.py`, `app/api/deps.py`, `app/core/module_registry.py`, `app/modules/__init__.py` (et exemples `maintenance.py`), `app/models/__init__.py` + modèles `administrative.py`, `intendance_expense.py`, `maintenance.py`, `buildings.py`/`housing.py` (via usages), `app/schemas/*` (maintenance/intendance), `app/services/intendance_expense.py` + `app/api/intendance.py` (pattern import Excel), `app/api/maintenance.py`.
- Frontend inspecté : structure `src/public/js` (pages/services/components/router), exemples `pages/Intendance*.js`, `pages/Maintenance*.js`, `services/*Api.js`, `app-erp.js`.
- Tests inspectés (noms) : `tests/test_intendance_expense.py`, `tests/test_maintenance_*.py`, `tests/test_buildings.py`, etc.

> Constat : aucun module/modèle/API "chiffrage" n'existe actuellement (recherche de noms dans `app/`). Le module doit être ajouté en respectant les patterns existants.

## 2. Architecture observée (réutilisable)

### 2.1 Backend
- **Stack** : FastAPI (async), SQLAlchemy 2.0 async (`AsyncSession`), Pydantic v2 schemas, Alembic migrations, MySQL (SQLite tests), JWT + RBAC.
- **Point d'entrée** : `app/main.py` enregistre les routeurs (`include_router`) et exécute le lifespan (init DB, register modules, seed RBAC, sync module statuses, background tasks). Les modules sont aussi enregistrés à l'import (`register_all_modules()`).
- **Dépendances API** (`app/api/deps.py`) : `get_current_active_user`, `require_admin`, `require_permission(code)`, `require_any_permission`, `require_all_permissions`, `require_module_enabled(*codes)`. Le contrôle module actif se base sur `modules.status` en DB (source de vérité).
- **Modèle de données** : modèles SQLAlchemy dans `app/models/*.py`, exportés par `app/models/__init__.py`; `Base` dans `app/db/session.py`. Conventions : `id` PK, horodatages `created_at/updated_at`, `is_active`/statuts, FK explicites, `UniqueConstraint`/`Index`, relations `relationship(...)`.
- **Schemas** : Pydantic dans `app/schemas/*.py` (`Create/Update/Response/ListResponse/ListParams`, `ConfigDict(from_attributes=True)`).
- **Services** : logique métier dans `app/services/*.py` (classes/services + fonctions utilitaires). Les routeurs délèguent au service.
- **Audit** : service d'audit (`app/services/audit.py`, utilisé en maintenance) et `AuditLog` modèle existent.
- **Fichiers/uploads** : stockage local contrôlé par config (ex. photos `PHOTOS_*` dans config) ; pattern d'upload via FastAPI `UploadFile` (à confirmer par module au moment du dev).

### 2.2 Système de modules (à réutiliser)
- **Registre** : `app/core/module_registry.py` (`ModuleInfo`, `BaseModule`, `ModuleRegistry`, `module_registry`). `ModuleInfo` porte code, nom, description, icône, ordre, statut, version, route_path, required_permissions, is_core, dependencies.
- **Déclaration** : un module = classe dans `app/modules/<module>.py`, instancié dans `app/modules/__init__.py::register_all_modules()`. La navigation est calculée par `get_navigation_items(user_permissions)` (supporte enfants/sous-menus, filtrage par permissions et statut des sous-modules, ex. `GestionBureauxModule`).
- **Sync DB** : `ensure_modules_registered/_sync_module_statuses` synchronise le registre vers la table `modules` (modèle `Module/ModuleConfig/ModuleStatus`).
- **Frontend** : la navigation/route côté UI est alimentée par la config module exposée par l'API modules (`/modules` côté backend). Les pages JS sont mappées par convention (`component_path` / router).

### 2.3 Patterns existants proches du besoin

#### A. Import Excel (référence principale : Intendance dépenses)
- `app/services/intendance_expense.py` : normalisation (`normalize_text/date/decimal`), parsing ligne Excel (`parse_excel_row`) avec mapping colonnes A..K, validation champ par champ, empreinte dédoublonnage `expense_fingerprint` (SHA-256) + clé métier `expense_duplicate_key`.
- `app/models/intendance_expense.py` : `ImportBatch` (référence, fichier, statut, compteurs rows_total/new/duplicate/invalid/unknown..., uploaded_by, dates) + `ImportStagedRow` (ligne, fingerprint, données brutes/normalisées, motifs d'anomalie) + entité métier `Expense` avec traçabilité (`import_reference`, champs manuels/complétude). Sites/codes comptables/aliases en référentiels.
- `app/api/intendance.py` : endpoints sous `/intendance/expenses`, protégés par `require_module_enabled(...)` + permissions `intendance.expenses.*`, upload/analyse/validation, affectations, dashboard agrégé.
- `tests/test_intendance_expense.py` existe (à prendre comme modèle de couverture).
- **À réutiliser** : principe batch de staging + fingerprint + validation avant intégration + conservation du fichier/source/référence + compteurs d'anomalies + non-écrasement (doublons détectés).

#### B. Domaine "Intendance / Bâtiments" (référence d'intégration métier)
- `gestion_bureaux` regroupe Bâtiments/Équipements/Hébergements/Volontaires/Suivi des dépenses dans la navigation. Les modèles `buildings` (Site/Building/Room/RoomType/UsageType) existent et sont déjà liés à Intendance (mapping site↔rooms).
- Le module chiffrage est métier "coûts projets construction" (transverse) : à positionner comme module dédié (pas noyé dans intendance dépenses), avec liens possibles vers bâtiments/projets.

#### C. Maintenance (référence structure CRUD + workflow)
- Modèle riche (providers/contracts/plans/work orders/parts/costs/status history/attachments) ; API REST structurée ; permissions `maintenance.*` ; schémas complets ; dashboard agrégé ; audit sur écritures.
- Bon pattern pour : listes paginées, filtres, historiques de statut, pièces jointes, RBAC par action.

#### D. RBAC / permissions / modules
- Permissions déclarées côté données (RBAC seed/migrations) et vérifiées par dépendances. Le module expose `required_permissions` et les sous-éléments filtrent la nav.
- Admin des modules (`app/api/modules.py`, `app/models/module.py`) gère activation/désactivation.

### 2.4 Frontend
- **Vanilla JS** (ES6), pas de framework. Structure : `src/public/js/pages/*.js` (écrans), `services/*Api.js` (clients API), `components/*` (Modal/Table/Toast/Sidebar/etc.), `router/router.js`, `app-erp.js` (bootstrap/navigation), `editor/*` pour cas spécifiques.
- **Conventions** : une page par vue, appels via services `fetch` centralisé (`services/api.js`), rendu DOM/HTML template strings, composants partagés (DataState, ConfirmDialog, Table, Modal). Nommage `*Page.js` / `*Api.js`.
- **Intégration** : ajouter le service API + pages + enregistrement route/navigation (selon mécanisme router/app-erp existant) + entrée module (component_path/route_path).

### 2.5 Données / migrations / tests
- **Migrations Alembic** nombreuses (`alembic/versions/*.py`) : toute nouvelle table passe par migration Alembic (non destructive). Convention de nommage horodatée visible.
- **Tests** : `pytest` async (`tests/conftest.py`). Couverture existante sur auth/admin/buildings/maintenance/intendance/domotique/etc. Les tests import Excel Intendance sont la référence pour le futur module.
- **CI/scripts** : `pyproject.toml`, `start-forgeai.ps1`, docker-compose. Pas d'outil front type npm build obligatoire pour le vanilla (hors assets présents).

## 3. Composants réutilisables pour CHIFFRAGE
- `require_permission` / `require_module_enabled` / RBACService / AuditLog.
- Registre de modules (`BaseModule`/`ModuleInfo`/`module_registry`) + `app/api/modules.py`.
- Pattern import batch/staging/fingerprint/anomalies (`intendance_expense` service+modèles+API) — à adapter au chiffrage.
- Composants UI : Table, Modal, ConfirmDialog, Toast, DataState, Sidebar/Nav, filtres.
- Modèles de référence existants : `Building/Site/Room` (localisation), `User` (auteur), `Module/ModuleConfig`.
- Gestion pièces jointes/fichiers (pattern maintenance/photos) pour conserver le fichier Excel source.
- Pagination/filtres/tri (schemas ListParams/ListResponse) et conventions API REST.

## 4. Contraintes & points d'alignement
- Respect strict `AGENTS.md` : pas de push/deploy, pas de modif `.env`/secrets, pas de migration destructive, pas de modif hors périmètre, tests après modif.
- **Ne pas créer d'architecture parallèle** : s'intégrer au registre modules, RBAC, conventions API/services/schemas/models, UI vanilla existante.
- **Séparation claire exigée** : Projets / Budgets / Versions de chiffrage / Postes analytiques / Référentiels / Standards / Comparaisons. Historique conservé.
- **Import non destructif** : jamais d'écrasement silencieux ; conserver fichier source, date import, données importées, correspondances, anomalies, historique versions.
- **Multi-typologie** (LOGEMENTS / SALLES DE CULTE) avec champs communs + spécifiques ; référentiel analytique commun.
- Nommage/encodage FR déjà présent mais parfois hétérogène (accents) : conserver l'UTF-8 propre côté nouveau code/docs.

## 5. Risques d'intégration
1. **Volume référentiel** : `Tab_Ratios` (~3634) et `Tab_article` (~1376) volumineux ; l'import initial et les lookups doivent être pensés (batch, index, pagination) — sinon lenteur UI/DB.
2. **Modélisation hiérarchie** : la hiérarchie Excel est implicite (Ar/El/Se/Lvl). Mauvaise reconstruction = totaux faux. Nécessite clé stable (code + niveau + parent) et recalcul serveur.
3. **Formules Excel complexes** : PU/Inflation/Change/Heures/MO dépendent de paramètres (territoire, taux, FTE, dates). Reproduire la règle métier doit être explicité (moteur de calcul) ; risque d'écart si approximation.
4. **Unités/périmètres hétérogènes** : comparaison €/m²/€/logement/€/place invalide si unité/périmètre incohérent → besoin de garde-fous métier.
5. **Versioning** : sans versioning strict (projet/budget/version import), risque d'écrasement ou perte de traçabilité (interdit par le besoin).
6. **Doublons import** : clé de dédoublonnage à définir (empreinte ligne + version) ; réimport du même fichier ne doit pas dupliquer silencieusement.
7. **Couplage module/navigation** : ajout module + routes front + permissions seed + migration : oubli d'un point = module invisible ou 403.
8. **Performance comparaisons** : comparaisons multi-projets/niveaux (drill-down) peuvent générer requêtes lourdes ; prévoir agrégats matérialisés ou calculs bornés.
9. **Multi-typologie** : champs spécifiques logement/salle de culte mal séparés => modèle confus ; prévoir typologie discriminante + attributs typés.
10. **Fichier source** : stockage et sécurité du fichier Excel (taille, chemin, nettoyage) à cadrer (pas de `.env` modifié sans accord).

## 6. Décisions d'architecture recommandées (préconisation)
- Créer un module dédié `chiffrage` (code registre) avec permissions `chiffrage.*` et sous-navigation (Projets, Imports, Référentiel, Standards, Comparaisons/Écarts).
- Backend : `app/models/chiffrage.py`, `app/schemas/chiffrage.py`, `app/services/chiffrage*.py`, `app/api/chiffrage.py`, `app/modules/chiffrage.py`, migration Alembic dédiée (additive).
- Frontend : `services/chiffrageApi.js` + pages `Chiffrage*Page.js` (dashboard/projets/détail/import/comparaison/standards) réutilisant Table/Modal/DataState.
- Stocker le fichier source d'import (métadonnées + chemin) et les lignes stagées avant intégration ; intégrer dans une `ChiffrageVersion` immuable après validation.
- Calcul des ratios/totaux côté service (reproductible) avec conservation des valeurs importées d'origine (colonnes "source" vs "calculé").
- Aucune migration destructive ; indexes sur codes (area/element/subelement/ratio), projet, version, typologie, date.
