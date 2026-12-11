# Rapport — Lot 2 (Import Excel Chiffrage)

**Date** : 2026-12-11  
**Branche/HEAD** : `master` / `64c3e9e8` (inchangé)  
**Périmètre** : Lot 2 uniquement (imports/staging/validation). Lots 3-9 non démarrés.

## 1. Consolidation réalisée (Étape A)
- Audit ciblé produit : `reports/chiffrage/AUDIT-CONSOLIDATION-LOT-0-1.md`.
- Risques vérifiés : sync registre (status préservé, settings/dashboard_enabled non écrasés), migration Lot 1 additive/portable, RBAC mapping `quoting.view -> chiffrage.view` idempotent sans suppression, routes/alias/gardes, échec AD qualifié.
- **Aucun défaut critique** bloquant Lots 0-1 identifié. Anomalies non bloquantes documentées.

## 2. Corrections Lots 0-1
- Aucune correction de code critique nécessaire. (Correction préalable dans le flux de dev Lot 2 : fix relation SQLAlchemy manquante `ChiffrageImportStagedRow.batch` détectée par tests.)

## 3. Fonctionnalités Lot 2 développées
- **Upload/analyse** : endpoint `POST /chiffrage/imports/analyze` (multipart, projet+budget obligatoires). Contrôle extension `.xlsx` et taille (25 Mo). Calcul SHA-256, conservation fichier source sous `data/chiffrage/imports/<project>/<budget>/`, métadonnées (nom/taille/hash/date/utilisateur/feuille).
- **Détection doublon** : hash identique détecté et signalé dans `anomaly_summary` (pas de blocage automatique, pas d'écrasement).
- **Staging isolé** : `chiffrage_import_batches` + `chiffrage_import_staged_rows` ; aucune écriture métier avant validation. Stockage brut (`raw_payload`), formule origine, valeur calculée cache, valeur importée, statut résolution, anomalies, feuille/ligne source.
- **Analyse classeur** : cible `Budget Details` / Tab_Chiffrage ; refus si feuille absente. Feuilles `*-Explications` exclues. Ratios/Articles non importés. Mapping colonnes (Lvl/Ar/El/Se/Code ratio/Description/Option/Quantité/UdM/PU/Totaux/Inflation). Niveau lu depuis valeur cachée (formule Lvl gérée).
- **Hiérarchie / lignes** : hiérarchie conservée (Ar/El/Se/Lvl). Lignes L5 identifiées/comptées ; L1-L4 conservées en staging/trace (agrégats non recalculés ici, prévu Lot 4).
- **Formules** : formule conservée, valeur cache lue séparément, valeur importée distincte. **Aucune valeur inconnue remplacée par 0**. Formule sans valeur cache => `unresolved_formula`, anomalie bloquante, `imported_value=null`.
- **Aperçu/anomalies** : endpoints liste/detail/rows ; UI affiche compteurs, doublon hash, lignes bloquantes, table de staging (formule/cache/importé/statut/anomalie).
- **Validation explicite** : `POST /chiffrage/imports/{id}/validate` crée une **nouvelle** `ChiffrageVersion` (draft, `source_type=excel_import`, lien batch) ; incrément version par budget ; baseline jamais remplacée. Double validation bloquée/idempotente (pas de 2e version). Refus si anomalies bloquantes L5.
- **Permissions/RBAC** : garde module `quoting` + permissions `chiffrage.import` / `chiffrage.view`. Permission `chiffrage.import` ajoutée au seed (admin via all-perms). Mapping historique limité à `quoting.view -> chiffrage.view` (inchangé).
- **Frontend** : page `Chiffrage — Imports Excel` (`/chiffrage/imports`) + nav enfant « Imports » + client API.

## 4. Fichiers créés / modifiés

**Modifiés (Lot 2, sur base Lot 0-1 déjà présente)**
- `app/models/chiffrage.py` (ajout Batch/StagedRow + relation version.import_batch)
- `app/models/__init__.py` (exports)
- `app/schemas/chiffrage.py` (schémas import)
- `app/services/rbac.py` (permission `chiffrage.import`)
- `app/api/chiffrage.py` (endpoints import)
- `app/modules/__init__.py` (nav Imports)
- `src/public/js/app-erp.js` (route /chiffrage/imports)
- `src/public/js/services/chiffrageApi.js` (API import)

**Créés (Lot 2)**
- `app/services/chiffrage_import.py`
- `alembic/versions/20261211_0002_chiffrage_lot2_import_staging.py`
- `src/public/js/pages/ChiffrageImportsPage.js`
- `tests/test_chiffrage_import.py`

**Créé (Étape A)**
- `reports/chiffrage/AUDIT-CONSOLIDATION-LOT-0-1.md`

## 5. Migrations créées (non appliquées)
- `20261211_0001_chiffrage_lot1_projects_budgets_versions.py` (Lot 1, existante, non appliquée)
- `20261211_0002_chiffrage_lot2_import_staging.py` (Lot 2, additive, non appliquée)

## 6. Tests exécutés
- `pytest tests/test_chiffrage.py tests/test_chiffrage_import.py -q` => **14 passed, 7 warnings** (34.05s). Inclut test réel `FRA10143-COST_PLAN.xlsx` (fixture présente) : PASS (Budget Details détecté, rows_total > 0, rows_level5 > 0).
- `pytest tests/test_admin_users.py tests/test_ad_config.py -q` (Étape A) => **41 passed, 1 failed** (AD INSERT IGNORE SQLite, non lié).
- `node --check` : `app-erp.js`, `ChiffrageProjectsPage.js`, `ChiffrageProjectDetailPage.js`, `ChiffrageImportsPage.js`, `chiffrageApi.js` => OK.
- `python -m py_compile` : modèles/services/API/migrations chiffrage => OK.

## 7. Tests non exécutés / raisons
- Migration Alembic non exécutée sur DB (interdit/non demandé).
- Tests navigateur manuels (upload réel UI, preview, validation clic) non exécutés (CLI).
- Suite pytest complète non exécutée (temps/portée).
- Compatibilité MySQL réelle non exécutée (environnement local SQLite).

## 8. Problèmes bloquants / non bloquants
- **Bloquants** : aucun restant connu sur le parcours ciblé testé.
- **Non bloquants / limites** :
  - Parser pragmatique (pas de reconstruction hiérarchique propagée complète ; L1-L4 conservés mais agrégats non matérialisés ; lignes L5 non matérialisées dans `chiffrage_lines` — prévu Lot 4).
  - Validation crée une version draft + lien batch, mais ne copie pas encore les lignes métier (Lot 4). Le parcours « analyser/stager/valider crée version » est fonctionnel.
  - Détection doublon hash signalée (avertissement) ; non bloquante.
  - Test AD préexistant en échec sur SQLite (`INSERT IGNORE`) hors périmètre.
  - Warnings openpyxl DataValidation sur fichier réel (non bloquant).

## 9. État Git avant/après
- **Avant (début mission)** : branche master @ 64c3e9e8, modifications Lot 0-1 non commitées + `reports/chiffrage/` non suivi (voir préflight).
- **Après** : mêmes modifications Lot 0-1 + ajouts/modifs Lot 2 (voir section 4) ; `reports/chiffrage/` enrichi. Aucun commit.

## 10. Confirmation
- Aucun commit, aucun push, aucun déploiement.
- Aucun `.env`/secret modifié. Aucune migration destructive. Aucune migration appliquée.
- Aucune donnée de production touchée.
- Lots 3 à 9 non commencés.
