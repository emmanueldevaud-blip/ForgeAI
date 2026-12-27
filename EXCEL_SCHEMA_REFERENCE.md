# Excel Fichiers de Référence — Schema GTA / BOURBON / UTPMA

## GTA.xlsx
- **27 bornes** (segments/points de passage)
- **Pente**: 0% à 70% (couvre toutes les catégories SlopeCategory)
- **Données Excel**: distances, temps de passage, altitudes
- **Utilisation**: référence pour le mapping pente→allure, validation des 27 segments
- **État**: fichier en lecture seule, non modifié

## BOURBON.xlsx
- **Cible**: 28 minutes par segment
- **Localisation**: row 13 (comme indiqué dans l'analyse précédente)
- **Utilisation**: cible cible de temps de course par segment
- **État**: fichier en lecture seule, non modifié

## UTPMA.xlsx
- **27 segments par défaut**
- **Conversion**: sérial × 24 = heures (temps Excel en format sérial Microsoft vers heures réelles)
- **Utilisation**: conversion temps Excel→heures réelles, validation default segment count
- **État**: fichier en lecture seule, non modifié

## Mappage SlopeCategory (8 catégories)
| Catégorie | Description | Plage pente |
|-----------|-------------|-------------|
| PLAT | Plat | 0% |
| MONT_0_3 | Montée légère | 0-3% |
| MONT_3_5 | Montée modérée | 3-5% |
| MONT_5_9 | Montée forte | 5-9% |
| MONT_9_PLUS | Montée très forte | 9%+ |
| DESCENTE_0_3 | Descente légère | 0-3% |
| DESCENTE_3_5 | Descente modérée | 3-5% |
| DESCENTE_5_PLUS | Descente forte | 5%+ |

## ParametresCourse Champs clés
- `plat_allure_min_min_per_km` / `plat_allure_max_min_per_km`
- `mont_0_3_allure_min_min_per_km` / `mont_0_3_allure_max_min_per_km`
- `mont_3_5_allure_min_min_per_km` / `mont_3_5_allure_max_min_per_km`
- `mont_5_9_allure_min_min_per_km` / `mont_5_9_allure_max_min_per_km`
- `mont_9_plus_allure_min_min_per_km` / `mont_9_plus_allure_max_min_per_km`
- `descente_0_3_allure_min_min_per_km` / `descente_0_3_allure_max_min_per_km`
- `descente_3_5_allure_min_min_per_km` / `descente_3_5_allure_max_min_per_km`
- `descente_5_plus_allure_min_min_per_km` / `descente_5_plus_allure_max_min_per_km`
- `allure_terrain_roulant_min_min_per_km`
- `coefficient_fatigue_ultra`
- `ralentissement_nocturne_min_per_km`
- `temps_moyen_arret_ravitaillement_min`
- `objectifs_horaires_eau_ml_par_h`
- `objectifs_horaires_glucides_g_par_h`
- `objectifs_horaires_sodium_mg_par_h`

## Calculs Clés Validés
1. **Conversion Excel → Heures**: valeur sérial Microsoft × 24 = heures réelles
2. **Cible Bourbon**: 28 min par segment (référence BOURBON.xlsx row 13)
3. **Nombre segments par défaut**: 27 (référence UTPMA.xlsx)
4. **Mappage pente → allure**: SlopeCategory 8 catégories vers ParametresCourse allures
5. **Segments calculés**: entre checkpoints consécutifs
6. **Nutrition par segment**: duree_estimee_min → eau/glucides/sodium
7. **Stratégies**: prudente vs ambitieuse (allure cible, temps arrêt)