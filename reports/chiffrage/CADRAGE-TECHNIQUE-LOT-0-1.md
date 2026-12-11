# Cadrage technique détaillé — Lots 0 & 1 (Module Chiffrage)

**Statut** : analyse/documentation uniquement. **Aucun code applicatif modifié, aucune migration créée/exécutée, aucune config/.env modifié, aucun commit/push/deploy.**
**Date** : 2026-12-11
**Périmètre autorisé** : Lots 0-1 uniquement (cadrage). **Les Lots 0/1 ne sont pas démarrés.**

## 0. Décisions métier déjà verrouillées (à respecter)
- Typologies actives MVP : `LOGEMENT` et `SALLE_DE_CULTE` uniquement.
- Zone 60 « Salle du Royaume » = seule typologie active « Salle de culte » au MVP. Zone 61 conservée en référentiel, non sélectionnable à la création.
- Codes/libellés nomenclature Excel conservés (y compris zones hors périmètre) ; distinction commun/spécifique.
- Baseline = **version validée** (pas budget), unique par projet, jamais remplacée automatiquement ; version validée immuable ; correction = nouvelle version.
- Import : formules/cached/imported/statut/anomalie conservés ; jamais de 0 silencieux sur formule non résolue.
- Comparabilité contrôlée (typologie/devise/unité/périmètre) ; modèle standards anticipe périmètres/unités.
- MVP = Lots 0-5 + comparaison baseline/version + multi-projets (Lot 7 partiel). Ce cadrage ne couvre que 0-1.

## 1. Patterns techniques existants vérifiés (réutilisation)

| Zone | Pattern vérifié (existant) | Référence vérifiée |
|---|---|---|
| Registre modules | `BaseModule` + `ModuleInfo` + `module_registry.register()` ; nav via `get_navigation_items(user_permissions)` ; sync DB au startup | `app/core/module_registry.py`, `app/modules/__init__.py` |
| Activation module | `require_module_enabled(*codes)` lit `modules.status` en DB (source de vérité) | `app/api/deps.py` |
| RBAC | `require_permission(code)`, `require_any_permission`, `require_all_permissions` ; `RBACService` | `app/api/deps.py` |
| API | FastAPI router, préfixe `/...`, tags, dépendances `Depends(require_*)` | `app/api/intendance.py`, `app/api/maintenance.py` |
| Modèles | SQLAlchemy async, `Base`, `Mapped/mapped_column`, FK, `Index`, `UniqueConstraint`, `server_default=func.now()`, relations | `app/models/intendance_expense.py` |
| Schemas | Pydantic v2, `Create/Update/Response/ListResponse`, `from_attributes=True` | `app/schemas/*` |
| Migrations | Alembic, nommage `YYYYMMDD_NNNN_description.py`, additive (ex. 20261208_*) | `alembic/versions/*` |
| Frontend | Vanilla JS ES modules, pages `*Page.js`, services `*Api.js`, bootstrap/routes dans `app-erp.js`, `?v=` cache-busters | `src/public/js/app-erp.js` |
| UI | Table/Modal/ConfirmDialog/Toast/DataState | `src/public/js/components/*` |
| Import | batch/staging/fingerprint/anomalies/validation avant intégration (pattern Intendance) | `app/services/intendance_expense.py`, modèles correspondants |

**Constat important (dépôt réel)** : un module `QuotingModule` existe déjà (`code="quoting"`, name "Chiffrage", route `/quoting`, `INACTIVE`, required `quoting.view`) dans `app/modules/__init__.py`. Il n'y a pas de router/modèles `chiffrage` dédiés.

## 2. Arbitrage Lot 0 — identité du module (décision requise)

### Option A (recommandée) — Réutiliser le code module existant `quoting`
- Garder `code="quoting"` (déjà présent en DB/registre), renommer/faire évoluer l'intention vers le module Chiffrage de construction (ou conserver le code technique historique), changer route cible vers `/chiffrage` (ou alias) et permissions.
- **+** Pas de collision de registre ; évite 2 modules "Chiffrage". **-** Code technique `quoting` ≠ libellé métier "Chiffrage construction" ; dette de nommage.

