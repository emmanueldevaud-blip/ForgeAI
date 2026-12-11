# Rapport — Lot 5 (Comparaison des budgets)

**Date** : 2026-12-11  
**Branche/HEAD** : `master` / `64c3e9e8` (inchangé)  
**Périmètre** : Lot 5 du plan (comparaison de versions d’un même projet + comparaison entre projets comparables). Lots 6-9 non démarrés.

## 1. Préflight / périmètre
- `AGENTS.md` relu. Dépôt vérifié : `D:\ForgeAI`, branche `master`, HEAD `64c3e9e8`.
- Documents relus : `PLAN-DEVELOPPEMENT.md`, `SPECIFICATIONS-FONCTIONNELLES.md`, `MODELE-DONNEES.md`, `REGLES-COMPARAISON.md`, `MATRICE-TRACABILITE.md`.
- Périmètre Lot 5 confirmé : comparaison versions (baseline/antérieure/dernière/sélection), comparaison multi-projets même typologie, indicateurs ratio, analyse d’écarts, fiabilité/compatibilité explicite.
- Modifications préexistantes Lots 0-4 préservées. Aucun audit Lot précédent refait (pas d’anomalie bloquante constatée).

## 2. Fonctionnalités livrées

### Comparaison de versions (même projet)
- Endpoint `GET /chiffrage/projects/{project_id}/comparison/versions` (module `quoting`, permission `chiffrage.compare`).
- Référence par défaut : baseline active du projet (si présente) ; sinon version sélectionnée.
- Courante par défaut : dernière version (numéro/id desc) si non sélectionnée.
- Comparaison sélection explicite possible (reference_version_id / current_version_id).
- Sortie : total HT référence/courant, écart valeur, écart %, sévérité, écarts par niveau analytique (L1-L4, défaut L2 Area), top écarts, type de changement (ajout/suppression/modifié/inchangé), raison d’incomparabilité par ligne si applicable.
- Détail L5 : quantité/PU référence/courant, delta quantité, delta PU, deltas % quand pertinents, unités référence/courante, ajout/suppression/modifié/inchangé, note d’incomparabilité (unités incompatibles / données absentes).

### Comparaison entre projets
- Endpoint `POST /chiffrage/compare/projects` (module `quoting`, permission `chiffrage.compare`).
- Sélection manuelle de projets (>=2) et versions optionnelles par projet ; défaut = baseline puis dernière version.
- Comparaison analytique détaillée calculée uniquement si même typologie + même devise + versions matérialisées.
- Synthèse par projet : total HT, coût/m² bâtiment, coût/m² plancher, coût/m² habitable (logement), coût/logement, coût/place (culte) quand disponible.

### Baseline (action explicite)
- `POST /chiffrage/versions/{version_id}/validate-version` (permission `chiffrage.version.validate`) : validation explicite d’une version matérialisée (prérequis baseline).
- `POST /chiffrage/versions/{version_id}/set-baseline` (permission `chiffrage.version.baseline`) : définit la baseline explicitement ; refuse si version non validée ; désactive les autres baselines du projet. **Aucun remplacement automatique.**

### Interface
- Page `#/chiffrage/comparaison` (`ChiffrageComparisonPage.js`) : sélection projet/versions/niveau, synthèse totale, top écarts, tableau détaillé par poste, sélection multi-projets, synthèse indicateurs, tableau écarts inter-projets vs projet de référence.
- Actions explicites dans UI : valider version / définir baseline (visibles selon statut).
- Accès au détail lignes via lien vers version.
- Menu module : entrée « Comparaison ».

## 3. Règles de calcul

- Calculs **côté serveur** (`app/services/chiffrage_comparison.py`). Aucune modification des versions/lignes/baselines sources lors des comparaisons.
- Source montants : agrégats/lignes matérialisés `chiffrage_lines` (pas de recalcul import, pas d’écriture).
- Écart valeur = `courant - référence`. Écart % = `(delta / référence) * 100` ; si référence nulle/absente => % non disponible.
- Seuils d’alerte paramétrables côté service (valeurs initiales 5% / 15%) ; ils classent la sévérité (`ok/warning/critical`) **sans modifier les montants**.
- Ajout/suppression : poste absent côté référence = ajout ; absent côté courant = suppression.
- Indicateurs ratios : calculés uniquement si dénominateur > 0 et total disponible. Sinon `available=false` + raison (`non disponible`, surface manquante, capacité manquante, typologie non applicable).
- Comparaison inter-projets : typologies différentes => comparaison analytique détaillée marquée non comparable + avertissement ; indicateurs par projet restent affichés. Devises différentes => pas de comparaison monétaire fiable (avertissement/raison). Pas de conversion devise.
- Unités/quantités : la comparaison de montants reste affichée ; note d’incomparabilité unité si unités différentes sur un même poste (quantités non comparables). Pas de somme d’unités hétérogènes.
- Nomenclature non résolue : les lignes existent avec codes source/anomalies (Lot 4) ; la comparaison s’appuie sur les clés/codes présents. Les anomalies restent visibles au détail version.

