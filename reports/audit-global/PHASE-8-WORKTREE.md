# Phase 8 — Cartographie du worktree (lecture seule)

Date: 2026-12-07  
Dépôt: `D:\ForgeAI` (master) — worktree **sale**.

## Constats Git (preuves)
- `git diff --cached --stat` : vide (aucun index/staging).
- `git status --short` : 55 fichiers modifiés (`M`) + 10 chemins non suivis (`??`).
- `git diff --numstat` collecté (voir section fichiers).

## Règle appliquée
- Aucune modification applicative effectuée pendant ce lot.
- Aucune attribution certaine sans preuve. Les éléments marqués "incertain" ne doivent pas être écrasés.

## Fichiers modifiés (M) — cartographie

| Fichier | + / - | Attribution probable | Commentaire |
|---|---:|---|---|
| app/api/community_manager.py | 76/6 | **Lié revue (Phase 1-6)** | Correctifs CM (publish/schedule/story lock/dédup/commentaires A04) faits pendant revue. |
| app/api/housing.py | 0/1 | **Lié revue** | Suppression import dupliqué `analyze_import/validate_import`. |
| app/main.py | 71/529 | **Préexistant / incertain (NON revue)** | Grosse suppression; non modifié volontairement pendant cette revue. Ne pas toucher. |
| app/services/auth.py | 2/1 | **Préexistant / incertain** | Hors périmètre revue. |
| app/services/community_manager/studio.py | 11/11 | **Lié revue** | Normalisation planning `scheduled` etc. |
| app/services/housing.py | 0/23 | **Lié revue** | Suppression méthodes mortes dupliquées create/update occupancy. |
| src/public/js/app-erp.js | 55/0 | **Lié revue** | Routes additifs dashboards Maintenance/Photos. |
| src/public/js/components/AppShell.js | 33/1 | **Préexistant / incertain** | Non touché par revue. |
| src/public/js/pages/AIAssistantPage.js | 11/2 | **Préexistant / incertain** | Hors périmètre. |
| src/public/js/pages/AdministrativeProgramsPage.js | 9/7 | **Préexistant / incertain** | Hors périmètre. |
| src/public/js/pages/AgendaImportPage.js | 15/5 | **Lié revue** | notifyError erreurs silencieuses. |
| src/public/js/pages/AgendaPage.js | 6/14 | **Lié revue** | notifyError erreurs clés. |
| src/public/js/pages/AgendaSettingsPage.js | 4/3 | **Lié revue** | notifyError erreurs silencieuses. |
| src/public/js/pages/AuditPage.js | 3/18 | **Préexistant / incertain** | Nettoyage/DataState possible antérieur; non certain. |
| src/public/js/pages/BuildingRefsPage.js | 2/17 | **Préexistant / incertain** | Non touché explicitement. |
| src/public/js/pages/BuildingsPage.js | 7/21 | **Préexistant / incertain** | Non touché explicitement. |
| src/public/js/pages/CleaningVolunteersPage.js | 14/5 | **Préexistant / incertain** | Non touché explicitement. |
| src/public/js/pages/CommunityManagerCalendarPage.js | 17/2 | **Lié revue (probable)** | Ajustements calendrier CM antérieurs à cette session. |
| src/public/js/pages/CommunityManagerPage.js | 4/3 | **Lié revue** | notifyError. |
| src/public/js/pages/CommunityPublisherPage.js | 16/67 | **Lié revue** | Extraction helpers vers `publisherUtils.js` (Lot 2). |
| src/public/js/pages/DashboardPage.js | 18/2 | **Lié revue** | DataState/erreur (phase précédente). |
| src/public/js/pages/DomotiquePage.js | 2/1 | **Préexistant / incertain** | Petit changement. |
| src/public/js/pages/EquipmentPage.js | 16/11 | **Préexistant / incertain** | Non touché explicitement. |
| src/public/js/pages/EquipmentRefsPage.js | 6/9 | **Préexistant / incertain** | Non touché explicitement. |
| src/public/js/pages/GroupsPage.js | 9/60 | **Mixte/incertain** | Grosse suppression préexistante probable + petit ajout notifyError par revue. |
| src/public/js/pages/HousingCleaningPage.js | 6/4 | **Lié revue** | notifyError/encodage partiel. |
| src/public/js/pages/HousingEmailTemplatesPage.js | 55/15 | **Lié revue** | init try/catch loading/error/retry + messages/encodage. |
| src/public/js/pages/HousingImportPage.js | 17/4 | **Lié revue** | Bug stays + disable input. |
| src/public/js/pages/HousingListPage.js | 17/8 | **Lié revue** | loading/erreur. |
| src/public/js/pages/HousingOccupantsPage.js | 43/24 | **Lié revue** | loading/erreur/retry. |
| src/public/js/pages/HousingPage.js | 50/17 | **Lié revue** | Dashboard onglet + labels/titres. |
| src/public/js/pages/HousingPlanningPage.js | 83/106 | **Lié revue** | loadData notifyError/bannière + extraction helpers + encodage. |
| src/public/js/pages/ITAssetPage.js | 7/9 | **Préexistant / incertain** | Non touché explicitement. |
| src/public/js/pages/IntendanceDashboardPage.js | 5/0 | **Lié revue** | try/catch notifyError. |
| src/public/js/pages/IntendanceExpensesPage.js | 22/14 | **Lié revue** | try/catch notifyError + empty state. |
| src/public/js/pages/MaintenanceCalendarPage.js | 3/2 | **Lié revue** | notifyError + mapping défensif. |
| src/public/js/pages/MaintenanceContractsPage.js | 222/261 | **Lié revue** | Réécriture alignée contrat backend + modal/onglets. |
| src/public/js/pages/MaintenancePreventivePage.js | 16/23 | **Lié revue** | mapping canonique. |
| src/public/js/pages/MaintenanceProvidersPage.js | 67/68 | **Lié revue** | alignement schéma backend. |
| src/public/js/pages/MaintenanceRefsPage.js | 21/3 | **Lié revue** | loading/erreur/double fetch. |
| src/public/js/pages/MaintenanceRequestsPage.js | 26/33 | **Lié revue** | mapping canonique. |
| src/public/js/pages/MaintenanceWorkOrdersPage.js | 17/39 | **Lié revue** | mapping canonique. |
| src/public/js/pages/ModulesPage.js | 5/27 | **Mixte/incertain** | DataState préexistant probable + petit ajout notifyError possible. |
| src/public/js/pages/PermissionsPage.js | 4/63 | **Préexistant / incertain** | Grosse suppression non revue. |
| src/public/js/pages/PhotosPage.js | 29/18 | **Lié revue** | bouton dashboard + decoding async. |
| src/public/js/pages/ProfilePage.js | 3/2 | **Préexistant / incertain** | Non touché explicitement. |
| src/public/js/pages/RolesPage.js | 7/123 | **Préexistant / incertain** | Grosse suppression non revue. |
| src/public/js/pages/SportActivitiesPage.js | 2/1 | **Lié revue (probable)** | DataState phase précédente. |
| src/public/js/pages/SportGarminPage.js | 16/2 | **Préexistant / incertain** | Non touché explicitement. |
| src/public/js/pages/SportHealthPage.js | 3/2 | **Lié revue (probable)** | DataState phase précédente. |
| src/public/js/pages/StoryStudioPage.js | 23/7 | **Lié revue** | notifyError aperçu. |
| src/public/js/pages/SurveillancePage.js | 6/1 | **Préexistant / incertain** | Non touché explicitement. |
| src/public/js/pages/UsersPage.js | 10/134 | **Préexistant / incertain** | Grosse suppression non revue. |
| src/public/js/services/sportApi.js | 2/2 | **Lié revue** | fix `generateCommunityTopics` + `validateStoryDraft`. |
| tests/community_manager/test_lot0_creation.py | 17/8 | **Préexistant / incertain** | Modifié avant cette session (présent au départ). |
| tests/community_manager/test_lot1_formats.py | 13/13 | **Préexistant / incertain** | Modifié avant cette session. |
| tests/community_manager/test_studio_caption_sync.py | 11/3 | **Lié revue** | Réalignement test contrat hashtags (phase précédente). |
| tests/community_manager/test_v3_publish.py | 147/58 | **Préexistant / incertain** | Gros diff préexistant. |
| tests/test_auth.py | 1/1 | **Préexistant / incertain** | Hors périmètre. |

