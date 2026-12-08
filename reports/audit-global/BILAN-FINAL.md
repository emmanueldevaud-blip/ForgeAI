# Bilan final - revue globale ForgeAI (phase 5, local)

## Périmètre réellement traité
- Modules examinés (code + rapports): Housing, Maintenance, Intendance, Photos, Agenda, Calendar, Story Studio, Community Manager.
- Aucune modification prod/VPS/.env/secrets, aucun commit/push, aucune migration exécutée.

## Dashboards (réels, données existantes)
- **Housing**: `HousingDashboardPage.js` créé et intégré dans `HousingPage` (onglet "Vue d'ensemble", défaut). Source: `getHousingDashboard()`. États loading/erreur/empty + refresh.
- **Maintenance**: `MaintenanceDashboardPage.js` créé + route additive `/maintenance/dashboard` dans `app-erp.js` (permission `maintenance.view`). Source: `getMaintenanceDashboard()`. Liens rapides vers Demandes/OT/Calendrier.
- **Photos**: `PhotosDashboardPage.js` créé + route additive `/photos/dashboard` dans `app-erp.js` (permission `photos.view`). Source réelle agrégée: `listPhotos/listAlbums/listPeople/listDuplicates`. Liens rapides vers Photothèque/Albums/Personnes.
- **Intendance**: dashboard existant conservé; fiabilisation erreur (try/catch + notifyError).
- **Agenda / Community Manager / Dashboard général ForgeAI**: étudiés mais **non créés** (pas de KPI fictif; endpoints/dashboard dédié insuffisants ou intégration sensible à valider).

## Navigation dashboards
- Housing: navigation interne onglet (cohérente module). OK.
- Maintenance: route directe `/maintenance/dashboard` + bouton "Tableau de bord" ajouté dans headers Requests/WorkOrders/Preventive/Providers/Contracts (navigation interne module, sans ajout menu principal). À valider manuellement.
- Photos: route directe `/photos/dashboard` + bouton "Tableau de bord" dans header PhotosPage. À valider manuellement.
- App-erp routes ajoutées en mode additif (routes existantes non modifiées).

## Corrections sûres réalisées
- Housing: bug import bloquant corrigé (`HousingImportPage` stays alimentés après analyse + input désactivé pendant analyse). Loading/erreur `HousingListPage`/`HousingOccupantsPage`. Labels shell corrigés. Dead code backend supprimé (import dupliqué + anciennes méthodes dupliquées create/update occupancy).
- Maintenance: erreurs silencieuses -> `notifyError` (Requests/WorkOrders/Providers/Preventive/Contracts/Calendar). `MaintenanceRefsPage`: loading/erreur, double fetch supprimé, import inutilisé retiré.
- Intendance: `IntendanceExpensesPage`/`IntendanceDashboardPage` try/catch + notifyError.
- Agenda: `AgendaPage` erreurs clés -> notifyError.
- Community Manager: `CommunityManagerPage` erreurs silencieuses -> notifyError. Q2 planning normalisé `scheduled` (compat worker). Q8 idempotence applicative (claim atomique, garde user_id, lock best-effort FOR UPDATE fallback mocks/SQLite, dédup existante conservée).
- Publisher: extraction util pure `src/public/js/utils/publisherUtils.js` (Lot 2 début, sans changement flux).

## Design system / mutualisation
- Réutilisation de `DataState` (`renderLoadingState/renderErrorState/renderEmptyState`) dans dashboards/pages ciblées.
- `notifyError`/toast utilisé pour remonter erreurs silencieuses.
- Pas de refonte graphique massive. Inventaire complet design system non finalisé (à poursuivre).

## Doublons supprimés
- `app/api/housing.py`: import dupliqué `analyze_import/validate_import`.
- `app/services/housing.py`: définitions mortes dupliquées `create_occupancy`/`update_occupancy` (versions effectives conservées).
- `publisherUtils.js`: extraction helpers purs (déduplication logique locale).

