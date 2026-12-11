# Plan de développement — Module CHIFFRAGE (Version définitive)

## 1. Décision de périmètre
**MVP validé = Lots 0 à 5 + comparaison essentielle du Lot 7** (baseline/version + multi-projets).
Reporté : Lot 6 (standards moteur), Lot 7 complet (similaires avancé, heatmap persistée), Lot 8 (Ratios/Articles), Lot 9 (industrialisation).

## 2. Lots

### Lot 0 — Cadrage (avant dev)
- Valider arbitrages (fait en conception), figer mapping typologies, permissions RBAC, seuils par défaut.
- Décision stockage fichier source (config existante, pas de `.env` modifié).
- Livrable : spec définitive validée (présent dossier).

### Lot 1 — Socle données & module
- Migration Alembic additive : projets, housing/worship, budgets, versions, parameters, lines.
- Modèles/schemas/services/API CRUD projets-budgets.
- Registre module `chiffrage` + nav + permissions + `require_module_enabled`.
- UI liste/fiche projet (formulaire conditionnel typologie).

### Lot 2 — Nomenclature
- Table nomenclature + seed depuis `Data` Excel (codes/libellés conservés).
- Mapping `typology_scope` + `is_active_for_creation`.
- API lecture arborescence + UI consultation.

### Lot 3 — Import Excel
- Tables import_batches/staged_rows.
- Service parsing `Tab_Chiffrage` (détection feuille, hiérarchie Ar/El/Se/Lvl, formules/cached values, anomalies, hash/fingerprint).
- Stockage fichier source.
- API analyze/detail/validate/reject + UI wizard.

### Lot 4 — Version & agrégats
- Intégration batch -> version + lines L5 + agrégats L1-L4.
- Immutabilité version validée, baseline explicite unique.
- API version/lines + UI arborescence détail.

### Lot 5 — Analyse
- Indicateurs m²/logement/place, base vs options.
- Dashboard projet/version.
- API summary.

### Lot 7 (MVP partiel) — Comparaisons
- Comparaison baseline/version.
- Comparaison multi-projets.
- Contrôles comparabilité + écarts €/%, gravité.
- UI comparaison.

### Lot 6 — Standards (phase 2)
- Tables standards (déjà prévues au modèle), CRUD, comparaison vs standard.

### Lot 8 — Ratios/Articles (phase 2)
- Import référentiels prix versionnés.

### Lot 9 — Durcissement (phase 2)
- Exports, perf, audit, droits fins.

## 3. Ordre et dépendances
`Lot 0 -> 1 -> 2 -> 3 -> 4 -> 5 -> 7(MVP)`. Lot 6 après 5. Lot 8 après 2.

## 4. Tests minimum par lot
- Unitaires : parsing hiérarchie, formule/cached/null, fingerprint, agrégats, indicateurs N/A, comparabilité.
- Intégration API : RBAC/module enabled, CRUD, import analyze/validate, immuabilité, baseline unique.
- Migration : Alembic upgrade sur DB test (additive).
- Fixture : `FRA10143-COST_PLAN.xlsx` (copie fixture).
- Non-régression : tests ciblés intendance/maintenance/module registry.

## 5. Risques
| Risque | Parade |
|---|---|
| Structure Excel variante | Détection table/colonnes + diagnostic |
| Formule non résolue | Conserver formule+cachée+null, jamais 0 silencieux |
| Hiérarchie orpheline | Contrôle bloquant intégrité |
| Doublon import | hash + fingerprint + confirmation |
| Comparaison invalide | garde-fous typologie/devise/unité/périmètre |
| Écrasement baseline/version | immuabilité + action explicite baseline |
| Dérive périmètre | MVP figé |

## 6. Definition of Done (dev futur)
- Migration additive OK.
- Tests lot + non-régression ciblée OK.
- RBAC/module/nav OK.
- Aucune modif hors périmètre, aucun secret, aucun push/deploy sans feu vert.
## 7. État d'avancement réel (2026-12-11)

- Lot 0-1 : livrés en working tree (projets/budgets/versions, RBAC/module, migrations 0001).
- Lot 2 (nomenclature, plan) : livré (migration 0003, seed Data, API/UI consultation).
- Lot 3 (import Excel, plan) : livré (migration 0002, staging/anomalies/validation, UI import).
- Lot 4 : livré (migration 0004, matérialisation L5 + agrégats L1-L4, consultation version/lignes).
- Lot 5 : livré + finalisé (comparaison versions/projets, baseline explicite, qty/PU L5 deltas, indicateurs).
- Lot 6 : livré minimal fonctionnel (standards CRUD/consultation/comparaison, migration 0005, UI, tests).
- Lot 7 : partiel (résolution explicite anomalies import API+UI minimale, exports anomalies CSV ; pas de dashboard/heatmap dédiée complète ni ventilation agrégée phase/option matérialisée).
- Lot 8 : partiel (tables références ratios/articles en migration 0005 ; pas d'import/UI/rapprochement).
- Lot 9 : partiel (exports CSV version/anomalies ; pas d'exports Excel/PDF/comparaison UI, pas de durcissement complet).

Tests chiffrage exécutés (non-régression) : 29 passed (Lots 0-6 + finalisation Lot 5), migrations 0001->0005 validées sur SQLite isolé.