## Fichiers non suivis (??) — cartographie

| Chemin | Attribution probable | Commentaire |
|---|---|---|
| app/core/background_tasks.py | **Lié revue** | Scheduler CM claim atomique/compat scheduled. (Actuellement non suivi selon git status.) |
| app/core/http_setup.py | **Préexistant / incertain** | Non créé par cette phase 8; origine à confirmer. |
| reports/audit-global/ | **Lié revue** | Rapports générés/mis à jour pendant la revue. |
| reports/orca-story-musique-deploiement-test-reel.md | **Préexistant** (connu mémoire) | Rapport non suivi préexistant. |
| src/public/js/components/DataState.js | **Préexistant / incertain** | Utilisé par revue, existence antérieure possible. |
| src/public/js/components/Modal.js | **Préexistant / incertain** | Non créé explicitement en phase 8. |
| src/public/js/components/Toast.js | **Préexistant / incertain** | Non créé explicitement en phase 8. |
| src/public/js/pages/HousingDashboardPage.js | **Lié revue** | Nouveau dashboard housing. |
| src/public/js/pages/MaintenanceDashboardPage.js | **Lié revue** | Nouveau dashboard maintenance. |
| src/public/js/pages/PhotosDashboardPage.js | **Lié revue** | Nouveau dashboard photos. |
| src/public/js/utils/ | **Lié revue (mixte)** | Contient `publisherUtils.js`, `maintenanceMappings.js`, `housingPlanningUtils.js` ajoutés pendant revue. |
| tests/frontend/maintenanceMappings.test.mjs | **Lié revue** | Test mapping Maintenance. |

## Zones sensibles (ne pas toucher sans preuve)
- `app/main.py` : grosse suppression non attribuée à la revue.
- `app/services/auth.py`, `test_auth.py` : hors périmètre.
- Pages avec grosses suppressions non auditées explicitement: `UsersPage.js`, `RolesPage.js`, `PermissionsPage.js`, `GroupsPage.js` (mixte), `ModulesPage.js` (mixte), `SportGarminPage.js`, `SurveillancePage.js`, `AIAssistantPage.js`.
- `tests/community_manager/test_v3_publish.py` (diff volumineux, origine incertaine).

## Recommandation immédiate
- Ne faire **aucun** `git add/commit/reset/checkout/stash/clean`.
- Avant toute mise en production: audit ciblé des fichiers "préexistants/incertains" et séparation en lots validés.
