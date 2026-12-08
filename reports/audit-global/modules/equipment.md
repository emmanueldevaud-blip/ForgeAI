# Module Équipements

## Rôle
- Gestion du référentiel des types d'équipements et des équipements.
- Suivi d'activation/désactivation et rattachement (site/bâtiment/salle/fournisseur) via le modèle.

## Routes/API principales
- `app/api/equipment.py` (prefix `/equipment`, protégé par `require_module_enabled("maintenance")` + permissions):
  - Types: `GET /equipment/types`, `GET /equipment/types/{equipment_type_id}`, `POST /equipment/types`, `PATCH /equipment/types/{equipment_type_id}`, `DELETE /equipment/types/{equipment_type_id}`
  - Équipements: `GET /equipment`, `GET /equipment/{equipment_id}`, `POST /equipment`, `PATCH /equipment/{equipment_id}`, `PATCH /equipment/{equipment_id}/deactivate`, `DELETE /equipment/{equipment_id}`

## Services / composants clés
- Backend: `app/services/equipment.py` (CRUD/listing, pagination, erreurs métier), `app/api/deps.py` pour RBAC/module.
- Modèles: `app/models/equipment.py` (`EquipmentType`, `Equipment`, enums catégorie/statut).
- Frontend: `src/public/js/pages/EquipmentPage.js`, `EquipmentRefsPage.js`.

## Dépendances
- Dépend du module `maintenance` côté activation (`require_module_enabled("maintenance")`).
- Liens métier vers bâtiments/sites/salles (`app/models/buildings.py`) et maintenance (work orders/contrats utilisent `equipment_id`).
- Permissions `equipment_*`.

## Problèmes / risques / dettes
- **Couplage au module maintenance**: l'API equipment est bloquée si le module `maintenance` est désactivé (choix de gating potentiellement surprenant pour un référentiel partagé).
- **Risque de suppression**: endpoint `DELETE /equipment/{equipment_id}` présent; selon contraintes FK, peut échouer ou créer incohérences historiques (préférer désactivation).
- **Pas de test dédié visible**: aucun `tests/test_equipment*.py` trouvé.
- **Doublon conceptuel référentiels**: types d'équipement gérés ici, mais d'autres référentiels (IT, maintenance, bâtiments) suivent des patterns similaires sans composant mutualisé.

## Recommandations concrètes
1. Clarifier le gating: autoriser lecture equipment sans maintenance si utilisé par d'autres modules, ou documenter la dépendance.
2. Restreindre/sécuriser la suppression (soft-delete/désactivation par défaut, contrôle d'usage avant delete).
3. Ajouter tests CRUD + permissions + désactivation/suppression avec équipements liés à des OT.
4. Mutualiser le pattern "référentiel + pagination + filtres" pour réduire la dette.

## Priorité
- **P2**.

## Tests existants / manquants
- Existants: aucun test dédié identifié.
- Manquants: tests API/service equipment, tests de contraintes FK (equipment lié à maintenance/contract/asset), tests RBAC.
