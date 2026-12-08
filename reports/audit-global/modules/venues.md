# Module Lieux / Venues

## Rôle
- Pas de module "venues" dédié. Le concept de lieu est couvert par le référentiel bâtiments/sites/salles.

## Routes/API principales
- `app/api/buildings.py` (prefix `/buildings`): CRUD `sites`, `buildings`, `rooms`, `room-types`, `usage-types`.
- Usage transversal :
  - Hébergement (`app/api/housing.py`) rattache les logements/occupations aux bâtiments/salles.
  - Maintenance/équipements rattachent les équipements aux sites/bâtiments/salles.
  - Sport utilise des lieux côté modèle/service (`SportVenue` dans `app/models/sport.py`, vues sport) mais pas d'API venue dédiée.

## Services / composants clés
- Backend: `app/services/buildings.py`, modèles `app/models/buildings.py`.
- Frontend: `src/public/js/pages/BuildingsPage.js`, `BuildingRefsPage.js`.

## Dépendances
- Auth/RBAC `buildings_*`.
- Base de données relationnelle (FK depuis housing/equipment/maintenance).

## Problèmes / risques / dettes
- **Terminologie ambiguë**: "venues" demandé, implémentation "sites/bâtiments/salles" + "sport venues" séparé.
- **Duplication conceptuelle possible** entre lieux bâtiments et lieux sport (`SportVenue`) sans référentiel unifié.
- **Gouvernance référentiel**: suppressions sites/bâtiments/salles peuvent impacter plusieurs modules.

## Recommandations concrètes
1. Établir un référentiel de lieux canonique (sites/bâtiments/salles) et mapper les venues sport dessus.
2. Ajouter règles d'intégrité/soft-delete et contrôles d'usage avant suppression.
3. Documenter la taxonomie (site/bâtiment/salle/type/usage).

## Priorité
- **P2** (référentiel transverse).

## Tests existants / manquants
- Existants: `tests/test_buildings.py`.
- Manquants: tests d'intégration inter-modules (suppression lieu référencé par housing/equipment/maintenance), tests d'unification avec venues sport.