## 4. Indicateurs disponibles
- Coût total HT (version).
- Écart valeur / écart % / sévérité.
- Coût par m² bâtiment.
- Coût par m² plancher.
- Coût par m² habitable (LOGEMENT uniquement).
- Coût par logement (LOGEMENT uniquement).
- Coût par place (SALLE_DE_CULTE uniquement, si capacité renseignée).
- Écarts par poste analytique (Area/Element/Subelement/Total selon niveau).

## 5. Limites / incompatibilités
- Pas de conversion de devises (bloqué/averti si devises différentes).
- Comparaison analytique inter-projets refusée comme “non comparable” si typologies différentes ou devises différentes ou versions non matérialisées (indicateurs projet affichés quand même).
- Pas de gestion UI complète de résolution des anomalies bloquantes d’import (point de vigilance Lot 4) : la comparaison fonctionne sur versions matérialisées existantes ; un import bloqué par anomalies doit être corrigé/résolu avant matérialisation. Correction non faite ici (hors Lot 5, éviter refonte import).
- Seuils 5/15% en constantes serveur (paramétrables dans le code/service, pas encore exposés en UI/admin).
- Comparaison quantités/prix unitaires L5 : ajoutée (qté/PU référence, courant, delta, delta %) sur lignes L5 correspondantes (clé déterministe area/element/subelement/ratio/libellé/option). Matching heuristique possible en cas de doublons métier ambigus ; les lignes non appariées ressortent en ajout/suppression. Unités incompatibles => quantités/PU non comparés (N/A) avec raison explicite.
- Pas d’export PDF/Excel de comparaison, pas de heatmap persistée, pas de standard (Lots 6-9).

## 6. Fichiers modifiés / créés

**Modifiés**
- `app/api/chiffrage.py` (endpoints comparaison + validate/baseline)
- `app/schemas/chiffrage.py` (schemas comparaison/baseline)
- `app/services/rbac.py` (permissions `chiffrage.compare`, `chiffrage.version.validate`, `chiffrage.version.baseline`)
- `app/modules/__init__.py` (menu Comparaison)
- `src/public/js/services/chiffrageApi.js`
- `src/public/js/app-erp.js` (route `/chiffrage/comparaison`)
- `tests/test_chiffrage_lot5.py` (nouveau test)

**Créés**
- `app/services/chiffrage_comparison.py`
- `src/public/js/pages/ChiffrageComparisonPage.js`
- `tests/test_chiffrage_lot5.py`
- `reports/chiffrage/RAPPORT-LOT-5.md` (mis à jour finalisation ciblée)

## 7. Migrations
- Aucune migration créée/appliquée (calcul à la volée sur lignes/versions existantes). Non nécessaire.

## 8. Tests exécutés / résultats
- `pytest tests/test_chiffrage_lot5.py -q` => **6 passed, 6 warnings in 10.93s**.
- Non-régression Lots 0-4 + Lot 5 :  
  `pytest tests/test_chiffrage.py tests/test_chiffrage_import.py tests/test_chiffrage_nomenclature.py tests/test_chiffrage_lot4.py tests/test_chiffrage_lot5.py -q`  
  => **26 passed, 10 warnings in 94.43s (0:01:34)**.
- `python -m py_compile` : `app/services/chiffrage_comparison.py`, `app/schemas/chiffrage.py`, `app/api/chiffrage.py`, `app/services/rbac.py` => OK.
- `node --check` : `src/public/js/services/chiffrageApi.js`, `src/public/js/pages/ChiffrageComparisonPage.js`, `src/public/js/app-erp.js` => OK.

Couverture fonctionnelle testée (Lot 5) : comparaison baseline/version (delta valeur/%/sévérité), ajout/suppression/modification de poste, comparaison projets même typologie, indicateurs non disponibles (surface/capacité absentes) => “non disponible” (pas de 0), typologies incompatibles + devises différentes signalées, baseline protégée (validation requise + permission), permissions.
- Finalisation ciblée L5 (ajoutée) : quantité modifiée/PU identique, PU modifié/quantité identique, les deux modifiés, unités incompatibles (qty/PU non comparables, N/A), données absentes (pas de valeur inventée), lignes ajoutées/supprimées, permissions endpoint comparaison, versions/baselines inchangées après comparaison.

## 9. État Git avant/après
- **Avant** : `master@64c3e9e8` + modifications Lots 0-4 non commitées présentes.
- **Après** : ajouts Lot 5 listés ci-dessus ; pas de commit.

## 10. Confirmation
- Aucun commit, aucun push, aucun déploiement.
- Aucune migration appliquée sur base réelle/partagée/production.
- Aucun `.env` / secret modifié.
- Aucune modification destructive.
- **Lots 6 à 9 non commencés.**
