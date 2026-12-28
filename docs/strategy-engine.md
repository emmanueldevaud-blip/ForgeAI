# Strategy Engine (Lot A) - ForgeAI

## Perimetre
- Moteur pur Python: `app/services/strategy_engine.py`
- Tests: `tests/test_strategy_engine.py`
- Aucune dependance DB/API/UI. Aucune modification de modele SQL, Alembic, API, frontend.

## Separation A / B

### A - Reference Excel (deterministe)
But: reproduire les formules observees dans les classeurs de reference.
- Utilise la formule pente->allure UTPMA/GTA quand `explicit_time_min` n'est pas fourni.
- Utilise le temps explicite segment quand `explicit_time_min` est fourni (mode Bourbon / override manuel).
- Calcule cumuls distance/D+/D-, temps cumule, heure ETA.
- Aucun facteur fatigue/nuit/terrain/marche.

### B - Prevision enrichie (configurable, explicable)
But: projeter une strategie realiste en appliquant des facteurs explicites sur la base A.
- Base de depart: temps segment A (formule ou temps explicite).
- Facteurs appliques une seule fois sur le temps de deplacement du segment:
  - fatigue (duree + D+ cumule)
  - nuit (fenetre horaire)
  - terrain (coefficient par type)
  - marche/course (seuil de pente)
- Arrets ajoutes une seule fois (arret planifie + arret ravito) * multiplicateur scenario.
- Sortie inclut `assumptions`, `parameters`, `factors_applied`, marges barrieres.

Comparaison A/B possible via `compute_reference_plan()` vs `compute_enriched_plan()` sur le meme `CourseInput`/segments.

## Formules implementees (reelles observees)

### Conversion temps Excel
- `minutes = serial_jour_excel * 24 * 60`
- `heures = serial_jour_excel * 24`
- `serial_jour_excel = minutes / 1440`
- `serial_jour_excel = heures / 24`

### Pente (UTPMA/GTA)
- `pente_dplus_pct = Dplus_m / distance_km * 100 / 1000` (equivalent a `Dplus_m / (distance_km*1000) * 100`)
- `pente_dminus_pct = Dminus_m / distance_km * 100 / 1000`

### Temps segment UTPMA/GTA (mode A formule)
Formule observee (UTPMA/GTA):
- si `pente_dplus_pct < 3` -> `coeff = AJ9/AH9 = 6.75 min/km`
- sinon si `pente_dplus_pct < 5` -> `coeff = AK9/AI9 = 7.25 min/km`
- sinon si `pente_dplus_pct <= 9` -> `coeff = AL9/AJ9 = 9.0 min/km`
- sinon -> `coeff = AM9/AK9 = 12.0 min/km`
- `temps_segment_min = coeff * distance_km`
- Excel stocke en jour: `temps_segment_min / 1440`

Ecarts libelles/conditions constates (a documenter, pas corriges en mode A):
- UTPMA/GTA libelles: `<2%`, `<5%`, `5<>10%`, `>10%`
- Conditions formule: `<3`, `<5`, `<=9`, `else`
Le mode A reproduit les **conditions de formule** observees.

### Cumuls (UTPMA/GTA/Bourbon)
- `heure_passage_n = heure_passage_{n-1} + temps_segment_n`
- `km_cumule_n = km_cumule_{n-1} + km_n`
- `dplus_cumule_n = dplus_cumule_{n-1} + dplus_n`
- `dminus_cumule_n = dminus_cumule_{n-1} + dminus_n`
- `vitesse_kmh = distance_km / (temps_jour_excel * 24)` (reference)
- `allure_min_km = 60 / vitesse_kmh`