### Option B — Nouveau code `chiffrage`
- Créer `code="chiffrage"`, route `/chiffrage`, permissions `chiffrage.*` ; désactiver/supprimer la sémantique `quoting`.
- **+** Clair et aligné métier. **-** Coexistence avec `QuotingModule` existant (conflit nom "Chiffrage", route/ordre à trancher) ; nécessite décision sur le module `quoting` inactif.

### Option C — Réutiliser `quoting` comme code technique mais exposer `/chiffrage` + nom "Chiffrage (coûts)" et migrer permissions vers `chiffrage.*` progressivement
- Compromis : stabilité code module, clarté UI/permissions.
- **+** Transition sûre. **-** légèrement hybride.

**Recommandation** : **Option C** (code module = `quoting` conservé pour compat registre/DB, nom UI "Chiffrage", route `/chiffrage` ou `/quoting` redirigée, permissions métier nouvelles `chiffrage.*` + alias lecture si besoin). À valider.

## 3. Modèles SQLAlchemy (Lot 1) — proposition

> Nommage proposé : tables `chiffrage_*` (métier) même si code module = `quoting` (à confirmer). Base `app.db.session.Base`.

### 3.1 `ChiffrageProject` (`chiffrage_projects`)
- `id` PK int
- `reference` String(50) unique nullable, index
- `name` String(255) not null, index
- `typology` String(20) not null, index (`LOGEMENT`|`SALLE_DE_CULTE`) — **validation service obligatoire** (pas d'autres valeurs en création)
- `building_id` FK `buildings.id` SET NULL nullable, index
- `site_id` FK `sites.id` SET NULL nullable, index
- `location_country/region/city/site_name` String(120) nullable
- `reference_year` Integer nullable
- `study_phase` String(50) nullable
- `land_area_m2` / `building_area_m2` / `floor_area_m2` Numeric(12,2) nullable
- `currency_code` String(3) default `EUR` not null
- `description` Text nullable
- `status` String(20) default `active` not null (`draft|active|archived`)
- `created_by` / `updated_by` FK `users.id` SET NULL
- `created_at` / `updated_at` DateTime(tz) server_default now / onupdate
- Relations : `housing_detail` (1-1), `worship_detail` (1-1), `budgets` (1-n), `building`, `site`.

Contraintes : `UniqueConstraint('reference')` (via unique index nullable), `CheckConstraint` possible mais portable à valider MySQL/SQLite ; préférence validation service + enum applicatif.

### 3.2 `ChiffrageProjectHousing` (`chiffrage_project_housing`)
- `project_id` PK + FK `chiffrage_projects.id` ON DELETE CASCADE
- `housing_units_count` Integer nullable (>=0)
- `total_habitable_area_m2` Numeric(12,2) nullable
- `buildings_count` Integer nullable
- `housing_type` String(50) nullable

### 3.3 `ChiffrageProjectWorship` (`chiffrage_project_worship`)
- `project_id` PK + FK `chiffrage_projects.id` ON DELETE CASCADE
- `seating_capacity` Integer nullable (>=0)
- `main_hall_area_m2` Numeric(12,2) nullable
- `annex_areas_m2` Numeric(12,2) nullable

### 3.4 `ChiffrageBudget` (`chiffrage_budgets`)
- `id` PK
- `project_id` FK `chiffrage_projects.id` CASCADE, index, not null
- `name` String(150) not null
- `phase` String(50) nullable
- `status` String(20) default `active`
- `notes` Text nullable
- audit fields
- Relation : `versions` (1-n)

> Pas de `is_baseline` sur budget (règle verrouillée : baseline = version validée).

### 3.5 `ChiffrageVersion` (`chiffrage_versions`) (modèle posé Lot 1, usage complet Lot 3/4)
- `id` PK
- `budget_id` FK CASCADE index, `project_id` FK CASCADE index (dénormalisé)
- `version_number` Integer not null
- `label` String(150)
- `source_type` String(30) (`excel_import|manual|copy`)
- `import_batch_id` FK nullable unique
- `status` String(20) (`draft|validated|superseded|rejected`)
- `is_baseline` Boolean default False not null
- `value_date` Date nullable
- `currency_code` String(3)
- `total_excl_inflation/total_inflation/total_incl_inflation` Numeric(16,2) nullable
- `comment` Text
- audit/validation fields
- Contraintes : `UniqueConstraint('budget_id','version_number')` ; index `(project_id,is_baseline)`.

Règles service (Lot 4 mais à prévoir) : baseline seulement si `validated`; une seule baseline active par projet ; version validée immuable.

### 3.6 Tables Lot 1 minimales vs préparées
Lot 1 peut créer physiquement : `chiffrage_projects`, `chiffrage_project_housing`, `chiffrage_project_worship`, `chiffrage_budgets`, `chiffrage_versions` (squelette) + éventuellement `chiffrage_version_parameters` (vide) si on veut éviter migration ultérieure ; sinon version/parameters/lines en Lot 3/4. **Recommandation** : Lot 1 = projets + budgets + versions (squelette) uniquement ; lines/import/parameters en Lots 3/4.

## 4. Migrations additives envisagées (non créées)

- `YYYYMMDD_0001_create_chiffrage_project_tables.py`
  - create `chiffrage_projects`
  - create `chiffrage_project_housing`
  - create `chiffrage_project_worship`
  - create `chiffrage_budgets`
  - create `chiffrage_versions` (squelette)
  - index/FK/unique listés ci-dessus
- Migration séparée (si Option B/C retenue pour permissions) : seed/ajout permissions RBAC selon mécanisme existant (vérifier table/seed réel avant implémentation).
- **Additif uniquement**. Downgrade = drop tables créées (acceptable car nouvelles tables) ; aucune suppression de données existantes.

Risque à vérifier avant écriture : conventions de nommage de contraintes/index sur MySQL (longueur) ; cohérence avec Alembic existant.

## 5. Endpoints API & permissions RBAC (Lot 1)

### 5.1 Permissions proposées
- `chiffrage.view`
- `chiffrage.project.create`
- `chiffrage.project.update`
- `chiffrage.project.archive`
- (Lot suivants) `chiffrage.import`, `chiffrage.version.validate`, `chiffrage.version.baseline`, `chiffrage.compare`, `chiffrage.referential.view/manage`, `chiffrage.standard.manage`

**Point à vérifier** : mécanisme réel de seed RBAC (tables `permissions/role_permissions`, service seed). Les modules existants déclarent `required_permissions` mais le seed/stockage doit être confirmé.

### 5.2 Endpoints Lot 1
| Méthode | Endpoint | Perm | Notes |
|---|---|---|---|
| GET | `/chiffrage/projects` | `chiffrage.view` | filtres `typology,status,q,reference_year,study_phase` |
| POST | `/chiffrage/projects` | `chiffrage.project.create` | typologie active uniquement |
| GET | `/chiffrage/projects/{id}` | `chiffrage.view` | inclut détail typologie |
| PUT | `/chiffrage/projects/{id}` | `chiffrage.project.update` | pas de changement de typologie si versions existent (règle à confirmer) |
| POST | `/chiffrage/projects/{id}/archive` | `chiffrage.project.archive` | toggle archive |
| GET | `/chiffrage/projects/{id}/budgets` | `chiffrage.view` | liste budgets |
| POST | `/chiffrage/projects/{id}/budgets` | `chiffrage.project.update` | créer budget |
| PUT | `/chiffrage/budgets/{id}` | `chiffrage.project.update` | modifier budget |

Tous derrière `require_module_enabled("quoting" ou "chiffrage")` selon décision identifiant module.

### 5.3 Schémas Pydantic
- `ProjectCreate/Update/Response/ListResponse`, `BudgetCreate/Update/Response`.
- Validation : typologie dans {LOGEMENT,SALLE_DE_CULTE} ; surfaces >=0 ; `housing_units_count`/`seating_capacity` >=0 ; devise 3 chars.
- Réponse projet inclut bloc `housing_detail` ou `worship_detail` selon typologie.

## 6. Frontend Lot 1 (écrans)

| Écran | Route | Contenu |
|---|---|---|
| Liste projets | `/chiffrage/projects` | Table + filtres + bouton Nouveau |
| Création/édition | modal ou page dédiée | formulaire commun + bloc conditionnel typologie |
| Fiche projet | `/chiffrage/projects/:id` | synthèse, caractéristiques, onglet budgets/versions (vide MVP1) |

Fichiers à prévoir (dev futur) : `services/chiffrageApi.js`, `pages/ChiffrageProjectsPage.js`, `pages/ChiffrageProjectDetailPage.js` (ou page unique). Enregistrement routes dans `app-erp.js` + import dynamique. Cache-buster `?v=`.

**Nav** : entrée module dans `modules/__init__.py` + `get_navigation_items()` (au minimum Projets ; Imports/Référentiel/Comparaison ajoutés aux lots suivants).

## 7. Validations métier (Lot 1)
- Typologie création ∈ {LOGEMENT, SALLE_DE_CULTE} uniquement.
- Référence unique si fournie.
- Surfaces/compteurs >= 0.
- Si typologie LOGEMENT : accepter champs housing ; ignorer/refuser worship_detail.
- Si typologie SALLE_DE_CULTE : inverse.
- Archivage interdit si règle future de blocage ? (non requis) ; autorisé.
- Changement de typologie : **déconseillé/interdit si budgets/versions existent** (à confirmer) ; sinon mise à jour des détails 1-1.
- Permissions/module enabled contrôlés API.

## 8. Dépendances avec modules existants
- `buildings/sites` : FK optionnelle (lecture seule, pas de couplage fort).
- `users` : FK audit.
- `modules/RBAC` : enregistrement module + permissions.
- `app-erp.js` / router : ajout routes.
- Aucun impact sur Intendance/Maintenance/CM/Photos existants.
- Conflit nominal à traiter : `QuotingModule` existant (code `quoting`, name Chiffrage).

## 9. Tests à prévoir (dev futur)
### Backend
- Unitaires service : validation typologie active, unicité référence, cohérence bloc typologie, refus typologie hors MVP.
- API intégration : CRUD projet, archive, permissions 403, module disabled 403, liste filtrée, budget CRUD.
- Migration : upgrade head sur base test (additive).

### Frontend
- `node --check` des nouveaux JS.
- Tests manuels : création LOGEMENT/SALLE_DE_CULTE, champs conditionnels, liste, fiche, archive.
- Vérif nav module activé/désactivé.

### Non-régression
- Smoke `/health`, login, modules existants.

## 10. Risques techniques
1. **Conflit `QuotingModule` / `quoting` existant** (nom "Chiffrage" déjà pris dans registre) — décision requise.
2. **Permissions `chiffrage.*` non seedées** => 403/menus invisibles. Doit suivre mécanisme RBAC réel.
3. **Convention de nommage code module** (code vs route vs table prefix) à figer avant migration.
4. **Changement de typologie projet** avec données liées (à interdire ou gérer).
5. **SQLite tests vs MySQL prod** : contraintes/checks/enum à tester.
6. **Cache frontend** : bump `app-erp.js` + imports versionnés.
7. **Pas de suppression destructive** : migration additive uniquement.

## 11. Décisions nécessitant ton arbitrage (avant tout dev)
1. **Identité module** : Option A/B/C pour `quoting` existant vs nouveau `chiffrage` (recommandation C).
2. **Route** : `/chiffrage` (métier) ou conserver `/quoting` (technique) ?
3. **Préfixe tables** : `chiffrage_*` confirmé ?
4. **Changement de typologie** après création : interdit dès qu'un budget/version existe (recommandé) ou autorisé avec migration des détails ?
5. **Lot 1 inclut `chiffrage_versions` squelette** ou seulement projets+budgets ?
6. **Emplacement stockage fichiers import (Lot 3, mais à anticiper)** : sous `data/chiffrage/imports/` via config existante ? (sans modif `.env` maintenant)
7. **Zone 30 Résidence** : conservée en référentiel (oui) — confirmée comme base mapping LOGEMENT côté nomenclature interne (sans exposer une typologie “Résidence” séparée en création).

## 12. Conclusion
Le Lot 1 est techniquement cadrable en réutilisant les patterns existants (registry, RBAC, FastAPI, SQLAlchemy, Alembic additive, UI vanilla). Le **seul point bloquant de conception** est l'identité du module face au `QuotingModule` (`quoting`, inactif, déjà nommé "Chiffrage") présent dans le registre.

**Attente** : ton arbitrage sur les points 11.1 à 11.7, puis autorisation explicite avant tout développement.