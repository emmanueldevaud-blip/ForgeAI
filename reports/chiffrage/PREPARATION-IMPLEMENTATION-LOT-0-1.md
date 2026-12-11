# Préparation d'implémentation — Lots 0 & 1 (Chiffrage)

**Statut** : analyse/préparation documentaire uniquement. **Aucun code applicatif modifié, aucune migration créée/exécutée, aucune config/.env modifié, aucune modification DB, aucun commit/push/deploy.**
**Date** : 2026-12-11
**Autorisation portée** : préparation documentaire Lots 0-1 seulement. **Aucun développement démarré.**

## 1. Décisions définitives intégrées
1. Code module technique conservé : `quoting`. Nom métier : « Chiffrage ». Route : `/chiffrage`. Permissions : `chiffrage.*`.
2. Route frontend : `/chiffrage`.
3. Préfixe tables : `chiffrage_*`.
4. Changement de typologie interdit dès qu'un budget ou une version existe.
5. Modèle minimal `chiffrage_versions` inclus dès Lot 1.
6. Stockage futur imports : `data/chiffrage/imports/` (réutilisation mécanisme existant, sans modif `.env`).
7. Mapping nomenclature : zone 30 = LOGEMENT ; zone 60 = SALLE_DE_CULTE ; zone 61 conservée non créable MVP.

## 2. Références existantes à `quoting` (inventaire réel) et évolution

| Fichier | Référence actuelle | Évolution prévue (Lot 0/1) | Risque |
|---|---|---|---|
| `app/modules/__init__.py` | `class QuotingModule`, `code="quoting"`, name `Chiffrage`, `route_path="/quoting"`, `component_path="Quoting"`, `required_permissions=["quoting.view"]`, enregistré dans `register_all_modules()` | Conserver `code="quoting"` + classe (ou renommer classe en `ChiffrageModule` en gardant code) ; passer `route_path="/chiffrage"`, `component_path="Chiffrage"` (ou nom retenu), `required_permissions=["chiffrage.view"]`, nav children Projets. | Casse l'ancien placeholder `/quoting` (inexistant côté route front) ; acceptable car module inactif. |
| `app/services/rbac.py` | `("quoting.view", "Consulter le chiffrage", "quoting")` | Ajouter permissions `chiffrage.*` (voir §6). Décider sort de `quoting.view` : conserver en alias de compat (déprécié) ou migrer. Recommandation : conserver `quoting.view` en seed pour compat DB/rôles existants et ajouter `chiffrage.*` ; `require_permission` Chiffrage utilisera `chiffrage.view`. | Si suppression brutale, rôles existants perdent le droit. |
| `src/public/js/components/AppShell.js` | `quoting: 'Chiffrage'` (2 occurrences icône/label maps) | Ajouter/aligner clé `chiffrage` (et garder `quoting` si présent pour compat). | Cosmétique. |
| `src/public/js/components/UserForm.js` | `"quoting.view"` dans liste permissions | Ajouter `chiffrage.view` (+ autres `chiffrage.*` utiles) ; garder `quoting.view` temporairement ou le masquer. | UI admin permissions. |
| `src/public/js/pages/ModulePlaceholder.js` | `quoting: { name: 'Chiffrage', icon: 'calculator', description: 'Gestion des chiffrages et devis' }` | Ajouter entrée `chiffrage` (et/ou conserver `quoting`). | Placeholder. |
| DB `modules` (données runtime) | ligne possible `code='quoting'` | **Aucune migration destructive**. Le sync registre met à jour nom/route/permissions/status selon logique existante (`_sync_module_statuses`). Vérifier comportement de sync sur champs modifiés. | Si status inactif en DB et registre change, sync peut réactiver selon règle existante (à confirmer en test). |
| DB `permissions/role_permissions` | permission `quoting.view` potentiellement assignée | Ne pas supprimer. Ajouter nouvelles permissions. Migration de rôles optionnelle (script de mapping) — **à traiter en migration additive de données si nécessaire**. | Rôles admin doivent recevoir `chiffrage.*`. |

**Aucune autre référence `quoting` trouvée** dans `app/`, `src/`, `tests/`, `alembic/` (recherche `Select-String`).

