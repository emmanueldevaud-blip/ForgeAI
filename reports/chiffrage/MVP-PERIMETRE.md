# Périmètre détaillé MVP — Module CHIFFRAGE

## 1. Objectif MVP
Livrer un premier module utilisable permettant de créer des projets de construction (Logements / Salles de culte), importer des budgets Excel, conserver la nomenclature analytique, versionner les chiffrages, consulter les coûts par poste, calculer les ratios au m² (et par logement/place) et comparer les budgets entre projets et par rapport à la baseline.

## 2. Inclus (MVP A + comparaison essentielle Lot 7)

### Lot 0 — Cadrage
- Permissions `chiffrage.*`, module `chiffrage`, typologies actives, règles verrouillées.

### Lot 1 — Socle projet/budget/version
- Tables projets/budgets/versions/paramètres/lignes (additif).
- CRUD projets (actifs: LOGEMENT, SALLE_DE_CULTE), archivage.
- CRUD budgets (phase d'étude), rattachement projet.
- Versions : brouillon/validée/superseded, baseline version validée unique par projet.
- UI liste + fiche projet.

### Lot 2 — Nomenclature
- Seed référentiel depuis `Data` Excel (zones/éléments/sous-éléments), codes/libellés conservés.
- Portée typologie (`COMMON`, `LOGEMENT`, `SALLE_DE_CULTE`, `HORS_MVP`).
- Consultation arborescente (lecture). Admin CRUD différé (phase 2) sauf besoin seed.

### Lot 3 — Import Excel
- Upload `.xlsx`, détection `Tab_Chiffrage`.
- Staging lignes + paramètres + anomalies.
- Contrôles formules/valeurs (voir règles import).
- Conservation fichier source + hash + batch.
- Aperçu, validation explicite, création version.

### Lot 4 — Détail chiffrage
- Stockage lignes L5 + agrégats L1-L4 recalculés.
- Vue arborescente avec filtres phase/option/niveau.
- Détail ligne (source/calculé/formule brute/anomalie).

### Lot 5 — Analyse
- Totaux, base vs options/phases.
- Indicateurs : m² bâtiment, m² plancher, m² habitable, coût/logement, coût/place.
- KPI fiche projet + synthèse version.

### Lot 7 (partie MVP)
- Comparaison baseline/version (même projet).
- Comparaison multi-projets (sélection manuelle).
- Écarts €, %, gravité, drill-down poste.
- Contrôles comparabilité (typologie/devise/unité/périmètre).

## 3. Exclu du MVP (reporté)
- Lot 6 : standards de coûts (moteur + UI complète + comparaison vs standard).
- Lot 7 complet : panel "projets similaires" automatique, heatmap avancée, persistance runs.
- Lot 8 : import Ratios/Articles, résolution prix autonome.
- Lot 9 : exports XLSX/PDF avancés, perf agrégats matérialisés, audit fin complet.
- Gestion admin avancée du référentiel (au-delà seed/lecture).
- Rattachement automatique avancé bâtiments (FK optionnelle seulement).

## 4. Critères d'acceptation MVP
1. Un utilisateur autorisé peut créer un projet LOGEMENT et un projet SALLE_DE_CULTE.
2. Les autres typologies ne sont pas proposées à la création.
3. Un fichier Excel conforme (`Tab_Chiffrage`) peut être importé en staging puis validé.
4. Le fichier source est conservé (hash + métadonnées) et un doublon est détecté.
5. Une nouvelle version est créée sans écraser les précédentes.
6. Une version validée est immuable ; la baseline est une version validée unique par projet.
7. La nomenclature conserve les codes/libellés Excel et distingue commun/spécifique.
8. La vue version affiche l'arborescence et les coûts par poste.
9. Les indicateurs m²/logement/place sont calculés uniquement si données disponibles.
10. La comparaison baseline/version et multi-projets fonctionne avec contrôles de comparabilité.

## 5. Risques MVP
- Variabilité des fichiers Excel réels (structure différente du gabarit).
- Formules non résolues (`=FTE`) sans cached value.
- Mapping typologie 30/60/61 à confirmer métier.
- Données de surface/capacité manquantes => indicateurs N/A.

## 6. Dépendances
- Lot 0 -> 1 -> 2 -> 3 -> 4 -> 5 -> 7(partiel).
- Lot 6 dépend de 2/4/5 (plus tard). Lot 8 dépend de 2.