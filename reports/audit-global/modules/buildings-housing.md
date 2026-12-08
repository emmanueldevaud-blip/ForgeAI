# Module Bâtiments / Hébergement

## Rôle
- Référentiel immobilier: sites, bâtiments, salles, types de salles/usages (`buildings`).
- Gestion hébergement: logements, occupants, occupations, indisponibilités, planning, imports, emails/templates (`housing`).

## Routes/API principales
- `app/api/buildings.py` (prefix `/buildings`, module `buildings`): CRUD usage-types, room-types, sites, rooms, buildings + suppressions.
- `app/api/housing.py` (prefix `/housing`, module `hebergement`):
  - Dashboard/planning: `GET /housing/dashboard`, `GET /housing/planning`
  - CRUD: `/housing/housings*`, `/housing/occupants*`, `/housing/occupancies*`, `/housing/unavailabilities*`
  - Nettoyage lié hébergement: `/housing/cleanings*` (voir module cleaning)
  - Emails/templates: `/housing/email-templates*`, envoi confirmations/annulations/messages, logs
  - Imports: `POST /housing/imports`, `POST /housing/imports/validate`

## Services / composants clés
- Backend: `app/services/buildings.py`, `app/services/housing.py`, `app/services/housing_import.py`, `app/services/notification.py` (envoi emails/logique notif).
- Modèles: `app/models/buildings.py`, `app/models/housing.py`.
- Frontend: `src/public/js/pages/BuildingsPage.js`, `BuildingRefsPage.js`, `HousingPage.js`, `HousingListPage.js`, `HousingOccupantsPage.js`, `HousingPlanningPage.js`, `HousingImportPage.js`, `HousingEmailTemplatesPage.js`.

## Dépendances
- Auth/RBAC (`require_permission`), gating module (`require_module_enabled`).
- `housing` dépend du référentiel `buildings` (sites/bâtiments/salles).
- SMTP/admin settings pour envoi emails (module dashboard-admin-ui/admin settings).

## Problèmes / risques / dettes
- **Périmètre housing très large** (occupations + cleaning + emails + import) => API monolithique difficile à maintenir.
- **Risque données/import**: endpoints d'import housing (`analyze/validate`) sans tests dédiés visibles; erreurs de mapping possibles.
- **Emails/templates**: envoi et templates/attachments augmentent la surface d'erreurs (SMTP, variables template, pièces jointes).
- **Couplage transversal**: housing réutilise buildings mais aussi des notions de nettoyage/volontaires (frontières de module floues).

## Recommandations concrètes
1. Séparer housing en sous-routeurs (occupancy, cleaning, emails, import) pour lisibilité et tests ciblés.
2. Ajouter tests d'import housing et de collision d'occupation (chevauchements, indisponibilités).
3. Ajouter tests d'envoi email/template (rendu variables, pièces jointes, échecs SMTP).
4. Définir clairement la frontière buildings (référentiel) vs housing (exploitation).

## Priorité
- **P1** (données d'occupation et communications externes).

## Tests existants / manquants
- Existants: `tests/test_buildings.py`.
- Manquants: tests `housing` (CRUD, planning, chevauchements, import, emails/templates, cleanings liés). Aucun `test_housing*.py` identifié.