## 3. Conséquences du maintien du code module `quoting`
- **Registre/DB** : la clé stable reste `quoting` (Unique sur `modules.code`). Le `ModuleInfo.code` ne change pas. Les `route_path`, `name`, `required_permissions`, `component_path` peuvent évoluer.
- **Activation** : `require_module_enabled("quoting")` restera le garde-module (cohérent avec le code). Ne pas introduire `require_module_enabled("chiffrage")` tant que le code DB est `quoting`.
- **Navigation** : `get_navigation_items()` renverra route `/chiffrage` ; le menu affichera le nom « Chiffrage ». Le module reste filtré par `chiffrage.view` (nouvelle permission) côté nav, avec décision compat `quoting.view`.
- **Compat** : conserver `quoting.view` en permission connue évite de casser les rôles existants ; le module requiert `chiffrage.view` (nouveau standard). Prévoir seed qui attribue `chiffrage.*` aux rôles qui ont `quoting.view` / admin.
- **Frontend** : route `/chiffrage` (nouvelle). Pas d'ancienne route `/quoting` à supporter sauf si déjà bookmarkée (module inactif aujourd'hui) ; option : alias redirect `/quoting` -> `/chiffrage`.

## 4. Compatibilité registre / activation DB / navigation

| Point | Comportement actuel (vérifié) | Action Lot 0/1 |
|---|---|---|
| Déclaration module | `QuotingModule` enregistré dans `register_all_modules()` | Modifier la déclaration (même code `quoting`) |
| Sync DB | `_sync_module_statuses` au startup | Vérifier qu'il met à jour les métadonnées sans casser status ; test en dev |
| Activation | `modules.status` en DB, géré via API modules/admin | Lot 1 nécessite module actif pour tests manuels ; ne pas forcer en prod |
| Garde API | `Depends(require_module_enabled("quoting"))` | Utiliser `"quoting"` partout |
| Nav | `get_navigation_items()` + permissions | Retourner enfant « Projets » (`/chiffrage/projects`) ; gate sur `chiffrage.view` (ou `*`) |
| Front router | `app-erp.js` mappe routes -> pages | Ajouter routes `/chiffrage`, `/chiffrage/projects`, `/chiffrage/projects/:id` |
| Placeholder | `ModulePlaceholder.js` | Remplacer par vraies pages ou garder fallback |

## 5. Modèles / relations / contraintes / index (Lot 1)

### 5.1 `chiffrage_projects`
- `id` PK
- `reference` String(50) nullable, unique (`uq_chiffrage_projects_reference`)
- `name` String(255) not null
- `typology` String(20) not null (valeurs actives création: `LOGEMENT`,`SALLE_DE_CULTE`)
- `building_id` FK `buildings.id` SET NULL nullable
- `site_id` FK `sites.id` SET NULL nullable
- `location_country` String(100), `location_region` String(100), `location_city` String(120), `site_name` String(255)
- `reference_year` Integer
- `study_phase` String(50)
- `land_area_m2` Numeric(12,2), `building_area_m2` Numeric(12,2), `floor_area_m2` Numeric(12,2)
- `currency_code` String(3) not null default `EUR`
- `description` Text
- `status` String(20) not null default `active`
- `created_by` FK `users.id` SET NULL, `updated_by` FK `users.id` SET NULL
- `created_at/updated_at` DateTime(tz)
- Index : `ix_chiffrage_projects_typology`, `ix_chiffrage_projects_status`, `ix_chiffrage_projects_name`, `ix_chiffrage_projects_building_id`, `ix_chiffrage_projects_site_id`.

### 5.2 `chiffrage_project_housing` (1-1)
- `project_id` PK FK `chiffrage_projects.id` ON DELETE CASCADE
- `housing_units_count` Integer nullable
- `total_habitable_area_m2` Numeric(12,2) nullable
- `buildings_count` Integer nullable
- `housing_type` String(50) nullable

### 5.3 `chiffrage_project_worship` (1-1)
- `project_id` PK FK `chiffrage_projects.id` ON DELETE CASCADE
- `seating_capacity` Integer nullable
- `main_hall_area_m2` Numeric(12,2) nullable
- `annex_areas_m2` Numeric(12,2) nullable

### 5.4 `chiffrage_budgets`
- `id` PK
- `project_id` FK `chiffrage_projects.id` ON DELETE CASCADE not null index
- `name` String(150) not null
- `phase` String(50) nullable
- `status` String(20) not null default `active`
- `notes` Text
- audit
- Index : `ix_chiffrage_budgets_project_id`, `ix_chiffrage_budgets_status`.

