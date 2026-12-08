# Phase 6 — Progression (checkpoint)

## Lot terminé
- **Lot 1 Maintenance (consolidation contrat)** : terminé côté code/contrat, **non validé UI authentifiée**.

## Lot en cours / état
- **Lot 2 Housing** : améliorations sûres livrées (EmailTemplates init/loading/error/retry, Planning erreurs surfacées + bannière retry + extraction helpers `housingPlanningUtils.js`, Cleaning encodage). Refactor profond PlanningPage restant.
- **Lot 3 Dashboards** : smoke endpoints 200 (housing/maintenance/intendance/photos), Photos dashboard carte stockage. Validation UI auth non faite.
- **Lot 4 Photos** : `decoding="async"` ajouté aux images lazy. Pas de réécriture.
- **Lot 5 Story Studio/Agenda** : erreurs silencieuses -> notifyError (AgendaSettings/Import, StoryStudio aperçu). Parcours complets non validés.
- **Lot 6 Design system** : mutualisations existantes réutilisées (DataState/notifyError/confirmModal), 2 utils extraits (maintenanceMappings, housingPlanningUtils). Pas de refonte globale.
- **Lot 7 Qualité transverse** : correctifs console.error silencieux ciblés (Agenda*, GroupsPage/ModulesPage via script, HousingPlanning load), aucun code mort supprimé sans preuve.

## Fichiers modifiés (phase 6 récente)
- Maintenance: `src/public/js/utils/maintenanceMappings.js`, `MaintenanceRequestsPage.js`, `MaintenanceWorkOrdersPage.js`, `MaintenancePreventivePage.js`, `MaintenanceContractsPage.js`, `MaintenanceProvidersPage.js`, `MaintenanceCalendarPage.js`, `tests/frontend/maintenanceMappings.test.mjs`, `reports/audit-global/MAINTENANCE-CONTRAT-FRONT-BACK.md`
- Housing: `HousingEmailTemplatesPage.js`, `HousingPlanningPage.js`, `HousingCleaningPage.js`, `src/public/js/utils/housingPlanningUtils.js`
- Dashboards: `PhotosDashboardPage.js` (stats stockage)
- Photos: `PhotosPage.js` (`decoding="async"`)
- Agenda/Story: `AgendaSettingsPage.js`, `AgendaImportPage.js`, `StoryStudioPage.js`, `AgendaPage.js` (lot précédent)
- Rapports: `reports/audit-global/REVUE-MODULES.md`, `reports/audit-global/PHASE-6-PROGRESSION.md`

## Corrections livrées
- Mapping Maintenance canonique + legacy (statuts/priorités/types/fréquences/number/summaries).
- Contracts aligné sur schéma backend réel (`cost/periodicity/renewal_date/notes`), modal dupliquée supprimée, onglets/lecture seule.
- Providers aligné sur schéma backend réel.
- Calendar Maintenance champs/statuts défensifs.
- Housing EmailTemplates: init try/catch + loading/erreur/retry + messages erreur.
- Housing Planning: erreurs chargement surfacées + helpers extraits + encodage constantes.
- Photos dashboard: carte stockage (si API dispo).
- Photos/Agenda/Story: erreurs silencieuses -> `notifyError`.

## Tests et résultats
- `node --check` OK sur fichiers JS modifiés (maintenance/housing/photos/agenda/story/dashboard/utils/pages admin touchées).
- `node tests/frontend/maintenanceMappings.test.mjs` => 10/10 OK.
- `pytest tests/community_manager/test_lot0_creation.py tests/community_manager/test_lot1_formats.py tests/community_manager/test_v3_publish.py -q` => 95 passed, 7 warnings.
- `pytest tests/test_maintenance_page_size.py tests/test_maintenance_providers.py tests/test_maintenance_contract_attachments.py tests/test_maintenance_writes.py tests/test_maintenance_ai_chat.py -q` => 17 passed, 1 failed (préexistant/hors périmètre: `test_maintenance_ai_chat.py::test_ai_chat_sport_question_uses_sport_context`, signature fake_context).
- Smoke HTTP local (GET 200): `/api/v1/housing/dashboard`, `/api/v1/maintenance/dashboard`, `/api/v1/intendance/expenses/dashboard`, `/api/v1/photos`.

## Blocages / limites
- Pas de validation UI authentifiée navigateur (pas de session/credentials safe) : parcours CRUD/filtres/permissions/drag-drop non prouvés bout-en-bout.
- `hours` fréquence préventive legacy: décision métier requise (support backend ou conversion) ; compat affichage conservée.
- Q8 migration idempotence: non autorisée.
- Meta vidéo FB / retest 2633 / catalogue audio NAS: validation externe.
- Échec test `test_maintenance_ai_chat` préexistant non corrigé.

## Prochaine tâche exacte
1. Lot 3: ajouter contrôles API ciblés dashboards (structure JSON attendue) via scripts read-only locaux; corriger incohérences de champs si trouvées.
2. Lot 4 Photos: auditer endpoints list/photos (taille payload, champs) et réduire appels redondants évidents (garde double-fetch, cache court côté page) sans toucher backend.
3. Lot 5 Agenda/StoryStudio: vérifier persistance/reprise (localStorage/brouillon) et erreurs API sur import/settings/synthesis; corriger cas silencieux.
4. Lot 6: inventaire composants communs (boutons/modales/tableaux/états) et mutualisation minimale.
5. Lot 7: scan duplications/console.error restants et corriger uniquement confirmés.
