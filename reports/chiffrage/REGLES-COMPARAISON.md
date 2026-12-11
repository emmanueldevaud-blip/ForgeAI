# Règles de comparaison — Module CHIFFRAGE (Version définitive)

## 1. Périmètre MVP
Inclus MVP :
- **Comparaison version courante vs baseline** (même projet).
- **Comparaison multi-projets** (sélection manuelle de projets/versions).

Inclus phase ultérieure :
- vs standard (Lot 6).
- vs projets similaires avec panel automatique avancé (Lot 7 complet), heatmap persistée.

## 2. Références et baseline (verrouillé)
- **Baseline = une version validée** (`status=validated`, `is_baseline=true`).
- Un seul baseline actif par projet.
- Le changement de baseline est explicite (permission `chiffrage.version.baseline`) et journalisé.
- Une nouvelle version **ne remplace jamais automatiquement** la baseline.
- Comparaison "actuel vs initial phase étude" = version sélectionnée vs version baseline du projet.

## 3. Règles de comparabilité (obligatoires)

Avant tout calcul/affichage d'indicateur comparatif, contrôler : **typologie, devise, unité, périmètre**.

| Indicateur | Condition de comparabilité | Si incompatible |
|---|---|---|
| Coût total | Même devise de comparaison (ou taux de conversion connu renseigné). Typologie affichée ; comparaison inter-typologie autorisée seulement avec avertissement explicite "typologies différentes". | Refuser le calcul converti sans taux ; afficher "non comparable (devise/taux manquant)". |
| Coût / m² bâtiment | `building_area_m2` présent > 0 des deux côtés ; même unité (m²) ; même périmètre `m2_batiment`. Devise comparable. | "N/A - surface bâtiment manquante" ou "incomparable (périmètre/devise)". |
| Coût / m² plancher | `floor_area_m2` présent > 0 ; périmètre `m2_plancher`. | "N/A - surface plancher manquante" / incompatible. |
| Coût / m² habitable | Typologie LOGEMENT ; `total_habitable_area_m2` > 0 ; périmètre `m2_habitable`. | "N/A - non applicable / surface habitable manquante". |
| Coût / logement | Typologie LOGEMENT ; `housing_units_count` > 0 ; périmètre `logement`. | "N/A - nb logements manquant / typologie incompatible". |
| Coût / place | Typologie SALLE_DE_CULTE ; `seating_capacity` > 0 ; périmètre `place`. | "N/A - capacité manquante / typologie incompatible". |
| Coût par poste analytique | Même code nomenclature (`full_code`) ou même niveau aligné ; même devise (ou taux connu) ; même périmètre/unité si ratio. Comparaison inter-typologie : autorisée uniquement sur postes `COMMON` ou explicitement alignés, avec avertissement. | "Incomparable (poste non aligné / unité différente / périmètre différent / devise manquante)". |

**Règles globales** :
- Ne jamais calculer un ratio avec dénominateur nul/manquant.
- Ne jamais convertir une devise sans taux connu.
- Ne jamais comparer un périmètre à un autre (m² habitable vs m² plancher, logement vs place).
- Une comparaison incompatible est **refusée ou explicitement signalée** (`is_comparable=false`, `incomparability_reason`) ; aucune valeur trompeuse affichée.

## 4. Formule d'écart
Pour une valeur comparable :
- `delta_amount = project_amount - reference_amount`
- `delta_percent = (delta_amount / reference_amount) * 100` si `reference_amount != 0`, sinon `N/A`.
- `reference_source` = baseline version / autre version / projet / standard (futur).

## 5. Seuils de gravité (paramétrables)
Défauts MVP :
- Vert : `|delta_percent| < 5%`
- Orange : `5% <= |delta_percent| < 15%`
- Rouge : `|delta_percent| >= 15%`

Les seuils sont paramétrables (configuration module). Phase 2 : par typologie/niveau.

## 6. Présentation
Chaque ligne d'écart affiche : poste/niveau, montant référence, montant projet, écart €, écart %, gravité, source, statut comparabilité, motif si incomparable.
Drill-down : détail des sous-postes/lignes, quantités, PU, source import, contribution à l'écart.

## 7. Comparaison multi-projets (MVP)
- Sélection >=2 projets et d'une version de référence par projet (par défaut dernière validée ou baseline).
- Filtre typologie par défaut (même typologie). Inter-typologie : avertissement + uniquement indicateurs compatibles.
- Colonnes : projet, version, total, m² bâtiment, m² plancher, indicateur typologie, écarts vs projet de référence sélectionné.
- Tableau aligné par nomenclature (codes communs).

## 8. Comparaison baseline/version (MVP)
- Même projet.
- Baseline (version validée) vs version sélectionnée.
- Vue par poste analytique + synthèse top écarts.
- Cas : pas de baseline => message explicite "Aucune baseline définie" + action proposer de définir une baseline (si droit).