### 5.5 `chiffrage_versions` (squelette minimal Lot 1)
- `id` PK
- `budget_id` FK `chiffrage_budgets.id` ON DELETE CASCADE not null
- `project_id` FK `chiffrage_projects.id` ON DELETE CASCADE not null
- `version_number` Integer not null
- `label` String(150)
- `source_type` String(30) not null default `manual`
- `import_batch_id` Integer nullable (FK future `chiffrage_import_batches.id` SET NULL — **FK différée au Lot 3** pour éviter dépendance table inexistante)
- `status` String(20) not null default `draft`
- `is_baseline` Boolean not null default false
- `value_date` Date
- `currency_code` String(3)
- `total_excl_inflation` Numeric(16,2), `total_inflation` Numeric(16,2), `total_incl_inflation` Numeric(16,2)
- `comment` Text
- `created_by` FK `users.id` SET NULL, `validated_by` FK `users.id` SET NULL
- `created_at`, `validated_at`, `updated_at`
- Contraintes : `UniqueConstraint('budget_id','version_number', name='uq_chiffrage_versions_budget_number')`
- Index : `ix_chiffrage_versions_project_id`, `ix_chiffrage_versions_budget_id`, `ix_chiffrage_versions_baseline` (`project_id`,`is_baseline`).

**Règles service (préparées, appliquées quand endpoints version exposés)** : baseline => version validée ; 1 baseline active/projet ; validée immuable.

## 6. Découpage migrations additives (prévues, non créées)

1. **`YYYYMMDD_0001_chiffrage_lot1_projects_budgets_versions.py`** (additive)
   - create table `chiffrage_projects`
   - create table `chiffrage_project_housing`
   - create table `chiffrage_project_worship`
   - create table `chiffrage_budgets`
   - create table `chiffrage_versions`
   - indexes/uniques/FK
   - downgrade : drop dans l'ordre inverse (tables nouvelles uniquement)

2. **`YYYYMMDD_0002_chiffrage_rbac_permissions.py`** (additive, données) — *si le projet gère les permissions par migration ; sinon seed service*
   - insérer permissions `chiffrage.view/create/update/archive` (+ `validate/baseline/import/compare/referential.*` anticipées ou au fil des lots)
   - attribuer aux rôles admin/superadmin selon modèle existant
   - ne pas supprimer `quoting.view`
   - **vérifier le pattern réel avant création** (certaines permissions sont seedées au runtime via `seed_default_rbac`).

**Recommandation** : Lot 1 = migration schéma + mise à jour seed RBAC dans le code de seed (pattern existant) plutôt que migration data fragile, sauf si le projet a déjà des migrations de permissions.

## 7. Endpoints / schémas / RBAC

### 7.1 Endpoints (Lot 1)
| Méthode | Path | Garde module | Permission | Action |
|---|---|---|---|---|
| GET | `/chiffrage/projects` | `quoting` | `chiffrage.view` | liste filtres/pagination |
| POST | `/chiffrage/projects` | `quoting` | `chiffrage.project.create` | créer (typologie active) |
| GET | `/chiffrage/projects/{project_id}` | `quoting` | `chiffrage.view` | détail |
| PUT | `/chiffrage/projects/{project_id}` | `quoting` | `chiffrage.project.update` | modifier (typologie lock si budget/version) |
| POST | `/chiffrage/projects/{project_id}/archive` | `quoting` | `chiffrage.project.archive` | archiver/restaurer |
| GET | `/chiffrage/projects/{project_id}/budgets` | `quoting` | `chiffrage.view` | liste budgets |
| POST | `/chiffrage/projects/{project_id}/budgets` | `quoting` | `chiffrage.project.update` | créer budget |
| PUT | `/chiffrage/budgets/{budget_id}` | `quoting` | `chiffrage.project.update` | modifier budget |

### 7.2 Schémas Pydantic (à créer)
- `ChiffrageProjectBase/Create/Update/Response/ListResponse`
- `ChiffrageHousingDetail` / `ChiffrageWorshipDetail` (nested)
- `ChiffrageBudgetCreate/Update/Response/ListResponse`
- `ChiffrageVersionResponse` (lecture seule squelette, Lot 1 minimal)
- Validators : `typology in {'LOGEMENT','SALLE_DE_CULTE'}` ; surfaces/compteurs >=0 ; `currency_code` len 3 ; détail cohérent avec typologie.

### 7.3 RBAC
- Ajouter permissions dans seed RBAC (service) + éventuellement en migration data selon convention réelle.
- Admin/superadmin reçoivent `chiffrage.*`.
- Conserver `quoting.view` existant.

## 8. Frontend / intégration

### 8.1 Fichiers (dev futur)
- `src/public/js/services/chiffrageApi.js`
- `src/public/js/pages/ChiffrageProjectsPage.js`
- `src/public/js/pages/ChiffrageProjectDetailPage.js`
- Mise à jour : `src/public/js/app-erp.js` (imports + routes), `src/public/js/components/AppShell.js` (label/icône), `src/public/js/components/UserForm.js` (permissions), `src/public/js/pages/ModulePlaceholder.js` (clé chiffrage).

