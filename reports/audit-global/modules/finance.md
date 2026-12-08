# Module Finance

## Rôle
- Suivi des dépenses d'intendance (import, catégorisation, affectation site, dashboard coûts).
- Pilotage des référentiels financiers associés: sites de dépense, catégories, codes comptes, alias.

## Routes/API principales
- `app/api/intendance.py` (prefix `/intendance`, module activé `intendance`):
  - Dashboard: `GET /intendance/expenses/dashboard`, `GET /intendance/expenses/dashboard/meal-cost-by-site`
  - Dépenses: `GET /intendance/expenses`, `PATCH /intendance/expenses/{expense_id}`, `DELETE /intendance/expenses/{expense_id}`, `POST /intendance/expenses/reassign`
  - Sites: `GET/POST/PATCH/DELETE /intendance/expenses/sites*`, `POST /intendance/expenses/sites/bulk`, `PUT /intendance/expenses/sites/{site_id}/rooms`
  - Référentiels: `GET/POST/PATCH/DELETE /intendance/expenses/categories*`, `/account-codes*`, `/aliases*`
  - Import/export: `POST /intendance/expenses/imports`, `POST /intendance/expenses/imports/{batch_id}/validate`, `GET /intendance/expenses/export-missing`

## Services / composants clés
- Backend: `app/services/intendance_expense.py` (logique métier import/affectation/dashboard), `app/models/intendance_expense.py`.
- Frontend: `src/public/js/pages/IntendanceDashboardPage.js`, `IntendanceExpensesPage.js`.

## Dépendances
- Auth/RBAC (`intendance_view`, `intendance_update`).
- Référentiel bâtiments/salles pour rattachement site/rooms (mapping).
- DB SQLAlchemy.

## Problèmes / risques / dettes
- **Module "intendance" = finance dépenses** mais nommage peu explicite (confusion avec cleaning/purchasing).
- **Import/validation en deux temps**: logique sensible (codes comptes, catégories, sites) avec risque d'erreurs de classification silencieuses.
- **Règles métier concentrées** dans un service unique (`intendance_expense.py`) probablement volumineux.
- **Couverture tests partielle**: tests existants ciblent surtout expense/site rooms mapping, pas tout le workflow.

## Recommandations concrètes
1. Renommer/clarifier le domaine dans la doc UI/API ("Dépenses/Finance intendance") ou découper les namespaces.
2. Ajouter tests sur import complet (doublons, aliases, uncategorized, réassignation, export-missing).
3. Tracer les opérations de réassignation/import (audit métier) pour explicabilité comptable.
4. Extraire les règles de catégorisation/aliasing dans un composant testable séparé.

## Priorité
- **P1** (données financières et imports).

## Tests existants / manquants
- Existants: `tests/test_intendance_expense.py`, `tests/test_intendance_site_rooms_mapping.py`.
- Manquants: tests API bout-en-bout import/validate/export, tests permissions, tests de régression sur dashboard/meal-cost.
