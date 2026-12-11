# Matrice de traçabilité — Module CHIFFRAGE (MVP)

Légende : MVP = inclus Lot 0-5 + comparaison baseline/multi-projets (Lot 7 partiel). Phase 2 = Lot 6/7 complet/8/9.

| Besoin métier | Règle / critère | Écran | Endpoint(s) | Données (tables/champs) | Statut |
|---|---|---|---|---|---|
| Créer un projet | Typologies actives = LOGEMENT, SALLE_DE_CULTE uniquement | E3 | `POST /chiffrage/projects` | `chiffrage_projects.typology/status/...` | MVP |
| Distinguer logements / salles de culte | Formulaire conditionnel + champs spécifiques | E3, E4 | `POST/PUT /projects`, `GET /projects/{id}` | `chiffrage_project_housing`, `chiffrage_project_worship` | MVP |
| Conserver nomenclature Excel | Codes/libellés/niveaux conservés, y compris zones hors périmètre | E9 | `GET /referential/nodes` | `chiffrage_nomenclature_nodes(code,full_code,label_fr,level,typology_scope,source)` | MVP |
| Distinguer commun/spécifique | Portée typologie sur postes | E9, E6 | `GET /referential/nodes` | `nomenclature_nodes.typology_scope` | MVP |
| Typologies non supportées non créables | Mapping 60->SALLE_DE_CULTE, 30->LOGEMENT ; 40/50/61 non proposées en création | E3 | `POST /projects` (validation) | `projects.typology` + règle service + mapping seed | MVP |
| Importer budget Excel | Cibler `Tab_Chiffrage`, staging + aperçu + validation | E7 | `POST /imports/analyze`, `GET /imports/{id}`, `POST /imports/{id}/validate` | `chiffrage_import_batches`, `chiffrage_import_staged_rows` | MVP |
| Ne pas perdre données source | Fichier + brut + hash + anomalies conservés | E7, E5 | `POST /imports/analyze`, `GET /imports/{id}`, `GET /imports/{id}/file` | `import_batches.file_*`, `staged_rows.raw_payload/formule_origine/valeur_calculee_fichier` | MVP |
| Gérer formules Excel | Conserver formule, cached value, valeur importée, statut, anomalie ; pas de 0 silencieux | E7 (anomalies), E6 (détail ligne) | `GET /imports/{id}`, `GET /versions/{id}/lines` | `staged_rows.formule_origine/valeur_calculee_fichier/valeur_importee/statut_resolution/anomalie_codes` | MVP |
| Exclure feuilles explicatives/référentiels | `*-Explications` et Ratios/Articles non intégrés comme budget | E7 | `POST /imports/analyze` | `import_batches.source_sheet`, contrôles service | MVP |
| Versionner sans écrasement | Nouvel import = nouveau batch/version | E5, E7 | `POST /imports/{id}/validate`, `GET /budgets/{id}/versions` | `chiffrage_versions`, `import_batches` | MVP |
| Baseline = version validée | Baseline sur version validée unique par projet | E5 | `POST /versions/{id}/set-baseline` | `chiffrage_versions.is_baseline/status`, contrainte service | MVP |
| Version validée immuable | Pas de modification après validation ; correction = nouvelle version | E5, E6 | `POST /versions/{id}/validate` | `chiffrage_versions.status/validated_at` | MVP |
| Visualiser coûts par poste | Arborescence Area>Element>Subelement>lignes | E6 | `GET /versions/{id}/lines`, `GET /versions/{id}/summary` | `chiffrage_lines`, `nomenclature_nodes` | MVP |
| Coût total / agrégats | Totaux recalculés serveur, base vs options | E4, E6 | `GET /versions/{id}`, `GET /versions/{id}/summary` | `chiffrage_versions.total_*`, `chiffrage_lines` | MVP |
| Ratio coût/m² bâtiment | Si `building_area_m2` présent | E4, E8 | `GET /versions/{id}/summary`, `POST /compare/projects` | `chiffrage_projects.building_area_m2`, métriques version | MVP |
| Ratio coût/m² plancher | Si `floor_area_m2` présent | E4, E8 | idem | `chiffrage_projects.floor_area_m2` | MVP |
| Ratio coût/m² habitable | LOGEMENT + surface habitable présente | E4, E8 | idem | `project_housing.total_habitable_area_m2` | MVP |
| Coût/logement | LOGEMENT + nb logements > 0 | E4, E8 | idem | `project_housing.housing_units_count` | MVP |
| Coût/place | SALLE_DE_CULTE + capacité > 0 | E4, E8 | idem | `project_worship.seating_capacity` | MVP |
| Comparaison vs baseline/version | Écarts €, % par poste (L1-L4), ajout/suppression/modif, top écarts, seuils 5/15% ; détail L5 quantité/PU/deltas (unités compatibles) | E8 | `GET /chiffrage/projects/{id}/comparison/versions` | `chiffrage_versions`, `chiffrage_lines` (agrégats L1-L4 + L5 qty/PU) | MVP (Lot 5 finalisé) |
| Comparaison multi-projets | Sélection projets/versions, tableau comparatif | E8 | `POST /compare/projects` | `projects`, `versions`, `lines/metrics` | MVP |
| Contrôle comparabilité | Typologie/devise/unité/périmètre ; refus/signalement | E8 | `POST /compare/projects` | `is_comparable`, `incomparability_reason`, paramètres devise/unité/périmètre | MVP |
| Standards (modèle anticipé) | Unités/périmètres prêts, moteur différé | E10 | `/standards*` (phase 2) | `chiffrage_standard_cost_sets/lines(perimeter,unit_code,typology,...)` | Phase 2 (modèle prêt MVP) |
| Comparaison vs standard | Écarts vs standard applicable | E8/E10 | futur | `standard_cost_*`, `comparison_*` | Phase 2 |
| Import Ratios/Articles | Base prix versionnée | futur | futur | `chiffrage_reference_sets/ratio_definitions/article_prices` | Phase 2 |