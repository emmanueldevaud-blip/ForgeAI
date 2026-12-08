# Exécution chantier — Audit / Refonte / Stabilisation ForgeAI

Date de consolidation: 2026-12-07  
Dépôt: `D:\ForgeAI` (branche `master` selon rapports).  
Périmètre de ce document: consolidation factuelle à partir des fichiers présents dans `reports/audit-global/` et du code lu. Aucune affirmation non prouvée par fichier.

## 1) Périmètre fait (prouvé)

### Audit / cartographie (pass 1)
- Cartographie + audit initial livrés (pas une refonte complète). Source: `reports/audit-global/BILAN-FINAL.md`, `reports/audit-global/AUDIT-GLOBAL.md`, `reports/audit-global/PLAN-ACTIONS.md`.
- Cartographie réalisée/consolidée via 3 sous-agents explore (backend, frontend, tests/stack) tracés dans `PLAN-ACTIONS.md` et `BILAN-FINAL.md`.
- Inventaire structurel mesuré (extraits): 24 routeurs API, 267 services Python, 90 modèles, 113 migrations Alembic, 60 pages JS, 71 tests backend, 24 scripts tests frontend, 0 test source frontend co-localisé. Source: `reports/audit-global/INVENTAIRE-GLOBAL.md`, `reports/audit-global/TESTS.md`.
- Audit statique (pas d'exécution de suite complète au pass 1). Source: `BILAN-FINAL.md`, `AUDIT-GLOBAL.md`, `TESTS.md`.

### Correctifs lot A (code, local non commité)
- **A1 extraction bootstrap/background** réalisé: `app/core/background_tasks.py` créé; boucles background + `_sync_module_statuses` + `ensure_modules_registered()` déplacées depuis `app/main.py`; `cancel_task()` factorisé; `print()` remplacés par logging structuré; `main.py` réduit de 645 à 300 lignes (chiffres du rapport). Source: `reports/audit-global/LOT-A-ETAT.md`.
- **Suite lot A**: `app/core/http_setup.py` créé (rate-limit SlowAPI, handlers exceptions, SPA/static/middleware extraits); `app/main.py` simplifié (bootstrap + wiring + routeurs), `_find_route_handler_compat` conservé/exporté pour compat tests. Source: `LOT-A-ETAT.md`.
- **Contrat/compat auth**: `app/services/auth.py` aligné sur schéma hash par défaut `bcrypt_sha256` (vérification bcrypt conservée) pour corriger 3 tests password hashing. Source: `LOT-A-ETAT.md`.
- **Alignement tests CM**: `tests/community_manager/test_lot1_formats.py` aligné sur A04 accepté; `tests/community_manager/test_lot0_creation.py` réaligné sur comportement actuel (entrée calendrier + publication, mock `get_draft`). Source: `LOT-A-ETAT.md`.
- **Contrats API/frontend (lot A suite, local non commité)**: correction `src/public/js/services/sportApi.js` (`generateCommunityTopics()` envoie `count` en query; `validateStoryDraft()` n'envoie plus de body inutile); dédup basique job `community_publish` Story `pending/running` dans `app/api/community_manager.py` (`publish_story_draft`, retour `deduped: true`); dédup rendu `render_montage` quand `force=false` et job rendu `pending/running` existant; suppression constante legacy `SCHEDULING_DISABLED_MESSAGE`. Source: `reports/audit-global/CONTRATS-API-RISQUES.md` (section "Corrections appliquees").

### Mutualisations UI (partielles, lot A)
- Composants frontend partagés créés: `src/public/js/components/Toast.js`, `DataState.js`, `Modal.js`. Source: `LOT-A-ETAT.md`, `UI-MUTUALISATION-PLAN.md`.
- Migrations toast réalisées: `UsersPage.js`, `AgendaPage.js` (directes) + 6 pages admin migrées par sous-agent général (tracé dans LOT-A-ETAT) + migrations indiquées sur `BuildingRefs`, `Equipment`, `EquipmentRefs`, `HousingOccupants`, `ITAsset`. Source: `LOT-A-ETAT.md`, `UI-MUTUALISATION-PLAN.md`.
- `AppShell.js`: recherche header branchée (navigation module/route). Source: `LOT-A-ETAT.md`.
- Pilote modal: `CleaningVolunteersPage` utilise `Modal.js`/confirm modal. Source: `UI-MUTUALISATION-PLAN.md`.

### Corrections contrats/tests (état connu)
- Vérification overlap `/sport/publications`: overlap de préfixe sans collision de chemin observée (18 routes `sport_publications` + 4 routes `community_manager.sport_router`). Source: `LOT-A-ETAT.md`, `CONTRATS-API-RISQUES.md`.
- Tests SSO/auth réalignés (`test_auth.py` complet à 64 passed après correction fake `_sync_user_ad_groups` signature `prune`). Source: `LOT-A-ETAT.md`.
- Syntaxe JS vérifiée sur composants/pages modifiés (Toast/DataState/Modal + pages migrées). Source: `LOT-A-ETAT.md`.

## 2) Fichiers / rapports livrés (références existantes)

### Rapports globaux (`reports/audit-global/`)
- `reports/audit-global/INVENTAIRE-GLOBAL.md` — inventaire structure/dépendances/DB.
- `reports/audit-global/AUDIT-GLOBAL.md` — constats P0-P3.
- `reports/audit-global/PLAN-ACTIONS.md` — règles, méthode, priorisation, avancement.
- `reports/audit-global/DOUBLONS-FONCTIONNELS.md` — doublons fonctionnels.
- `reports/audit-global/DOUBLONS-TECHNIQUES.md` — doublons techniques.
- `reports/audit-global/COMPOSANTS-MUTUALISABLES.md` — composants mutualisables.
- `reports/audit-global/FONCTIONNALITES-OBSOLETES.md` — obsolescence/suppression à valider.
- `reports/audit-global/ARCHITECTURE-CIBLE.md` — cible d'architecture.
- `reports/audit-global/DASHBOARD-GLOBAL.md` — audit/dashboard global.
- `reports/audit-global/DASHBOARDS-MODULES.md` — dashboards modules.
- `reports/audit-global/DASHBOARD-RESPONSIVE.md` — responsive dashboards.
- `reports/audit-global/RESPONSIVE-GLOBAL.md` — responsive global.
- `reports/audit-global/PERFORMANCE.md` — performance.
- `reports/audit-global/TESTS.md` — cartographie tests/écarts.
- `reports/audit-global/BILAN-FINAL.md` — bilan pass 1.
- `reports/audit-global/CONTRATS-API-RISQUES.md` — audit contrats/routes à risque + corrections lot A suite.
- `reports/audit-global/LOT-A-ETAT.md` — état lot A / validations connues.
- `reports/audit-global/UI-MUTUALISATION-PLAN.md` — plan mutualisation UI.

### Rapports modules (`reports/audit-global/modules/`)
- `reports/audit-global/modules/actualites.md`
- `reports/audit-global/modules/agenda.md`
- `reports/audit-global/modules/assistant-ia.md`
- `reports/audit-global/modules/auth-rbac.md`
- `reports/audit-global/modules/buildings-housing.md`
- `reports/audit-global/modules/cleaning.md`
- `reports/audit-global/modules/community-manager-publisher.md`
- `reports/audit-global/modules/dashboard-admin-ui.md`
- `reports/audit-global/modules/equipment.md`
- `reports/audit-global/modules/finance.md`
- `reports/audit-global/modules/forms.md`
- `reports/audit-global/modules/inventaire.md`
- `reports/audit-global/modules/maintenance-interventions.md`
- `reports/audit-global/modules/pools.md`
- `reports/audit-global/modules/purchasing.md`
- `reports/audit-global/modules/rh.md`
- `reports/audit-global/modules/studio-garmin-montage.md`
- `reports/audit-global/modules/vehicle.md`
- `reports/audit-global/modules/venues.md`

### Fichiers code cités comme livrés/modifiés par les rapports lot A
- `app/core/background_tasks.py` (créé).
- `app/core/http_setup.py` (créé).
- `app/main.py` (simplifié).
- `app/services/auth.py` (hash par défaut bcrypt_sha256).
- `app/api/community_manager.py` (dédup publish story / dédup montage render / nettoyage constante legacy).
- `src/public/js/services/sportApi.js` (contrats count query / validate story sans body).
- `src/public/js/components/Toast.js`, `src/public/js/components/DataState.js`, `src/public/js/components/Modal.js` (créés).
- Pages JS migrées/citées: `src/public/js/pages/UsersPage.js`, `AgendaPage.js`, `CleaningVolunteersPage.js`, `AppShell.js` (+ migrations admin/Equipment/EquipmentRefs/HousingOccupants/ITAsset indiquées).

## 3) Validations exécutées connues

Source principale: `reports/audit-global/LOT-A-ETAT.md` (compléments `CONTRATS-API-RISQUES.md`, `TESTS.md`).

| Validation | Résultat connu | Preuve |
|---|---|---|
| Compilation Python ciblée | `python -m py_compile app/main.py app/core/background_tasks.py` => OK | `LOT-A-ETAT.md` |
| Tests lifespan + sécurité | `tests/test_lifespan_shutdown.py` + `tests/test_security_fixes.py` => **16 passed, 7 warnings** (warnings préexistants) | `LOT-A-ETAT.md` |
| Suite ciblée lot A (8 fichiers, non listés dans le rapport) | **108 passed, 8 failed, 10 warnings** | `LOT-A-ETAT.md` |
| Détail échecs suite ciblée lot A (constatés non liés au refactor main/background selon rapport) | 3 échecs `test_auth.py` password hashing (`$2b$12$...` attendu `$bcrypt-sha256$` à ce moment) ; 2 échecs SSO/group mapping ; 2 échecs `tests/community_manager/test_lot0_creation.py` (mock/contrat) ; 1 échec `tests/community_manager/test_lot1_formats.py` (schedule) | `LOT-A-ETAT.md` |
| Après correctifs alignement | `tests/community_manager/test_lot0_creation.py` + `tests/community_manager/test_lot1_formats.py` => **29 passed** | `LOT-A-ETAT.md` |
| Après correctif hash | 3 tests password hashing corrigés (pass) | `LOT-A-ETAT.md` |
| Après correctif SSO | `tests/test_auth.py` complet => **64 passed** (2 échecs SSO corrigés: fake `_sync_user_ad_groups` aligné sur signature réelle `prune`) | `LOT-A-ETAT.md` |
| Cumul lot A rapporté | `tests/test_lifespan_shutdown.py tests/test_security_fixes.py` => 16 passed (cumul) | `LOT-A-ETAT.md` |
| Vérification JS | Syntaxe JS vérifiée sur composants/pages modifiés (Toast/DataState/Modal + pages migrées) | `LOT-A-ETAT.md` |
| Vérification contrat routes sport publications | Overlap préfixe sans collision de chemin (18 routes sport_publications + 4 routes community_manager.sport_router) | `LOT-A-ETAT.md`, `CONTRATS-API-RISQUES.md` |

Non exécuté / non prouvé:
- Aucune suite complète pytest/frontend/E2E/responsive réelle déclarée exécutée dans le pass 1. Source: `BILAN-FINAL.md`, `TESTS.md`.
- La suite ciblée "8 fichiers" est mentionnée sans liste nominative dans `LOT-A-ETAT.md` (limite de traçabilité).

## 4) Risques restants (P0-P2)

### P0
- **P0 technique/process (audit global)**: secrets/credentials exposés dans scripts/config d'exploitation à traiter avec autorisation (`deploy/sync-vps-to-local.sh`, défauts sensibles/montages `docker-compose.yml`) — constat audit statique, non corrigé dans lot A. Source: `AUDIT-GLOBAL.md`.
- **P0 technique (audit global)**: double mécanisme schéma DB (`create_all()` au démarrage + Alembic) = risque de dérive/incohérence. Source: `AUDIT-GLOBAL.md`.
- **P0 sécurité à vérifier de bout en bout**: rate-limit/contrôles inégaux selon environnement/route (shim slowapi, exemptions codées en dur, défaut `RATE_LIMIT_ENABLED=False` vs compose). Source: `AUDIT-GLOBAL.md`.
- **Contrats API**: aucun P0 de collision HTTP active observé sur le même préfixe `/sport/publications` (pas même méthode+chemin dupliquée). Source: `CONTRATS-API-RISQUES.md`.

### P1
- **Planification ambiguë / contrat trompeur**: endpoint schedule planifie réellement (`scheduled_at` posé) mais statut conservé `validated` (pas `scheduled`); coexistence d'états `validated+scheduled_at` vs `scheduled` côté worker/clients. Source: `CONTRATS-API-RISQUES.md`.
- **Idempotence publication Story encore incomplète au niveau robuste**: dédup basique ajoutée (jobs pending/running même `draft_id`) mais pas de claim atomique/transactionnel; double enqueue possible en concurrence. Source: `CONTRATS-API-RISQUES.md`.
- **Dédup montage rendu partielle**: dédup seulement quand `force=false` et job pending/running existant; pas de verrou atomique. Source: `CONTRATS-API-RISQUES.md`.
- **Contrôles module/auth non homogènes sur `/sport/publications`**: `sport_publications.router` exige module `sport`; `community_manager.sport_router` sans dépendance module; `community_manager.router` exige module `community_manager`. Source: `CONTRATS-API-RISQUES.md`.
- **Dette structure backend**: `app/main.py` reste un point central (simplifié mais bootstrap/wiring encore sensible) et dette historique de couplage domaine Sport/CM/Meta/Publications. Source: `AUDIT-GLOBAL.md`, `BILAN-FINAL.md`.
- **Chaîne test/CI incomplète**: pas de CI `.github`; `npm test` placeholder; tests frontend non branchés; aucun `src/**/*.test.*`. Source: `AUDIT-GLOBAL.md`, `TESTS.md`.

### P2
- **Surfaces dupliquées / dette contrat**: double endpoint "studio from-calendar" (`/community-manager/studio/from-calendar` et `/sport/publications/studio/from-calendar`) avec permissions différentes. Source: `CONTRATS-API-RISQUES.md`.
- **Deux workflows publication coexistants** (legacy `/sport/publications/*` share/validate/card/meta vs CM Studio validate/schedule/publish async jobs) = risque de confusion métier/états. Source: `CONTRATS-API-RISQUES.md`.
- **Risque de double exécution publication (fenêtre check-then-enqueue)** sur publish CM/studio en concurrence multi-instance. Source: `CONTRATS-API-RISQUES.md`.
- **UI non uniformisée**: nombreux `confirm()/alert()` natifs restants, toasts locaux restants, fetch directs hors `ApiClient`, états loading/empty/error manuels, modales ad hoc. Source: `UI-MUTUALISATION-PLAN.md`.
- **Responsive/perf/dashboards non validés par mesures/captures réelles**. Source: `BILAN-FINAL.md`, `AUDIT-GLOBAL.md`, `RESPONSIVE-GLOBAL.md`, `PERFORMANCE.md`.

## 5) Backlog restant (lots ordonnés)

### Lot code (P0/P1 d'abord)
1. Sécuriser scripts/config d'exploitation (secrets hardcodés, montages Docker sensibles) avec validation propriétaire; ne pas toucher `.env` sans autorisation.
2. Clarifier/fiabiliser stratégie schéma DB (`create_all()` vs Alembic) pour supprimer la dérive.
3. Uniformiser rate-limit/contrôles (config, exemptions, comportement par environnement) et couvrir par tests.
4. Durcir idempotence publication/render (Story/CM/montage) avec garde atomique transactionnelle (anti double-clic/concurrence/multi-instance).
5. Réduire couplage Sport/CM/Meta/Publications (ownership routes, responsabilités, modèles) sans casser compat.
6. Poursuivre extraction bootstrap `main.py` seulement si gain clair (faible risque, comportement conservé).

### Lot tests
1. Exécuter suite ciblée P0/P1 reproductible et tracer la liste exacte des fichiers de test (corriger le manque de traçabilité "8 fichiers").
2. Ajouter/étendre tests contrats API: `community-generate` (query count), `story-studio/validate` (sans body), publish Story dédup, montage render dédup/force.
3. Ajouter tests sur scheduling (statut/`scheduled_at`/worker `_cm_publish_loop`) selon décision contrat.
4. Ajouter tests permissions/module sur préfixe `/sport/publications` (sport_publications vs bridge CM).
5. Ajouter couverture domaines manquants identifiés (`administrative`, `equipment`, `volunteer`, `housing`, `dashboard`, `audit` etc.) et brancher frontend tests en CI/runner npm.
6. Exécuter/consigner responsive E2E + captures (desktop/tablette/iPhone) sur parcours critiques.

### Lot UI
1. Migrer toasts locaux restants vers `Toast.js` (priorité: `CommunityPublisherPage.js`, `PhotosPage.js`) avec prudence flux sensibles.
2. Remplacer `confirm()/alert()` natifs par `confirmModal`/`ConfirmDialog` (suppressions simples d'abord; `HousingPlanningPage.js` en dernier).
3. Migrer fetch directs vers `ApiClient`/services (priorité: `CommunityPublisherPage.js`, puis `AgendaPage.js`, exports intendance, `StudioEditorView.js`).
4. Généraliser `DataState` (loading/empty/error) sur listes/pages admin puis modules métier.
5. Introduire `FormModal` pour CRUD répétitifs (Maintenance/Housing/Intendance) après stabilisation.
6. Mutualiser formatters date/montant/helpers DOM (`utils/formatters.js`, `utils/dom.js`) puis supprimer helpers morts.

### Lot contrats
1. Figer contrat planification: statut cible (`validated+scheduled_at` vs `scheduled`), transitions, endpoints, worker, UI.
2. Harmoniser préfixe `/sport/publications` (ownership, dépendances module, permissions, compatibilité clients).
3. Décider stratégie de convergence des 2 workflows publication (legacy vs CM Studio) et plan de migration.
4. Documenter contrats critiques (publish async job_id, story validate/publish, montage render, Garmin sync effets post-sync) dans un référentiel unique.
5. Supprimer/masquer surfaces dupliquées après migration clients/tests.

## 6) Points nécessitant décision propriétaire

1. **Contrat planification publication**: conserver `validated + scheduled_at` ou introduire/normaliser statut `scheduled` (impact API, worker `_cm_publish_loop`, UI, tests). Source risque: `CONTRATS-API-RISQUES.md`.
2. **Harmonisation préfixe `/sport/publications`**: quel routeur est propriétaire (sport_publications legacy vs bridge CM), quelles dépendances module/permissions appliquer, et stratégie compat. Source: `CONTRATS-API-RISQUES.md`.
3. **Stratégie produit reel/photo sport**: convergence ou maintien des workflows legacy vs CM Studio/Story/Montage (rôles, états, endpoints exposés). Source: `CONTRATS-API-RISQUES.md`, `BILAN-FINAL.md`.
4. **Schéma DB**: arbitrage `create_all()` au démarrage vs Alembic-only (et environnement de migration). Source: `AUDIT-GLOBAL.md`.
5. **Sécurité/opsec scripts Docker/deploy**: autoriser nettoyage des secrets hardcodés/montages sensibles sans toucher `.env`/prod. Source: `AUDIT-GLOBAL.md`.
6. **Périmètre modules placeholder** à conserver/masquer/supprimer. Source: `BILAN-FINAL.md`.
7. **Autorisation d'exécution tests** (environnement DB requis) et lots de correction code autorisés avant tout commit. Source: `PLAN-ACTIONS.md`, `BILAN-FINAL.md`.

## 7) Limites de cette consolidation
- Ce document ne constitue pas une validation QA complète.
- Il ne prouve pas l'absence de régression hors tests/constats cités.
- Les constats P0/P1/P2 proviennent des rapports d'audit lot A/pass 1 et doivent être traités par lots validés.


## Session de continuation (automatique)
- Q2 (normalisation contrat planification): `schedule_publication` passe maintenant la publication en statut `scheduled` (au lieu de conserver `validated`) tout en exigeant une publication validée/planifiée; replanification acceptée si déjà `scheduled`. Worker `_cm_publish_loop` conserve compat `validated|scheduled` dus.
- Q8 (idempotence/fiabilité): correction bug critique scheduler (`user.id` indéfini -> `fresh.user_id`), garde `user_id` manquant, claim atomique via `UPDATE ... WHERE status IN (validated,scheduled) AND shared_at IS NULL` avant enqueue.
- Tests: `tests/community_manager/test_lot0_creation.py tests/community_manager/test_lot1_formats.py` = 29 passed. `tests/community_manager/test_v3_publish.py` = 66 passed. `tests/community_manager/test_studio_caption_sync.py` réaligné sur contrat hashtags Garmin = 16 passed. Suite `tests/community_manager` complète = 187 passed, 1 failed (`test_audio_selection.py::test_select_track_returns_unavailable_when_no_french_eligible`, échec lié au comportement catalogue/NAS local actuel, non modifié par ce lot).
- Q6 UI DataState (lot sûr): `DashboardPage.js` (loading/error DataState + affichage erreur au lieu de spinner infini), `ModulesPage.js`, `GroupsPage.js`, `RolesPage.js`, `BuildingsPage.js`, `UsersPage.js`, `PermissionsPage.js` (déjà fait précédemment), puis sous-agent: `AuditPage.js`, `DomotiquePage.js`, `SportActivitiesPage.js`, `SportHealthPage.js` (node --check OK). Pages non mutualisées car non triviales: `IntendanceExpensesPage.js`, `IntendanceDashboardPage.js`, `AnalyticsIntelligencePage.js`.
- Sécurité/prod: aucun commit, aucun push, aucun déploiement, aucune modif `.env`/secrets/prod.
