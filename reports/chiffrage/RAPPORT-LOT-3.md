# Rapport — Lot 3 (plan: Lot 2 Nomenclature) + consolidation ciblée Lot 2

**Date** : 2026-12-11  
**Branche/HEAD** : `master` / `64c3e9e8` (inchangé)  
**Périmètre réalisé** : contrôles ciblés Lot 2 (import) + développement du **Lot 2 du plan = Nomenclature** (demandé comme « Lot 3 » dans la mission). Lots 4 à 9 non démarrés.

## 0. Identification du périmètre (plan)

Référence : `reports/chiffrage/PLAN-DEVELOPPEMENT.md`.
- Plan Lot 1 = Socle (déjà fait).
- Plan Lot 2 = **Nomenclature** (table + seed Data Excel + mapping typology_scope/is_active_for_creation + API lecture arborescence + UI consultation). **C'est le lot implémenté ici** (dépendance avant Lot 4).
- Plan Lot 3 = Import Excel (déjà implémenté lors de la mission précédente, nommé « Lot 2 » dans les livrables précédents). Non refait.

Le rapport est nommé `RAPPORT-LOT-3.md` conformément à la demande.

## 1. Contrôles Lot 2 réalisés (ciblés)

1. **Version rattachée projet/budget/batch** : `validate_import_batch` crée `ChiffrageVersion` avec `project_id`, `budget_id`, `import_batch_id`, `source_type=excel_import`, `is_baseline=False`. Test renforcé (`test_import_validate_creates_version_and_blocks_double_validation`) : assertions sur `project_id/budget_id/import_batch_id`.
2. **Batch conserve les infos pour matérialisation Lot 4** : `chiffrage_import_batches` conserve fichier/hash/feuille/projet/budget/statut/compteurs/métadonnées. `chiffrage_import_staged_rows` conserve `row_number/level/area_code/element_code/subelement_code/ratio_code/label_raw/option_phase/quantity_raw/unit_raw/unit_cost_raw/formula_origin/computed_value_in_file/imported_value/resolution_status/total_raw/inflation_raw/total_inflation_raw/fingerprint/anomaly_codes/messages/is_blocking/raw_payload`. Suffisant pour matérialiser les lignes métier L5 et reconstituer la hiérarchie au Lot 4 (mapping nomenclature restant à faire au Lot 4).
3. **Double validation ne crée pas plusieurs versions** : test existant conservé + assertion qu'une seule version existe après 2e validation. Comportement idempotent (retourne la version existante si déjà intégrée).
4. **Validation impossible avec anomalies bloquantes** : nouveau test `test_import_validate_refuses_blocking_anomalies` (formule sans valeur cache => blocking, POST validate => 400, 0 version créée).
5. **Migrations Lot 1 et Lot 2 applicables dans l'ordre sur base temporaire isolée** : OUI (SQLite isolé, DB temp, prérequis minimaux `users/buildings/sites`, `alembic stamp 20261208_0002` puis `upgrade 20261211_0002`) => `MIGRATION_OK`, tables créées. Voir aussi section migrations.

## 2. Anomalies / corrections Lot 2

- Aucune anomalie critique détectée.
- Correction de test uniquement (renforcement) : ajout `test_import_validate_refuses_blocking_anomalies` + assertions de rattachement version/projet/budget/batch. Pas de changement de logique métier Lot 2.
- Limite connue (déjà documentée) : la validation crée une version draft liée au batch mais ne matérialise pas les lignes métier (prévu Lot 4). Le batch/staging contient les données nécessaires.

## 3. Périmètre exact du Lot 3 (plan Lot 2 — Nomenclature)

Développé :
- Table `chiffrage_nomenclature_nodes` (additive) : parent_id, level (2/3/4), code, full_code unique, label_fr/label_en, typology_scope, is_active_for_creation, sort_order, is_active, source, timestamps.
- Seed depuis Data Excel (`FRA10143-COST_PLAN.xlsx`) : **166 nœuds** (11 zones + 12 éléments + 143 sous-éléments). Codes/libellés conservés.
- Mapping typologie (règles validées) : 10/15/19/20/98/99 = COMMON actif création ; 30 = LOGEMENT actif création ; 60 = SALLE_DE_CULTE actif création ; 61 = SALLE_DE_CULTE non créable MVP (conservé) ; 40/50 = HORS_MVP non créables.
- API lecture : `GET /chiffrage/nomenclature` (filtres level/parent_id/typology_scope/active_only/search), garde `require_module_enabled("quoting")` + permission `chiffrage.referential.view`.
- Permission RBAC `chiffrage.referential.view` ajoutée au seed (idempotent). Mapping historique `quoting.view -> chiffrage.view` inchangé.
- UI consultation : page `Chiffrage — Nomenclature` (`/chiffrage/nomenclature`), filtres niveau/portée/recherche/actifs, badges portée & création.
- Navigation module : entrée « Nomenclature » ajoutée.

