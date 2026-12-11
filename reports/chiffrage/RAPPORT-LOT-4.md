# Rapport — Lot 4 (Lignes de chiffrage & agrégations)

**Date** : 2026-12-11  
**Branche/HEAD** : `master` / `64c3e9e8` (inchangé)  
**Périmètre** : Lot 4 du plan (Version & agrégats / lignes L5 matérialisées + agrégats L1-L4 + consultation). Lots 5-9 non démarrés.

## 1. Préflight / périmètre
- `AGENTS.md` relu. Dépôt vérifié : `D:\ForgeAI`, branche `master`, HEAD `64c3e9e8`.
- Documents relus : `PLAN-DEVELOPPEMENT.md`, `MATRICE-TRACABILITE.md`, `MODELE-DONNEES.md`, `REGLES-IMPORT-EXCEL.md`, `SPECIFICATIONS-FONCTIONNELLES.md`.
- Périmètre Lot 4 confirmé (plan) : intégration batch -> version + lines L5 + agrégats L1-L4 ; immutabilité version validée ; baseline explicite unique ; API version/lines + UI arborescence détail.
- Modifications préexistantes Lots 0-3 préservées (aucun renommage rétroactif).

## 2. Fonctionnalités réellement livrées

- **Modèle `chiffrage_lines`** (L1-L5) : rattachement projet/budget/version/batch/staged_row/nomenclature_node/parent_line ; codes Ar/El/Se/ratio ; option/phase ; quantités/PU/montants calculés ; source_* (quantité/PU/total/inflation/total inflation) ; formule quantité + statut résolution ; `is_computed` ; `anomaly_flags` ; `source_row_number`.
- **Matérialisation service** (`materialize_import_batch`) :
  - charge les staged rows du batch, ne traite que les L5 ;
  - résout la nomenclature (Area/Element/Subelement) via codes + contexte élément/sous-élément ;
  - crée les lignes L5 avec conservation des valeurs source et formules ;
  - calcule les agrégats L1-L4 côté serveur ;
  - met à jour les totaux version (`total_excl_inflation`, `total_inflation`, `total_incl_inflation`) ;
  - idempotente (si lignes déjà présentes pour la version => aucune duplication, retour `created=false`) ;
  - refuse si version validée immuable ;
  - aucune modification de baseline.
- **Intégration au flux existant** : `validate_import_batch` crée la version draft puis matérialise dans la **même transaction** (commit unique) ; en cas d'échec la transaction est rollbackée (pas de version partiellement alimentée).
- **API** :
  - `POST /chiffrage/imports/{batch_id}/materialize` (idempotent, garde module+permission import)
  - `GET /chiffrage/budgets/{budget_id}/versions`
  - `GET /chiffrage/versions/{version_id}`
  - `GET /chiffrage/versions/{version_id}/lines` (filtres `level`, `parent_line_id`, `anomalies_only`, `limit`)
- **UI** :
  - page version `/chiffrage/versions/:id` : totaux version + tableau agrégats L1-L4 + tableau détail L5 (formule, source, anomalies), filtres niveau/anomalies ;
  - page projet : bouton « Versions » par budget + liens vers lignes/agrégats ;
  - page imports : lien « Ouvrir version » après validation.
- **Traçabilité conservée** : row_number source, staged_row_id, batch_id, codes Ar/El/Se, ratio, libellé, option/phase, quantité/unité/PU/totaux source, inflation source, formule d'origine, valeur importée/résolution.

## 3. Règles de calcul retenues (documentées)

- **Source vs calculé** :
  - `source_*` = valeurs brutes importées du classeur (texte) ;
  - `amount_excl_inflation / inflation_amount / amount_incl_inflation` (L5) = montants numériques issus des totaux importés (cache Excel) quand présents ; sinon fallback `quantité * PU` uniquement si les deux sont numériques (`AMOUNT_COMPUTED_FROM_QTY_PU` en anomalie) ; sinon null (pas de zéro inventé).
  - Pas de reproduction aveugle des formules Excel : on conserve la formule quantité, on utilise les valeurs cachées/totaux source.
