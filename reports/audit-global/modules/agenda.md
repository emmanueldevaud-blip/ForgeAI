# Module Agenda

## Rôle
- Planning de présence des utilisateurs (vue planning, saisie présence, auto-assignation).
- Import de plannings (batch + lignes stagées + validation).
- Paramètres agenda et synthèse.

## Routes/API principales
- `app/api/agenda.py` (prefix `/agenda`):
  - `GET /agenda/planning` -> `get_planning`
  - `GET/PUT /agenda/settings` -> `get_settings` / `update_settings`
  - `GET /agenda/groups`, `GET /agenda/users`
  - `POST /agenda/presences`, `POST /agenda/presences/auto-assign`, `PATCH /agenda/presences/{presence_id}`, `DELETE /agenda/presences/{presence_id}`
  - `GET /agenda/synthesis`
  - Import: `POST /agenda/imports`, `GET /agenda/imports`, `GET /agenda/imports/{batch_id}`, `GET /agenda/imports/{batch_id}/rows`, `PATCH /agenda/imports/{batch_id}/rows/{row_id}`, `POST /agenda/imports/{batch_id}/validate`

## Services / composants clés
- Backend: `app/services/agenda.py` (logique planning/presences/synthèse), `app/services/agenda_import.py` (analyse/validation import), `app/services/rbac.py` (contrôle permissions).
- Modèle: `app/models/agenda.py`.
- Schémas: `app/schemas/agenda.py`.
- Frontend: `src/public/js/pages/AgendaPage.js`, `AgendaImportPage.js`, `AgendaSettingsPage.js`, `AgendaSynthesisPage.js`.

## Dépendances
- Auth/RBAC (`app/api/deps.py`, permissions `agenda_*`).
- Utilisateurs/groupes RBAC pour affectations et filtrage.
- DB SQLAlchemy async.

## Problèmes / risques / dettes
- **Permissions fines nombreuses** (`agenda_view`, `agenda_manage_own_presence`, `agenda_manage_team_presence`, `agenda_manage_settings`, `agenda_view_synthesis`, `agenda_import`) : risque d'oubli sur nouveaux endpoints.
- **Workflow import en plusieurs étapes** (batch/rows/validate) sans preuve de tests d'import robustes -> risque de régression sur formats/erreurs de parsing.
- **Couplage UI/planning**: plusieurs pages front (planning/import/settings/synthesis) pour un même domaine, risque de divergence des règles métier côté client.
- **Auto-assignation** (`/presences/auto-assign`) = logique métier sensible (risque d'affectations inattendues) peu observable sans audit métier dédié.

## Recommandations concrètes
1. Ajouter tests d'intégration sur le flux import complet (analyse -> correction ligne -> validation -> effets en base).
2. Journaliser les opérations d'auto-assignation (qui, quand, périmètre, résultat) via `app/services/audit.py`.
3. Centraliser les règles de droits côté service (pas seulement dans les routes) pour réutilisation.
4. Documenter les formats d'import acceptés et les cas d'erreur dans `docs/`.

## Priorité
- **P2** (module métier important, risque fonctionnel modéré).

## Tests existants / manquants
- Existants: `tests/test_agenda.py`.
- Manquants: tests import (fichiers invalides, doublons, fuseaux/dates), tests permissions par rôle, tests de non-régression auto-assignation et synthesis.
