# Écrans et Endpoints API — Module CHIFFRAGE (Version définitive)

## 1. Navigation
- `/chiffrage` — Tableau de bord
- `/chiffrage/projects` — Projets
- `/chiffrage/projects/:id` — Fiche projet
- `/chiffrage/imports` — Imports
- `/chiffrage/referential` — Référentiel analytique
- `/chiffrage/standards` — Standards (placeholder MVP / phase 2)
- `/chiffrage/compare` — Comparaisons

## 2. Écrans (MVP)

| ID | Écran | Objectif | Composants | Droits |
|---|---|---|---|---|
| E1 | Tableau de bord | KPIs portefeuille, derniers imports, alertes (futur) | KPI cards, table, filtres | `chiffrage.view` |
| E2 | Liste projets | Rechercher/filtrer projets | Table, filtres, boutons | `chiffrage.view` |
| E3 | Formulaire projet (modal/page) | Créer/modifier projet typé | Modal/form, validation conditionnelle | `project.create/update` |
| E4 | Fiche projet - Synthèse | Caractéristiques + indicateurs + versions | Cards, sélecteur version | `chiffrage.view` |
| E5 | Fiche projet - Budgets/Versions | Gérer budgets/versions/baseline | Table, actions | `view` + actions selon droit |
| E6 | Détail version (arborescence) | Coûts par poste, options, détail ligne | TreeTable (futur), Table, drawer | `chiffrage.view` |
| E7 | Import Excel (wizard) | Upload/analyse/aperçu/valider | ImportWizard, Table anomalies | `chiffrage.import` |
| E8 | Comparaison | Baseline/version et multi-projets | CompareTable, filtres, badges | `chiffrage.compare` |
| E9 | Référentiel analytique | Consulter nomenclature | Tree/Table | `chiffrage.referential.view` |
| E10 | Standards (phase 2) | Gérer standards | Table/form | `chiffrage.standard.manage` |

## 3. Endpoints API (proposition alignée ForgeAI)

Base : `/chiffrage` (toutes routes protégées par `require_module_enabled("chiffrage")` + permissions).

### 3.1 Projets
| Méthode | Endpoint | Description | Permission |
|---|---|---|---|
| GET | `/projects` | Liste paginée/filtrée | `chiffrage.view` |
| POST | `/projects` | Créer projet (typologie active uniquement) | `chiffrage.project.create` |
| GET | `/projects/{project_id}` | Détail projet | `chiffrage.view` |
| PUT | `/projects/{project_id}` | Modifier projet | `chiffrage.project.update` |
| POST | `/projects/{project_id}/archive` | Archiver/restaurer | `chiffrage.project.archive` |

### 3.2 Budgets
| Méthode | Endpoint | Description | Permission |
|---|---|---|---|
| GET | `/projects/{project_id}/budgets` | Lister budgets | `chiffrage.view` |
| POST | `/projects/{project_id}/budgets` | Créer budget | `chiffrage.project.update` |
| PUT | `/budgets/{budget_id}` | Modifier budget | `chiffrage.project.update` |

### 3.3 Imports
| Méthode | Endpoint | Description | Permission |
|---|---|---|---|
| POST | `/imports/analyze` | Upload + analyse staging (fichier .xlsx, projet/budget cible) | `chiffrage.import` |
| GET | `/imports` | Liste des lots d'import | `chiffrage.view` |
| GET | `/imports/{batch_id}` | Détail lot + anomalies + aperçu | `chiffrage.view` |
| POST | `/imports/{batch_id}/validate` | Valider et intégrer => crée version | `chiffrage.import` + `chiffrage.version.validate` (selon choix) |
| POST | `/imports/{batch_id}/reject` | Rejeter lot | `chiffrage.import` |
| GET | `/imports/{batch_id}/file` | Télécharger fichier source (si autorisé) | `chiffrage.view` |

### 3.4 Versions / lignes
| Méthode | Endpoint | Description | Permission |
|---|---|---|---|
| GET | `/budgets/{budget_id}/versions` | Lister versions | `chiffrage.view` |
| GET | `/versions/{version_id}` | Détail version + paramètres + totaux | `chiffrage.view` |
| GET | `/versions/{version_id}/lines` | Lignes arborescentes (filtres niveau/phase/code) | `chiffrage.view` |
| POST | `/versions/{version_id}/set-baseline` | Définir baseline (version validée uniquement) | `chiffrage.version.baseline` |
| POST | `/versions/{version_id}/validate` | Valider version (rend immuable) | `chiffrage.version.validate` |

### 3.5 Analyse / comparaison
| Méthode | Endpoint | Description | Permission |
|---|---|---|---|
| GET | `/versions/{version_id}/summary` | KPI + agrégats par Area/Element/Subelement | `chiffrage.view` |
| GET | `/projects/{project_id}/comparison/baseline` | Écarts version vs baseline | `chiffrage.compare` |
| POST | `/compare/projects` | Comparaison multi-projets (payload: version_ids, options) | `chiffrage.compare` |
| GET | `/compare/projects/{run_id}` | Résultat comparaison persistée (phase 2 option) | `chiffrage.compare` |

### 3.6 Référentiel
| Méthode | Endpoint | Description | Permission |
|---|---|---|---|
| GET | `/referential/nodes` | Arborescence nomenclature | `chiffrage.referential.view` |
| GET | `/referential/nodes/{node_id}` | Détail poste | `chiffrage.referential.view` |
| POST/PUT | `/referential/nodes` | Admin nomenclature (phase 2) | `chiffrage.referential.manage` |

### 3.7 Standards (phase 2, modèle prévu)
| Méthode | Endpoint | Description | Permission |
|---|---|---|---|
| GET | `/standards` | Liste jeux standards | `chiffrage.view` |
| POST | `/standards` | Créer jeu standard | `chiffrage.standard.manage` |
| GET | `/standards/{set_id}/lines` | Lignes standard | `chiffrage.view` |
| POST | `/standards/{set_id}/lines` | Ajouter ligne standard | `chiffrage.standard.manage` |

## 4. Contrats payload (principes)
- Réponses erreurs : format FastAPI standard (`detail`).
- Listes : `{items, total, page, page_size}` (pattern existant).
- Import analyze response : `{batch_id, status, detected, counters, anomalies[], preview_rows[]}`.
- Comparison response : `{comparable, items[], summary, warnings[]}` avec `incomparability_reason` par indicateur.
- Toutes les valeurs monétaires portent `currency_code` et `source` (imported/calculated) quand pertinent.