# Module Maintenance / Interventions

## Rôle
- Gestion de la maintenance: demandes, ordres de travail (OT), interventions, pièces, coûts, contrats, prestataires, plans préventifs.
- Tableau de bord maintenance.

## Routes/API principales
- `app/api/maintenance.py` (prefix `/maintenance`, RBAC `maintenance_*`):
  - Dashboard: `GET /maintenance/dashboard`
  - Prestataires: `GET/POST/PATCH /maintenance/providers*`
  - Pièces: `GET/POST/PATCH /maintenance/parts*`
  - Contrats + pièces jointes: `GET/POST/PATCH /maintenance/contracts*`, `GET/POST /maintenance/contracts/{contract_id}/attachments`, `GET /maintenance/attachments/{attachment_id}/download`, `DELETE /maintenance/attachments/{attachment_id}`
  - Demandes: `GET/POST/PATCH /maintenance/requests*`, `POST /maintenance/requests/{request_id}/create-work-order`
  - OT: `GET/POST/PATCH /maintenance/work-orders*`, intervenants (`/work-orders/{wo_id}/intervenants*`), interventions, pièces OT, coûts
  - Plans préventifs: `GET/POST/PATCH /maintenance/plans*`

## Services / composants clés
- Backend: `app/services/maintenance.py` (logique CRUD/métier), `app/models/maintenance.py` (Provider, Part, Contract, Attachment, Request, WorkOrder, Intervention, Costs, PreventivePlan...).
- Frontend: `src/public/js/pages/MaintenanceRequestsPage.js`, `MaintenanceWorkOrdersPage.js`, `MaintenanceProvidersPage.js`, `MaintenanceContractsPage.js`, `MaintenancePreventivePage.js`, `MaintenanceCalendarPage.js`, `MaintenanceRefsPage.js`.

## Dépendances
- Équipements (`app/models/equipment.py`, FK `equipment_id`).
- Utilisateurs/RBAC (créateur, intervenants, validation permissions).
- Stockage fichiers pour pièces jointes contrats (chemins/attachments).

## Problèmes / risques / dettes
- **Surface API très large** (un seul routeur) -> fichier/contrat de service volumineux, risque de régressions transverses.
- **Gestion pièces jointes**: téléchargement/suppression d'attachments (chemins fichiers) = risque sécurité (contrôle d'accès/path traversal) à vérifier dans `app/services/maintenance.py`.
- **Flux métier complexe** (demande -> OT -> interventions/coûts/pièces) avec beaucoup d'états; peu de tests visibles sur transitions complètes.
- **Pagination/filtrage** hétérogènes (ex. `page_size`/`max_rows_per_page` côté service) à surveiller pour perf.

## Recommandations concrètes
1. Découper `api/maintenance.py` / `services/maintenance.py` par sous-domaines (requests, work-orders, contracts, plans).
2. Ajouter tests d'intégration sur le flux complet demande -> OT -> clôture (coûts/pièces/intervenants).
3. Vérifier/forcer les contrôles d'accès et de chemin sur les attachments (download/delete).
4. Ajouter contraintes/transactions explicites sur opérations multi-tables (création OT depuis demande, ajout coûts/pièces).

## Priorité
- **P1** (module opérationnel central, nombreux effets de bord).

## Tests existants / manquants
- Existants: `tests/test_maintenance_ai_chat.py`, `tests/test_maintenance_contract_attachments.py`, `tests/test_maintenance_page_size.py`, `tests/test_maintenance_providers.py`, `tests/test_maintenance_writes.py`.
- Manquants: tests transitions d'état bout-en-bout, tests permissions par action, tests suppression/download attachment malveillant, tests plans préventifs/calendrier.
