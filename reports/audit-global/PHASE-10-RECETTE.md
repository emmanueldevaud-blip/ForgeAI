# Phase 10 — Recette fonctionnelle (exécution)

## Statut global
- Environnement isolé accessible: **OUI** (`http://127.0.0.1:8001`, health 200).
- Login API: **OUI**.
- Données métier synthétiques: **PARTIELLES** (voir PHASE-10-DONNEES.md).
- Recette UI navigateur manuelle complète: **NON exécutée** (pas d'automatisation navigateur disponible dans la session; pas de preuve visuelle).

## Tests exécutés (réels)

| ID | Compte/Rôle | Action | Attendu | Réel | Statut | Anomalie |
|---|---|---|---|---|---|---|
| T01 | admin | POST /auth/login | 200 + tokens | 200 | OK | |
| T02 | admin | GET /housing/dashboard | 200 | 200 | OK | |
| T03 | anonyme | GET /housing/dashboard | 401 | 401 | OK | |
| T04 | noaccess | GET /housing/dashboard | 403 | 403 | OK | |
| T05 | admin | GET /maintenance/dashboard | 200 | 200 | OK | |
| T06 | anonyme | GET /maintenance/dashboard | 401 | 401 | OK | |
| T07 | noaccess | GET /maintenance/dashboard | 403 | 403 | OK | |
| T08 | admin | GET /intendance/expenses/dashboard | 200 | 200 | OK | |
| T09 | admin/noaccess/anonyme | GET /photos?page=1&page_size=1 (API réel) | protégé | 200/403/401 | OK (protégé) | Le chemin `/photos/?...` (slash final) renvoie SPA HTML 200 = faux positif précédent |
| T10 | anonyme | GET /photos/1/file?size=small | 401 | 401 | OK | |
| T11 | noaccess | GET /photos/1/file?size=small | 403 | 403 | OK | |
| T12 | admin | GET /photos/1/file?size=small (photo inexistante) | 404 après auth | 404 | OK | Auth passée, ressource absente |
| T13 | anonyme | GET /photos/1/file?size=small&meta_token=badtoken | 403 | 403 | OK | token invalide rejeté |
| T14 | admin | GET /photos/1/file?size=small&meta_token=badtoken | 403 | 403 | OK | token invalide rejeté |
| T15 | admin | Création building/site/room/housing (API) | 201 | 201 | OK | Données fictives |
| T16 | admin | Création occupant (API) | 201 | 201 | OK | |
| T17 | admin | Création occupation (API) | 201/200 | 422 (payload) | Échec | Schéma occupancy à ajuster (non bloquant) |
| T18 | admin | Création provider/request/work order/contract (API) | 201 | 201 | OK | |
| T19 | admin | Création intendance site/category (API) | 201 | 201 | OK | |
| T20 | admin | Création agenda presence | 201 | 409 | Échec | Règle métier: local requis pour présence sur site |
| T21 | admin | GET /housing/housings /occupants /maintenance/requests /photos?page=1 | données présentes | 200 avec items | OK | Données synthétiques visibles |

## LOT 2 — conclusion Photos
- **Aucune exposition API photos non authentifiée confirmée.**
- Routes `/photos` (liste/recherche/detail/tags etc.) protégées par `require_module_enabled("photos")` + `require_permission("photos.view")` via dépendances.
- `/photos/{id}/file` (public_router) exige `meta_token` valide lié à la photo OU Bearer/cookie + user actif + permission `photos.view`.
- Le 200 observé sur `/photos/?page=1&page_size=1` était la **SPA HTML** (catch-all), pas l'API. Faux positif.
- Point à confirmer métier: endpoint `/photos/.../file` accepte un meta_token (conçu pour publication Instagram) — comportement attendu mais à valider par le produit.

## Non exécutés
- Recette UI navigateur (clics, formulaires, modales, navigation, mobile).
- CRUD UI complet, imports fichiers, PJ upload/download.
- Parcours Story Studio / Community Manager / Agenda complet.
- Profiling perf Photos volume.
- Audit logs externe exhaustif (voir LOT 5 partiel).

## Anomalies
- Aucune anomalie code confirmée nécessitant correctif immédiat dans cette phase.
- Observation: `/api/v1/*` inexistant renvoie SPA 200 (risque de faux positifs monitoring; pas une fuite de données).