- **Agrégats L1-L4 (serveur)** : somme des montants L5 par hiérarchie (Area -> Element -> Subelement -> Total). Agrégats calculés en EUR/montants (sommables).
- **Unités incompatibles** : les montants sont sommés ; les quantités ne sont sommées que si l'unité est homogène dans le groupe. Sinon `quantity=null` sur l'agrégat + anomalie `INCOMPATIBLE_UNITS_QTY_SUM` (pas d'addition hétérogène).
- **Phases/options** : conservées sur L5 (`option_phase`, `is_option`). Les agrégats L1-L4 somment l'ensemble des L5 du nœud (toutes phases) ; la séparation base/options est lisible via les lignes L5 (filtrage/lecture).
- **Hiérarchie** : propagation Ar/El/Se lors de l'analyse staging (hiérarchie implicite Excel) + regroupement par clés normalisées (`code avant '-'`).
- **Nomenclature** : résolution par code Area, code Element, couple (Element, Subelement) ; si ambiguïté/inconnu/mismatch contexte => anomalie (`UNKNOWN_*`, `AMBIGUOUS_*`, `AREA_ELEMENT_SUBELEMENT_MISMATCH`), codes source conservés, pas d'association silencieuse incorrecte. Le nœud lié est le plus précis trouvé (subelement > element > area).
- **Idempotence / intégrité** : si version a déjà des lignes => pas de duplication. Version `validated` => matérialisation refusée. Baseline jamais modifiée automatiquement.

## 4. Modèle de données (ajout Lot 4)

Migration `20261211_0004_chiffrage_lines.py` (additive) :
- table `chiffrage_lines` (FK project/budget/version/batch/staged_row/parent_line/nomenclature_node ; level/sort_order/codes/label/option/qty/pu/amounts/source_*/formula/anomaly_flags/is_computed/source_row_number/timestamps).
- index version/level, version/parent, version/nomenclature, version/codes.

## 5. Fichiers modifiés / créés

**Modifiés**
- `app/models/chiffrage.py` (ChiffrageLine + relation Version.lines)
- `app/models/__init__.py` (export)
- `app/schemas/chiffrage.py` (Version/Line/Materialize schemas)
- `app/services/chiffrage_import.py` (materialisation + hiérarchie propagation + versions/lines queries)
- `app/api/chiffrage.py` (endpoints versions/lines/materialize)
- `src/public/js/services/chiffrageApi.js`
- `src/public/js/app-erp.js` (route version)
- `src/public/js/pages/ChiffrageProjectDetailPage.js` (liste versions/liens)
- `src/public/js/pages/ChiffrageImportsPage.js` (lien version après validation)
- `tests/test_chiffrage_import.py` (renforcement Lot 2)

**Créés**
- `alembic/versions/20261211_0004_chiffrage_lines.py`
- `src/public/js/pages/ChiffrageVersionDetailPage.js`
- `tests/test_chiffrage_lot4.py`
- `reports/chiffrage/RAPPORT-LOT-4.md`

## 6. Migrations créées (non appliquées)
- `20261211_0001` (Lot 1)
- `20261211_0002` (Lot 2 import/staging)
- `20261211_0003` (nomenclature)
- `20261211_0004` (lignes/agrégats Lot 4)

## 7. Tests réellement exécutés

- **Pytest Chiffrage complet (non-régression Lots précédents + Lot 4)** :  
  `pytest tests/test_chiffrage.py tests/test_chiffrage_import.py tests/test_chiffrage_nomenclature.py tests/test_chiffrage_lot4.py -q`  
  => **20 passed, 10 warnings in 84.67s (0:01:24)**.
- **Lot 4 réel XLSX** (`FRA10143-COST_PLAN.xlsx`) : analyse OK, détection de 4 anomalies bloquantes réelles sur le fichier (validation bloquée correctement) ; après résolution explicite des 4 lignes bloquantes en staging (test), validation+matérialisation OK, lignes L5 + agrégats L1-L4 créés, totaux version renseignés, source conservée, idempotence OK (re-matérialisation/re-validation sans duplication).
- **Nomenclature inconnue** : lignes matérialisées avec codes source conservés + anomalies `UNKNOWN_*` (pas d'association silencieuse).
- **Permissions/isolation** : accès lignes refusé sans permission, autorisé avec `chiffrage.view` ; isolation projet/budget respectée.
- **Syntaxe** : `node --check` (app-erp, chiffrageApi, ProjectDetailPage, ImportsPage, VersionDetailPage) OK ; `python -m py_compile` (models/schemas/services/api + migration 0004) OK.
- **Migration isolée SQLite temp** (stamp 20261208_0002 -> upgrade 20261211_0004) : **OK** (`MIGRATION_OK`, tables Lot 1-4 créées).

## 8. Résultats sur le classeur de référence

`FRA10143-COST_PLAN.xlsx` (fixture réelle) :
- analyse : feuille `Budget Details` détectée, lignes L5 détectées, staging créé ;
- anomalies bloquantes réelles détectées (4 lignes L5) => validation refusée tant que non résolues (comportement attendu) ;
- après résolution explicite des anomalies : version draft créée, lignes L5 matérialisées + agrégats L1-L4 calculés, totaux version calculés, source/formule conservées, aucune duplication à la re-matérialisation.

## 9. Limites restantes

- Test réel XLSX : 4 lignes bloquantes ont été résolues explicitement dans le test pour permettre la matérialisation (le blocage est correct ; un flux UI de résolution n'est pas encore implémenté).
- Agrégats calculés sur montants (EUR) ; quantités agrégées uniquement si unité homogène (sinon null + anomalie) — règle volontaire, à enrichir si besoin métier.
- Agrégats L1-L4 globaux (toutes phases confondues) ; séparation base/options visible au niveau L5, pas de ventilations d'agrégats par phase (Lot 5/analyses).
- Pas de gestion UI des anomalies bloquantes / résolution manuelle guidée.
- Pas de matérialisation MySQL réelle testée (SQLite isolé uniquement) ; migrations non appliquées.
- Pas de smoke test navigateur manuel.
- Pas de recalcul de moteur de prix Ratios/Articles (Lot 8, hors périmètre).

## 10. État Git avant/après

- **Avant** : `master@64c3e9e8`, working tree avec Lots 0-3 non commitées + `reports/chiffrage/` non suivi.
- **Après** : ajouts/modifs Lot 4 en plus (voir section 5) ; `git status --short` montre uniquement les fichiers du module chiffrage/reports + modifs front existantes.

## 11. Confirmation

- Aucun commit, aucun push, aucun déploiement.
- Aucune migration appliquée sur base réelle/partagée/production.
- Aucun `.env` / secret modifié.
- Aucune modification destructive.
- **Lots 5 à 9 non commencés.**
