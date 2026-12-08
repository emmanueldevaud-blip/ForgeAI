# Phase 11 — Préparation livraison sécurisée

## LOT 1 — Audit Git (réel)
- Branche: `master`. Worktree sale: **56 modifiés + 13 non suivis** (inclut fix housing commit + fix test ai_chat + fichiers recette Phase 10).
- Aucun reset/clean/checkout/stash/commit/push effectué.

## LOT 2 — Liste blanche (candidats livraison, après revue)
> Ne livrer qu'après autorisation explicite. Exclure les incertains/mixtes.

### A. Backend — candidats validés ciblés
- `app/api/community_manager.py` (CM planification/idempotence/locks) — CM 111 passed.
- `app/services/community_manager/studio.py` (normalisation scheduled) — CM 111 passed.
- `app/core/background_tasks.py` (**non suivi**, scheduler CM claim atomique) — py_compile OK.
- `app/api/housing.py` (suppression import dupliqué) — py_compile OK.
- `app/services/housing.py` (dead code + **fix bloquant commit create/unavailability/quick/delete**) — py_compile OK; bug vérifié en recette.

### B. Frontend — candidats validés ciblés
- `src/public/js/app-erp.js` (routes dashboards additifs).
- `src/public/js/pages/HousingPage.js`, `HousingDashboardPage.js` (new), `HousingListPage.js`, `HousingOccupantsPage.js`, `HousingImportPage.js`, `HousingEmailTemplatesPage.js`, `HousingPlanningPage.js`, `HousingCleaningPage.js`.
- `src/public/js/pages/MaintenanceDashboardPage.js` (new), `MaintenanceRequestsPage.js`, `MaintenanceWorkOrdersPage.js`, `MaintenancePreventivePage.js`, `MaintenanceContractsPage.js`, `MaintenanceProvidersPage.js`, `MaintenanceCalendarPage.js`, `MaintenanceRefsPage.js`.
- `src/public/js/pages/IntendanceExpensesPage.js`, `IntendanceDashboardPage.js`.
- `src/public/js/pages/PhotosDashboardPage.js` (new), `PhotosPage.js`.
- `src/public/js/pages/AgendaPage.js`, `AgendaImportPage.js`, `AgendaSettingsPage.js`, `StoryStudioPage.js`.
- `src/public/js/pages/CommunityManagerPage.js`, `CommunityPublisherPage.js`, `CommunityManagerCalendarPage.js` (vérifier diff précis avant commit).
- `src/public/js/pages/DashboardPage.js`, `SportActivitiesPage.js`, `SportHealthPage.js` (DataState/fiabilisation; vérifier).
- `src/public/js/utils/maintenanceMappings.js`, `housingPlanningUtils.js`, `publisherUtils.js` (new).
- `src/public/js/services/sportApi.js` (fix ciblé).

### C. Tests/docs recette (optionnels selon politique)
- `tests/test_maintenance_ai_chat.py` (fix mock signature).
- `tests/community_manager/test_studio_caption_sync.py` (réalignement contrat).
- `tests/frontend/maintenanceMappings.test.mjs` (new).
- `reports/audit-global/*` (docs revue; ne pas inclure données sensibles - aucun secret détecté).
- `docker-compose.recette.yml`, `scripts/seed_recette.py`, `scripts/seed_recette_data.py` (recette isolée; utiles mais hors prod).

