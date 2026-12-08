# Module Piscines (Domotique)

## Rôle
- Pilotage de la filtration/piscines via domotique (modes auto/manuel, sorties, capteurs).
- Gestion des cycles, profils, historique/événements, configuration Raspberry.

## Routes/API principales
- `app/api/domotique.py` (prefix `/domotique`, module `domotique`): 
  - Statut/historique: `GET /domotique/status`, `/history`, `/events`
  - Cycles: `GET/POST /domotique/cycle(s)`, `start/pause/stop/advance`
  - Commandes/config: `POST /domotique/manual`, `POST /domotique/outputs/{index}/mode`, `PUT /domotique/outputs/{output_id}`, `PUT /domotique/sensors/{sensor_id}`
  - Profils: CRUD `/domotique/profiles*`
  - Config/connectivité: `GET/PUT /domotique/config`, `POST /domotique/config/test`
  - Surveillance (caméras) sous même préfixe: `/domotique/surveillance/*` (voir note)

## Services / composants clés
- Backend: `app/services/domotique/engine.py`, `cycles.py`, `raspberry.py`, `seed.py`, `app/services/domotique/__init__.py`.
- Modèle: `app/models/domotique.py`.
- Frontend: `src/public/js/pages/DomotiquePage.js`, `DomotiqueConfigPage.js`, `SurveillancePage.js`.

## Dépendances
- Auth/RBAC (`domotique_view/update`).
- Matériel/agent Raspberry (connectivité réseau, API distante).
- Scheduler/temps réel (cycles automatiques).

## Problèmes / risques / dettes
- **Module "pools" en réalité domotique globale**: le même routeur inclut aussi la surveillance caméras -> périmètre plus large que "piscines".
- **Commandes matérielles sensibles** (`manual`, changement mode sortie, start/stop cycle): risque sécurité/sûreté si permissions mal configurées.
- **Dépendance matériel externe** (Raspberry) = modes dégradés à gérer (timeouts, indisponibilité).
- **Couverture test limitée visible** (`test_domotique.py` présent, mais profondeur non visible sur toutes les commandes).

## Recommandations concrètes
1. Séparer formellement "Piscines/Filtration" et "Surveillance" (routeurs/services/modules) ou documenter le regroupement.
2. Ajouter audit des actions manuelles/cycle (qui a déclenché quoi, quand).
3. Durcir la gestion d'erreurs/timeouts côté Raspberry et remonter états explicites UI.
4. Étendre tests aux transitions de cycle et commandes manuelles refusées/invalides.

## Priorité
- **P1** (pilotage matériel/impact terrain).

## Tests existants / manquants
- Existants: `tests/test_domotique.py`.
- Manquants: tests de sécurité/permissions sur commandes manuelles, tests de robustesse perte connexion Raspberry, tests cycles long-running.