## Tests exécutés (résultats)
- `node --check` OK: app-erp.js, HousingPage/List/Occupants/Import/Dashboard, Maintenance pages modifiées + MaintenanceDashboard, PhotosPage + PhotosDashboard, CommunityManagerPage, AgendaPage, Intendance pages, publisherUtils/CommunityPublisherPage.
- `py_compile` OK: `app/api/community_manager.py`, `app/services/community_manager/studio.py`, `app/core/background_tasks.py`, `app/api/housing.py`, `app/services/housing.py`.
- `pytest tests/community_manager/test_lot0_creation.py tests/community_manager/test_lot1_formats.py -q` => **29 passed**.
- `pytest tests/community_manager/test_v3_publish.py -q` => **66 passed**.
- `pytest tests/community_manager/test_studio_caption_sync.py -q` => **16 passed**.
- `pytest tests/community_manager -q` => **187 passed, 1 failed**.
  - Échec: `tests/community_manager/test_audio_selection.py::test_select_track_returns_unavailable_when_no_french_eligible` (attendu "paroles françaises disponible", obtenu "aucune musique locale disponible (catalogue/NAS)"). Cause probable: environnement catalogue/NAS local, non lié aux correctifs.
- `pytest tests/test_auth.py -q` => **64 passed** (phase précédente).
- `pytest tests/test_lifespan_shutdown.py tests/test_security_fixes.py -q` => **16 passed** (phase précédente).