Non inclus (respect périmètre) : pas d'édition nomenclature, pas d'import Ratios/Articles, pas de matérialisation lignes, pas de calculs/agrégats, pas de comparaison.

## 4. Fichiers créés / modifiés

**Modifiés**
- `app/models/chiffrage.py` (ajout `ChiffrageNomenclatureNode`)
- `app/models/__init__.py` (export)
- `app/schemas/chiffrage.py` (schémas nomenclature)
- `app/services/chiffrage.py` (requête liste nomenclature)
- `app/api/chiffrage.py` (endpoint GET /nomenclature)
- `app/services/rbac.py` (permission `chiffrage.referential.view`)
- `app/modules/__init__.py` (nav Nomenclature)
- `src/public/js/app-erp.js` (route /chiffrage/nomenclature)
- `src/public/js/services/chiffrageApi.js` (listNomenclature)
- `tests/test_chiffrage_import.py` (renforcement contrôles Lot 2)

**Créés**
- `alembic/versions/20261211_0003_chiffrage_nomenclature_nodes.py` (migration additive + seed)
- `src/public/js/pages/ChiffrageNomenclaturePage.js`
- `tests/test_chiffrage_nomenclature.py`
- `reports/chiffrage/RAPPORT-LOT-3.md`

## 5. Migrations créées (non appliquées)

- `20261211_0001_chiffrage_lot1_projects_budgets_versions.py` (Lot 1)
- `20261211_0002_chiffrage_lot2_import_staging.py` (Lot 2 import)
- `20261211_0003_chiffrage_nomenclature_nodes.py` (Nomenclature / plan Lot 2) — additive + seed idempotent (insert si table vide)

Toutes non appliquées sur base réelle.

## 6. Tests exécutés et résultats

- **Migrations isolées (SQLite temp, stamp 20261208_0002 -> upgrade 20261211_0002)** : OK (`MIGRATION_OK`, tables Lot 1+2 créées).
- **Migrations isolées (SQLite temp, stamp 20261208_0002 -> upgrade 20261211_0003)** : OK (`MIGRATION_OK`, tables Lot 1+2+3 créées, 166 nœuds nomenclature seedés, mapping scope/active vérifié).
- **Pytest ciblé Chiffrage** : `pytest tests/test_chiffrage.py tests/test_chiffrage_import.py tests/test_chiffrage_nomenclature.py -q` => **17 passed, 7 warnings in 39.29s**.
  - inclut Lot 2 : analyse/staging, format invalide/feuille manquante, formule sans cache bloquante, validation refusée si anomalies bloquantes, validation crée version rattachée projet/budget/batch + double validation sans duplication, permissions/isolation, fixture réelle `FRA10143-COST_PLAN.xlsx`.
  - inclut nomenclature : liste + filtres (level/scope/search) + contrôle permission.
- **node --check** : `app-erp.js`, `chiffrageApi.js`, `ChiffrageImportsPage.js`, `ChiffrageNomenclaturePage.js` => OK.
- **py_compile** : modèles/schemas/services/API/rbac/modules + migrations 0001/0002/0003 => OK.

## 7. Limites restantes

- Migrations non appliquées sur DB réelle/MySQL (testées uniquement sur SQLite isolé temporaire avec prérequis minimaux, pas historique complet depuis base).
- Seed nomenclature embarqué dans migration 0003 (données Data Excel extraites) ; en environnement de test create_all la table est créée vide (les tests seedent explicitement) — comportement attendu.
- Hiérarchie nomenclature modélisée en nœuds Area/Element/Subelement (éléments globaux, sous-éléments rattachés à l'élément) ; rattachement Area<->Element par contexte budget se fera au Lot 4 lors de la matérialisation.
- Pas de matérialisation des lignes métier / agrégats / versions validées immuables (Lot 4).
- Pas de test navigateur manuel.

## 8. État Git avant/après

- **Avant** : `master@64c3e9e8`, working tree avec modifications Lot 0-1/2 import non commitées + `reports/chiffrage/` non suivi (inchangé par rapport au constat de début de mission).
- **Après** (ajouts de cette mission) : modifiés `app/api/chiffrage.py`, `app/models/__init__.py`, `app/models/chiffrage.py`, `app/modules/__init__.py`, `app/schemas/chiffrage.py`, `app/services/chiffrage.py`, `app/services/rbac.py`, `src/public/js/app-erp.js`, `src/public/js/services/chiffrageApi.js`, `tests/test_chiffrage_import.py` ; nouveaux `alembic/versions/20261211_0003_chiffrage_nomenclature_nodes.py`, `src/public/js/pages/ChiffrageNomenclaturePage.js`, `tests/test_chiffrage_nomenclature.py`, `reports/chiffrage/RAPPORT-LOT-3.md`.
- Aucun commit.

## 9. Confirmation

- Aucun commit, aucun push, aucun déploiement.
- Aucune migration appliquée sur base réelle/partagée/production.
- Aucun `.env` / secret modifié.
- Aucun `git clean` dangereux ; fichiers temporaires de travail supprimés.
- **Lots 4 à 9 non commencés.**
