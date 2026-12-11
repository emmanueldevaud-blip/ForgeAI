# Modèle de données — Module CHIFFRAGE (Version définitive)

## 1. Principes
- Conventions ForgeAI : SQLAlchemy async, PK `id`, `created_at/updated_at`, FK explicites, index, contraintes d'unicité, soft-archive.
- Séparation stricte : Projets / Budgets / Versions de chiffrage / Lignes / Import batches / Nomenclature / Référentiels prix / Standards / Comparaisons.
- Historisation / non-écrasement : version validée immuable ; imports créent lots + versions ; référentiels/prix/standards versionnés.
- Traçabilité : source importée (brut), valeurs normalisées, valeurs calculées, auteur, dates, fichier source, anomalies.

## 2. Vue d'ensemble
```text
ChiffrageProject 1---1 ProjectHousing|ProjectWorship
      1---n ChiffrageBudget 1---n ChiffrageVersion 1---n ChiffrageLine n---1 NomenclatureNode
                                      |                    \
                                      |                     +-- parent_line_id (self)
                                      +--1 ChiffrageImportBatch 1---n ChiffrageImportStagedRow
                                      +--1 ChiffrageVersionParameter

NomenclatureNode (Area/Element/Subelement, arbre)
StandardCostSet 1---n StandardCostLine n---1 NomenclatureNode  (phase 2, modèle prévu)
ComparisonRun 1---n ComparisonResult (optionnel)
ReferenceSet 1---n RatioDefinition/ArticlePrice (phase 2)
```

## 3. Entités

### 3.1 `chiffrage_projects`
| Champ | Type | Notes |
|---|---|---|
| id | PK | |
| reference | varchar(50), unique nullable | référence métier/WHQ |
| name | varchar(255) | obligatoire |
| typology | enum(`LOGEMENT`,`SALLE_DE_CULTE`) | **actives MVP uniquement** ; validation service |
| building_id / site_id | FK nullable | lien optionnel existant |
| location_country/region/city/site_name | varchar | |
| reference_year | int | |
| study_phase | varchar(50) | |
| land_area_m2 / building_area_m2 / floor_area_m2 | numeric(12,2) | surfaces communes |
| currency_code | varchar(3) | défaut EUR |
| description / notes | text | |
| status | enum(`draft`,`active`,`archived`) | |
| created_by/updated_by | FK users | |
| created_at/updated_at | timestamptz | |

### 3.2 `chiffrage_project_housing` (1-1)
`project_id` PK/FK, `housing_units_count` int, `total_habitable_area_m2` numeric(12,2), `buildings_count` int, `housing_type` varchar(50).

### 3.3 `chiffrage_project_worship` (1-1)
`project_id` PK/FK, `seating_capacity` int, `main_hall_area_m2` numeric(12,2), `annex_areas_m2` numeric(12,2).

> Alternative acceptée en implémentation : colonnes nullables sur projet + contrainte applicative. La séparation 1-1 est préférée pour clarté.