### 8.2 Routes app-erp
- `/chiffrage` -> redirect/liste projets (module `quoting`, permission `chiffrage.view`)
- `/chiffrage/projects` -> liste
- `/chiffrage/projects/:id` -> détail

### 8.3 Nav module
`QuotingModule.get_navigation_items()` retourne enfant « Projets » (route `/chiffrage/projects`) si permission.

## 9. Tests / critères d'acceptation

### 9.1 Tests backend
- `tests/test_chiffrage_projects.py` (nouveau, futur) : création LOGEMENT, création SALLE_DE_CULTE, refus typologie invalide, référence unique, archive, list filtres, module disabled 403, permission 403, budget CRUD, refus changement typologie si budget existe.
- Migration smoke (upgrade).

### 9.2 Tests frontend
- `node --check` sur JS modifiés.
- Manuel : nav visible quand module actif + permission ; création 2 typologies ; champs conditionnels ; pas d'autre typologie ; fiche + budgets.

### 9.3 Critères d'acceptation Lot 0/1
- Module `quoting` affiché comme « Chiffrage » route `/chiffrage`.
- Permissions `chiffrage.*` opérationnelles.
- Projet LOGEMENT/SALLE_DE_CULTE créable ; autres typologies refusées.
- Changement typologie refusé si budget/version existe.
- Budget créable/rattaché.
- `chiffrage_versions` table présente (squelette).
- Aucune régression modules existants.

## 10. Risques / points à vérifier avant dev
- **Seed RBAC réel** : confirmer où les permissions sont persistées (seed service vs migration) pour ne pas dupliquer.
- **Sync module status** : comportement quand `required_permissions` change sur module existant inactif.
- **Nommage contrainte unique référence nullable** (MySQL comportement).
- **Routes frontend** : structure exacte du router `app-erp.js` pour routes paramétrées (`:id`).
- **Admin UI permissions** : liste statique dans `UserForm.js` à compléter.
- **Pas de collision** avec ancien `quoting.view` (rôles existants).

## 11. Plan d'exécution détaillé (pour autorisation future, non exécuté)

1. **Préflight** : confirmer arbitrage 11.1=C appliqué ; relire références `quoting`.
2. **Migration 0001** (additive) : créer 5 tables + index.
3. **Modèles** : `app/models/chiffrage.py` + export `__init__`.
4. **Schemas** : `app/schemas/chiffrage.py`.
5. **Service** : `app/services/chiffrage.py` (CRUD + validations).
6. **API** : `app/api/chiffrage.py` + include router dans `app/main.py`.
7. **Module/RBAC** : adapter `QuotingModule` (code `quoting`) + seed permissions.
8. **Frontend** : `chiffrageApi.js`, pages projets/liste/detail, routes `app-erp.js`, AppShell/UserForm/ModulePlaceholder.
9. **Tests** : pytest ciblé + `node --check` + smoke manuel.
10. **Bilan** : diff, risques, pas de commit/push/deploy sans feu vert.

**Fichiers qui seraient concernés (dev futur)** : `app/modules/__init__.py`, `app/services/rbac.py`, `app/models/chiffrage.py`, `app/models/__init__.py`, `app/schemas/chiffrage.py`, `app/services/chiffrage.py`, `app/api/chiffrage.py`, `app/api/__init__.py` (si nécessaire), `app/main.py`, `alembic/versions/YYYYMMDD_0001_chiffrage_lot1_*.py`, `src/public/js/app-erp.js`, `src/public/js/services/chiffrageApi.js`, `src/public/js/pages/ChiffrageProjectsPage.js`, `src/public/js/pages/ChiffrageProjectDetailPage.js`, `src/public/js/components/AppShell.js`, `src/public/js/components/UserForm.js`, `src/public/js/pages/ModulePlaceholder.js`, `tests/test_chiffrage_projects.py`.

**Aucune de ces modifications n'est faite.** 

## 12. Demande d'autorisation (prochaine étape)
J'attends ton **autorisation explicite** pour démarrer le développement Lot 0/1 (ou pour un sous-périmètre). Sans autorisation : aucune action de code/migration/config/DB/commit/push/deploy.

---
**Addendum de vérification (2026-12-11)** : voir ADDENDUM-VERIFICATION-LOT-0-1.md (RBAC/sync registre/routage vérifiés ; corrections de plan et critères de validation).