## LOT 2 — Exclus (préexistants / incertains / mixtes)
- `app/main.py` (grosse suppression -529, origine incertaine).
- `app/services/auth.py`, `tests/test_auth.py`.
- `tests/community_manager/test_v3_publish.py` (diff volumineux incertain).
- `tests/community_manager/test_lot0_creation.py`, `test_lot1_formats.py` (préexistants modifiés).
- `src/public/js/components/AppShell.js`.
- `src/public/js/pages/AIAssistantPage.js`, `SurveillancePage.js`, `SportGarminPage.js`.
- `src/public/js/pages/UsersPage.js`, `RolesPage.js`, `PermissionsPage.js` (grosses suppressions).
- `src/public/js/pages/GroupsPage.js`, `ModulesPage.js` (**mixtes**: suppressions préexistantes + petit ajout revue) — isoler manuellement si voulu.
- `src/public/js/pages/AdministrativeProgramsPage.js`, `AuditPage.js`, `BuildingRefsPage.js`, `BuildingsPage.js`, `CleaningVolunteersPage.js`, `DomotiquePage.js`, `EquipmentPage.js`, `EquipmentRefsPage.js`, `ITAssetPage.js`, `ProfilePage.js` (incertains/préexistants).
- `app/core/http_setup.py`, `src/public/js/components/DataState.js`, `Modal.js`, `Toast.js` (non suivis, origine incertaine).
- `reports/orca-story-musique-deploiement-test-reel.md` (préexistant).

## LOT 3 — Validation exécutée
- Pytest ciblé: **193 passed, 11 warnings** (CM lot0/lot1/v3_publish/caption_sync + maintenance ciblés + maintenance_ai_chat + auth).
- `py_compile` OK: `app/api/community_manager.py`, `app/services/community_manager/studio.py`, `app/core/background_tasks.py`, `app/api/housing.py`, `app/services/housing.py`.
- `node --check` OK: app-erp + pages clés Housing/Maintenance/Photos/Publisher/utils.
- Scan secrets (rapide) sur candidats: aucun motif évident.
- Non exécutés: suite pytest complète, E2E navigateur, recette UI complète, validation mobile réelle.

## LOT 4 — Sauvegarde (avant toute livraison)
- Ne pas modifier le worktree. Sauvegarder par copie hors repo (ex: `D:\ForgeAI-backup-2026-12-08-phase11\`) incluant fichiers modifiés/non suivis listés.
- Conserver `git status --short` + `git diff --stat` + ce rapport.
- Vérifier qu'aucun `.env`, secret, dump DB prod, donnée recette sensible n'est inclus dans les commits.
- Retour arrière: conserver patch/snapshot; sur VPS prévoir backup DB + image/tag précédent.

## LOT 5 — Commits proposés (APRÈS autorisation explicite uniquement)
1. `fix(housing): persist create flows and cleanup dead code` (app/api/housing.py, app/services/housing.py)
2. `fix(cm): normalize scheduled publish and harden idempotence` (app/api/community_manager.py, app/services/community_manager/studio.py, app/core/background_tasks.py)
3. `fix(ui): housing/maintenance/intendance/photos/agenda reliability` (pages + utils + dashboards + app-erp routes)
4. `test: align maintenance ai chat mock and add maintenance mappings tests` (tests ciblés)
5. `chore(recette): add isolated docker recipe env and seed scripts` (optionnel)

## LOT 6 — Préparation VPS (analyse, aucune action)
- Cible: `forgeai-vps`, chemin `/var/www/forgeai` (selon mémoire projet). Processus connu: `git pull --ff-only`, `alembic upgrade head`, `docker compose up -d --build`, vérif `/health`.
- Avant déploiement: backup DB + backup `.env` existant + tag/commit courant.
- Migrations: Q8 idempotence publication **non autorisée** et non incluse. Ne pas exécuter de migration non validée.
- Rollback: revenir commit précédent + rebuild; restauration DB uniquement si migration destructive (à éviter).

## LOT 7 — Risques
- P0: worktree sale mélangé; risque d'embarquer fichiers incertains.
- P0: `app/main.py` exclu mais modifié localement (ne pas le committer ni le perdre).
- P1: recette UI non faite; Photos 136k non mesuré.
- P1: composants partagés DataState/Modal/Toast non suivis et origine incertaine.
- P2: endpoints `/api/v1/*` donnent SPA 200 (faux positifs monitoring).

## Actions nécessitant autorisation explicite
1. Autoriser la liste blanche exacte de fichiers à committer (ou la corriger).
2. Autoriser création des commits atomiques proposés.
3. Autoriser push GitHub.
4. Autoriser déploiement VPS (plus tard) + éventuelle migration Q8 (séparément).