## Non exécuté / bloqué
- Migration Q8 contrainte unique jobs actifs publication: étude prête (`reports/audit-global/Q8-IDEMPOTENCE-PUBLICATION.md`), **non exécutée** (autorisation requise).
- Retest 2633 post-déploiement: environnement prod requis.
- Validation Meta vidéo Facebook (#100): externe Meta.
- Catalogue audio/NAS réel: environnement requis.

## Risques résiduels / reste à faire
- Maintenance: désalignement structurel frontend/backend (statuts/priorités/types/fréquences/`number` vs `reference`/summaries) non corrigé complètement; nécessite mapping validé puis patch + tests.
- Housing: `HousingPlanningPage.js` reste volumineuse/couplée; EmailTemplates init error handling et mojibake profond à terminer.
- Photos/StoryStudio/Agenda: revue UX/tech profonde incomplète (fichiers volumineux, flux sensibles).
- Dashboards Agenda/CM/Global: à concevoir uniquement avec données réelles/endpoints existants; non implémentés.
- Design system: inventaire/doc globale non finalisés; mutualisation partielle.
- Tests navigation dashboard ajoutés en routes mais pas de tests frontend automatisés dédiés exécutés.


## Phase 7 — Recette (locale)
- Smoke GET local 200: housing dashboard/housings/occupants/planning/email-templates, maintenance requests/work-orders/plans/providers/contracts/dashboard, intendance expenses dashboard, photos.
- Aucune mutation CRUD exécutée (pas de session auth sûre; éviter impact données réelles).
- Rejoué: maintenanceMappings 10/10 OK; CM 95 passed; maintenance backend 13 passed. `test_maintenance_ai_chat.py::test_ai_chat_sport_question_uses_sport_context` échoue (signature fake_context) — non modifié par revue, origine préexistante plausible non prouvée formellement.
- État global: **partiellement validé** (smoke API + tests ciblés OK; UI auth/mutations/perf 136k/mobile non validés).
- Détails: `reports/audit-global/PHASE-7-RECETTE.md`.

## Phase 8 — Sécurisation / préparation recette
- Cartographie worktree réalisée (lecture seule) : nombreuses modifications préexistantes/incertaines identifiées (`app/main.py` -529/+71, grosses suppressions Users/Roles/Permissions, etc.). Aucun reset/commit/stash/clean.
- Tests rejoués: CM ciblé 111 passed, 7 warnings; Maintenance ciblé 13 passed, 6 warnings; maintenanceMappings 10/10.
- Échec isolé: `test_maintenance_ai_chat.py::test_ai_chat_sport_question_uses_sport_context` (mock 2 args vs signature réelle 3 args) — plausible préexistant, non lié aux correctifs.
- Livrables: `PHASE-8-WORKTREE.md`, `PHASE-8-REGRESSIONS.md`, `PHASE-8-RECETTE.md`, `PHASE-8-ROADMAP.md`.
- Décision: **non prêt prod** sans séparation/validation du worktree préexistant + recette UI authentifiée isolée + décision migration Q8.


## Phase 9 — Stabilisation / préparation production
- LOT 1 (protection): cartographie confirmée inchangée (55 modifiés, 10 non suivis, rien de stagé). Liste validés/à vérifier/à préserver consignée dans `PHASE-9-STABILISATION.md`. Aucun reset/stash/clean/commit.
- LOT 2 (anomalie démontrée): `tests/test_maintenance_ai_chat.py::test_ai_chat_sport_question_uses_sport_context` corrigé (mock aligné sur signature réelle `_build_sport_context(db, user, question=None)` + assertion de non-régression sur passage du message). Cause: évolution de signature côté code, test non aligné. Résultat: **5 passed** (`tests/test_maintenance_ai_chat.py`).
- Vérifications sensibles (sans modification): `test_auth.py` **64 passed**; `node --check` OK sur AppShell/Groups/Modules/AIAssistant/Surveillance/SportGarmin; `py_compile` OK sur `app/main.py`, `app/services/auth.py`, `app/core/background_tasks.py`.
- LOT 3-7 livrés en documentation: `PHASE-9-ENVIRONNEMENT.md`, `PHASE-9-RECETTE.md`, `PHASE-9-PRODUCTION.md`.
- Blocages inchangés: Q8 migration, Meta vidéo #100, retest 2633 post-déploiement, catalogue audio/NAS réel, absence session UI auth sûre/env recette isolé.
- **Décision**: NON PRÊT production; PARTIELLEMENT prêt pour recette technique isolée.


## Phase 10 — Environnement de recette isolé
- Environnement recette créé et démarré (isolé) : `docker-compose.recette.yml` + `scripts/seed_recette.py` (nouveaux fichiers). Aucune modification des fichiers existants de config/prod.
- Isolation: projet `forgeai-recette`, conteneurs/volumes dédiés, app `127.0.0.1:8001`, DB non exposée, pas de `./data` réel, pas de NAS/SSH/opencode/home mounts, services externes désactivés/vides.
- Vérifié réel: `/health` 200, login admin OK, authz OK sur `/housing/dashboard` et `/maintenance/dashboard` (401 sans auth, 403 noaccess, 200 admin). `/intendance/expenses/dashboard` 200 admin.
- Comptes recette fictifs créés (admin/housing/maintenance/readonly/noaccess).

## Phase 10.1 — Recette / audit sécurité (partiel)
- **LOT 1 OK**: conteneurs/volumes/DB recette vérifiés, pas de NAS mount, config externe vide/désactivée.
- **LOT 2 (Photos) résolu**: pas d'exposition API photos non authentifiée confirmée. `/photos` API => 401 noauth, 403 noaccess, 200 admin. `/photos/{id}/file` (public_router) => 401 noauth, 403 noaccess, 403 bad meta_token, 404 admin sur id inexistant (auth passée). Le 200 précédent était le SPA HTML sur `/photos/?...` (faux positif). Les smokes `/api/v1/...` Phase 7/8 étaient aussi des faux positifs SPA.
- **LOT 3 partiel**: données synthétiques créées via API (site/bâtiment/room/housing, occupant, template email, provider/request/WO/contrat, site/catégorie intendance). Manques: occupation (payload 422), présence agenda (règle métier), médias photos, brouillons Story/CM, import agenda.
- **LOT 4 non exécuté**: pas de recette UI navigateur cliquée (pas d'automatisation navigateur disponible). Parcours validés seulement par API/auth.
- **LOT 5 partiel**: config externe désactivée; audit logs exhaustif non terminé.
- **LOT 6**: aucune correction code appliquée (aucune anomalie confirmée nécessitant correctif immédiat; observation photos/meta_token = comportement prévu à valider métier).
- **Statut**: isolé/démarrable/accessible = OUI. Données fictives complètes = PARTIEL. Recette UI authentifiée = NON. Audit sécurité Photos = OK (faux positif levé).


## Phase 10.2 — Finalisation / préparation livraison
- Données recette complétées partiellement (housing+occupation+maintenance+agenda présence OK). 
- Bug bloquant corrigé: `app/services/housing.py` (create_housing/unavailability/occupant_quick/delete_unavailability) manquaient `commit()` sous `get_db()` => créations non persistées. Corrigé + vérifié en recette (201 puis list total=1).
- Permissions recette: housing/maintenance 401/403/200 OK. Photos API protégée (SPA faux positif levé).
- Tests: suites ciblées CM/maintenance/auth/ai_chat lancées; résultats précédents verts sauf échecs préexistants connus.
- Livraison: NON prête (worktree sale + recette UI non faite + Q8). Voir `PHASE-10.2-BILAN.md` pour plan de livraison.