### 3.4 `chiffrage_budgets`
`id`, `project_id` FK, `name`, `phase` (phase d'étude), `status` (`draft/active/closed`), `notes`, audit.
- Un budget regroupe des versions ; **la baseline n'est pas le budget mais une version validée**.

### 3.5 `chiffrage_versions` (verrouillé)
| Champ | Type | Notes |
|---|---|---|
| id | PK | |
| budget_id / project_id | FK | index |
| version_number | int | incrément par budget, unique (budget_id,version_number) |
| label | varchar(150) | |
| source_type | enum(`excel_import`,`manual`,`copy`) | |
| import_batch_id | FK nullable, unique | 1 batch intégré => 1 version |
| status | enum(`draft`,`validated`,`superseded`,`rejected`) | validée = immuable |
| is_baseline | bool | **baseline = version validée** ; 1 seule baseline active par projet |
| value_date | date | |
| currency_code | varchar(3) | |
| total_excl_inflation / total_inflation / total_incl_inflation | numeric(16,2) | calculés |
| total_material / total_labor / total_mo_hours | numeric | si dispo |
| comment | text | |
| created_by / validated_by | FK users | |
| created_at / validated_at | timestamptz | |

Règles service : validation autorisée uniquement selon droit ; validation => immuable ; set baseline => version validée + désactive baseline précédente du projet ; nouvelle version ne modifie pas baseline.

### 3.6 `chiffrage_version_parameters`
`id`, `version_id` (unique), `territory_code`, `inflation_rate_annual`, `inflation_total`, `duration_months`, `start_date`, `end_date`, `fte`, `hourly_cost`, `labor_time_markup`, `exchange_rate_to_usd`, `ratios_value_date`, `detected_project_name`, `detected_building_type`, `detected_typology`, `raw_parameters` JSON.

### 3.7 `chiffrage_import_batches`
| Champ | Type | Notes |
|---|---|---|
| id | PK | |
| reference | varchar(64) unique | |
| project_id / budget_id | FK nullable | rattachement |
| file_name / file_storage_path / file_hash_sha256 / file_size / mime_type | | fichier source conservé |
| source_sheet | varchar(100) | ex. `Budget Details` |
| status | enum(`analyzed`,`validated`,`rejected`,`integrated`) | |
| uploaded_by | FK users | |
| uploaded_at / validated_at | timestamptz | |
| rows_total/rows_level5/rows_new/rows_duplicate/rows_invalid/rows_unknown_code/rows_missing_hierarchy/rows_unresolved_formula | int | |
| detected_* | varchar | projet/typologie/devise |
| anomaly_summary | json | |

### 3.8 `chiffrage_import_staged_rows` (verrouillé formules)
| Champ | Type | Notes |
|---|---|---|
| id | PK | |
| batch_id | FK | index |
| row_number | int | |
| level | smallint | 1..5 |
| area_code/element_code/subelement_code/ratio_code | varchar | |
| label_raw | text | |
| option_phase | varchar(100) | |
| quantity_raw / unit_raw / unit_cost_raw | text/numeric | brut |
| formula_origin | text nullable | formule Excel d'origine (ex. `=FTE`) |
| computed_value_in_file | numeric nullable | cached value Excel |
| imported_value | numeric nullable | valeur retenue |
| resolution_status | enum(`resolved`,`unresolved_formula`,`missing`,`invalid_format`) | |
| total_raw / inflation_raw / total_inflation_raw | numeric/text | |
| fingerprint | varchar(64) | index |
| anomaly_codes / anomaly_messages | json | |
| mapped_nomenclature_id | FK nullable | |
| raw_payload | json | colonnes sources conservées |

**Règle** : ne jamais mettre `0` dans `imported_value` pour une formule non résolue sans valeur cachée.

### 3.9 `chiffrage_lines`
| Champ | Type | Notes |
|---|---|---|
| id | PK | |
| version_id | FK | index |
| parent_line_id | FK self nullable | arbre |
| nomenclature_node_id | FK nullable | |
| level | smallint | 1..5 |
| sort_order | int | |
| area_code/element_code/subelement_code/ratio_code | varchar | dénormalisé |
| label | varchar(500) | |
| option_phase | varchar(100) | phase/option |
| is_option | bool | |
| quantity | numeric(16,4) nullable | valeur retenue |
| quantity_formula | text nullable | formule origine |
| quantity_resolution_status | varchar(30) | |
| unit_code | varchar(20) | |
| unit_cost | numeric(16,4) nullable | |
| amount_excl_inflation / inflation_amount / amount_incl_inflation | numeric(16,2) | calculé |
| material_amount / labor_hours / labor_amount | numeric nullable | |
| source_quantity / source_unit_cost / source_amount_excl_inflation / source_amount_incl_inflation | numeric/text nullable | **source importée** |
| is_computed | bool | L1-L4 agrégé, L5 saisie/import |
| anomaly_flags | json | |
| comment | text | |

Index : `(version_id, level)`, `(version_id, nomenclature_node_id)`, `(version_id, area_code, element_code, subelement_code)`, `(version_id, option_phase)`.

### 3.10 `chiffrage_nomenclature_nodes` (verrouillé)
| Champ | Type | Notes |
|---|---|---|
| id | PK | |
| parent_id | FK self nullable | |
| level | smallint | 2 Area, 3 Element, 4 Subelement |
| code | varchar(30) | code métier Excel |
| full_code | varchar(100) unique | clé stable |
| label_fr | varchar(255) | conservé Excel |
| label_en | varchar(255) nullable | |
| typology_scope | enum(`COMMON`,`LOGEMENT`,`SALLE_DE_CULTE`,`HORS_MVP`) | mapping typologie |
| is_active_for_creation | bool | false pour hors MVP |
| default_unit_code | varchar(20) | |
| sort_order | int | |
| is_active | bool | |
| source | varchar(30) | ex. `excel_data` |
| created_at/updated_at | | |

**Mapping seed MVP** : 10/15/19/20/98/99 COMMON (actifs). 30 LOGEMENT (conservé, actif en référentiel ; typologie création LOGEMENT active). 60 SALLE_DE_CULTE actif. 61 SALLE_DE_CULTE/HORS_MVP création (conservé). 40/50 HORS_MVP (conservés, non créables).

### 3.11 Standards (prévu dès modèle, phase 2)
#### `chiffrage_standard_cost_sets`
`id`, `name`, `typology` enum, `territory_code`, `reference_year`, `quality_level`, `currency_code`, `status`, `version`, `valid_from/valid_to`, `source`, `notes`, audit.

#### `chiffrage_standard_cost_lines` (périmètres/unités anticipés)
| Champ | Type | Notes |
|---|---|---|
| id | PK | |
| standard_set_id | FK | |
| nomenclature_node_id | FK | |
| perimeter | enum(`m2_batiment`,`m2_plancher`,`m2_habitable`,`logement`,`place`,`forfait`,`unite`) | obligatoire |
| unit_code | varchar(20) | obligatoire |
| amount | numeric(16,4) | |
| min_amount/max_amount | numeric nullable | |
| notes | text | |

Contrainte unique `(standard_set_id, nomenclature_node_id, perimeter)`.

### 3.12 Référentiels prix (phase 2, modèle prévu)
`chiffrage_reference_sets`, `chiffrage_ratio_definitions`, `chiffrage_ratio_components`, `chiffrage_article_prices` (schéma décrit dans livrable initial, non alimenté au MVP).

### 3.13 Comparaisons (optionnel persistance)
`chiffrage_comparison_runs` (`type`, paramètres, auteur) ; `chiffrage_comparison_results` (`reference_amount`, `project_amount`, `delta_amount`, `delta_percent`, `severity`, `is_comparable`, `incomparability_reason`, `reference_source`). Le MVP peut calculer à la volée sans persister.

## 4. Règles d'intégrité
- `projects.typology` IN valeurs actives MVP pour création (contrôle service).
- `versions.is_baseline=true` => `versions.status='validated'`.
- Au plus 1 baseline active par `project_id`.
- Version validée non modifiable.
- `staged_rows.imported_value` null si formule non résolue sans cached value (jamais 0 par défaut).
- `standard_cost_lines.perimeter` et `unit_code` non nuls.

## 5. Index recommandés
FK, `(project_id, typology)`, `(version_id, level, sort_order)`, `(version_id, option_phase)`, `(ratio_code)`, `(file_hash_sha256)`, `(fingerprint)`, `(nomenclature.full_code)`, unique `(budget_id, version_number)`.