### Bourbon (reference observee)
- Temps segment: valeurs explicites (pas de formule pente->temps observee sur l'echantillon).
- Ravitaillement/assistance: colonnes presentes (rows 13/14).
- Nutrition (rows 18-20):
  - `eau_ml = heures * 500`
  - `glucides_g = heures * 60`
  - `sodium_g = heures * 1.6` (unite observee dans le classeur: "Sodium (gr)")

## Modele B (facteurs explicites)

### Fatigue (multiplicateur)
- `fatigue_factor = 1 + (fatigue_base_pct_per_hour * heures_ecoulees_mouvement) + (fatigue_dplus_pct_per_1000m * (dplus_cumule_m / 1000))`
- Applique sur le temps de deplacement du segment courant, calcule a partir du cumul **avant** le segment (pas de double comptage).

### Nuit
- `night_factor = 1 + night_slowdown_pct/100` si l'heure de depart du segment est dans la fenetre nuit.
- Fenetre configurable (`night_start_hour`, `night_end_hour`), par defaut 21->6.

### Terrain
- `terrain_factor = 1 + terrain_slowdown_pct[type]/100` si active et type connu.

### Marche/course
- Si `walk_enabled` et `pente_dplus_pct >= walk_grade_up_pct_threshold`:
  - `walk_time_min = distance_km / walk_speed_kmh * 60`
  - `base_moving = max(base_time_A, walk_time_min)` (conservateur, pas d'acceleration artificielle en montee raide)
  - mode segment = `walk`

### Arrets / ravitaillements
- `stop_min = (planned_stop_min + stop_min_per_aid_station_si_ravito) * stop_multiplier`
- Ajoutes une seule fois au total segment.

### Barrieres horaires
- `barrier_margin_min = barrier_time_min_from_start - cum_time_min_arrivee_segment`
- statut: `ok` si marge >= 0 sinon `over_barrier`.

## Scenarios (defauts explicites)

Meme parcours, memes segments, memes donnees de reference. Seuls les parametres changent.

| Scenario | pace_multiplier | fatigue/h | fatigue/1000m D+ | nuit | marche seuil pente | vitesse marche | stop multiplier |
|---|---:|---:|---:|---:|---:|---:|---:|
| prudent | 1.10 | 2.0% | 1.0% | 8% | >=12% | 4.0 km/h | 1.15 |
| equilibre | 1.00 | 1.2% | 0.6% | 5% | >=15% | 4.2 km/h | 1.00 |
| ambitieux | 0.93 | 0.8% | 0.3% | 3% | >=18% | 4.5 km/h | 0.90 |

Notes:
- `pace_multiplier` s'applique au temps/rythme de reference A.
- Les valeurs par defaut sont des hypotheses de cadrage (explicables/modifiables), pas des verites physiologiques.

## Sources Excel verifiees (lecture seule)

- `UTPMA.xlsx`: structure 30 colonnes segments (incl. Depart/Arrivee), 132x39, coeffs `AJ9=6.75`, `AK9=7.25`, `AL9=9`, `AM9=12`, labels pente AJ8..AM8.
- `GTA.xlsx`: structure similaire, coeffs `AH9..AK9 = 6.75/7.25/9/12`.
- `BOURBON.xlsx`: 22 colonnes segments, 82x24, temps explicites, ravitaillement/assistance, nutrition 500 ml/h, 60 g/h glucides, 1.6 g/h sodium.

## Limites connues

- Le mode A UTPMA/GTA reproduit la formule observee (4 seuils pente D+). Il ne modelise pas la descente, la technicite, la nuit, la chaleur ni la fatigue.
- Incoherence libelle vs seuil dans UTPMA/GTA (`<2%` libelle mais `<3` en formule): conservee en A, documentee.
- BOURBON: pas de formule pente->temps observee; mode A utilise les temps explicites. La mention "28 min par segment" du document de reference precedent n'est pas confirmee par l'echantillon inspecte.
- La fatigue B est une estimation parametrique explicable, pas une mesure physiologique.
- Les coefficients UTPMA/GTA observes sont identiques sur l'echantillon verifie; ne pas generaliser a d'autres courses sans validation de leurs classeurs.
- Pas de prise en compte meteo, altitude, sommeil, blessures, nutrition individuelle avancee dans le moteur Lot A.

## Tests (Lot A)
- `tests/test_strategy_engine.py` couvre: conversion Excel, seuils pente, formule UTPMA/GTA sur donnees reelles, Bourbon temps explicites + nutrition, 3 scenarios comparables, fatigue progressive, marche/course, nuit, arrets, barrieres, cas limites, comparaison A/B sans facteurs.
