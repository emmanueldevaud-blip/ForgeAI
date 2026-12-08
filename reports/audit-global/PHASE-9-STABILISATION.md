# Phase 9 — Stabilisation / préparation production (LOT 1)

Date: 2026-12-07  
Dépôt: `D:\ForgeAI` (master)  
Mode: lecture seule pour LOT 1 (aucune modification applicative, aucun git reset/checkout/stash/clean/commit).

## 1) État réel du worktree (vérifié)

- `git status --short` : **55 fichiers modifiés (`M`) + 10 chemins non suivis (`??`)** (identique au relevé Phase 8).
- `git diff --cached --stat` : **vide** (rien de stagé).
- `git diff --numstat` / `--stat` : **59 fichiers diff, +1383 / -1914**.
- Worktree toujours sale ; aucune modification préexistante écrasée.

## 2) Groupes de modifications

### A. Modifications liées aux phases 1-8 (validées par tests ciblés / smoke)

| Fichier | Preuve | Statut |
|---|---|---|
| `app/api/community_manager.py` | CM ciblé 111 passed; diff cohérent Q2/Q8/locks | **Validé ciblé** |
| `app/services/community_manager/studio.py` | CM ciblé 111 passed; normalisation scheduled | **Validé ciblé** |
| `app/core/background_tasks.py` (??) | scheduler CM; `py_compile` passé en phases précédentes | **À vérifier (non suivi)** |
| `app/api/housing.py` | suppression import dupliqué; smoke housing 200 | **Validé ciblé** |
| `app/services/housing.py` | suppression méthodes mortes; smoke housing 200 | **Validé ciblé** |
| `src/public/js/app-erp.js` | routes dashboards additifs; `node --check` OK | **Validé ciblé** |
| `src/public/js/pages/CommunityManagerPage.js` | notifyError; CM tests OK | **Validé ciblé** |
| `src/public/js/pages/CommunityPublisherPage.js` | extraction utils; `node --check` OK | **Validé ciblé** |
| `src/public/js/pages/Housing*.js` (Cleaning/EmailTemplates/Import/List/Occupants/Page/Planning) | smoke API housing 200; `node --check` OK | **Validé ciblé / recette UI manquante** |
| `src/public/js/pages/Maintenance*.js` (Calendar/Contracts/Preventive/Providers/Refs/Requests/WorkOrders) | maintenance ciblé 13 passed; mappings 10/10; smoke API 200 | **Validé ciblé / recette UI manquante** |
| `src/public/js/pages/IntendanceExpensesPage.js`, `IntendanceDashboardPage.js` | smoke API 200; `node --check` OK | **Validé ciblé** |
| `src/public/js/pages/PhotosPage.js`, `PhotosDashboardPage.js` (??) | smoke photos 200; `node --check` OK | **Validé ciblé** |
| `src/public/js/pages/HousingDashboardPage.js` (??) | route/intégration; smoke 200 | **Validé ciblé** |
| `src/public/js/pages/MaintenanceDashboardPage.js` (??) | route/intégration; smoke 200 | **Validé ciblé** |
| `src/public/js/pages/AgendaImportPage.js`, `AgendaSettingsPage.js`, `AgendaPage.js`, `StoryStudioPage.js` | `node --check` OK; notifyError ciblé | **Validé ciblé** |
| `src/public/js/utils/publisherUtils.js`, `maintenanceMappings.js`, `housingPlanningUtils.js` (??) | tests mappings 10/10; node --check | **Validé ciblé** |
| `tests/frontend/maintenanceMappings.test.mjs` (??) | 10/10 PASS | **Validé** |
| `tests/community_manager/test_studio_caption_sync.py` | inclus dans CM ciblé 111 passed | **Validé ciblé** |
| `src/public/js/services/sportApi.js` | fix ciblé phase précédente; pas de régression CM démontrée | **À vérifier** |

### B. Modifications préexistantes / origine incertaine (À PRÉSERVER, ne pas écraser)

| Fichier | Indice | Risque | Action |
|---|---|---|---|
| `app/main.py` (+71/-529) | grosse suppression, hors périmètre revue | **Élevé** (boot/routes/middleware) | Aucun changement. Audit régression dédié avant toute décision. |
| `app/services/auth.py` (+2/-1) | hors périmètre | Moyen (auth) | Aucun changement. |
| `tests/test_auth.py` (+1/-1) | hors périmètre | Moyen | Aucun changement. |
| `src/public/js/components/AppShell.js` (+33/-1) | non touché par revue | Moyen (navigation globale) | Aucun changement. |
| `src/public/js/pages/AIAssistantPage.js` | hors périmètre | Moyen | Aucun changement. |
| `src/public/js/pages/SurveillancePage.js` | hors périmètre | Moyen | Aucun changement. |
| `src/public/js/pages/SportGarminPage.js` | hors périmètre | Moyen | Aucun changement. |
| `src/public/js/pages/UsersPage.js` (-134) | grosse suppression | **Élevé** (admin) | Aucun changement. |
| `src/public/js/pages/RolesPage.js` (-123) | grosse suppression | **Élevé** (admin) | Aucun changement. |
| `src/public/js/pages/PermissionsPage.js` (-63) | grosse suppression | **Élevé** (admin) | Aucun changement. |
| `src/public/js/pages/GroupsPage.js` (-60/+9) | **Mixte** (suppression préexistante probable + notifyError revue) | Élevé | Ne pas refactorer; traiter seulement défaut démontré isolable. |
| `src/public/js/pages/ModulesPage.js` (-27/+5) | **Mixte** | Moyen | Idem. |
| `tests/community_manager/test_v3_publish.py` (+147/-58) | diff volumineux préexistant | Moyen (baseline) | Ne pas modifier sans preuve. |
| `tests/community_manager/test_lot0_creation.py`, `test_lot1_formats.py` | modifiés avant session | Faible/Moyen | Préserver. |
| `app/core/http_setup.py` (??) | origine incertaine | Moyen | Préserver; ne pas inclure dans commit sans revue. |
| `src/public/js/components/DataState.js`, `Modal.js`, `Toast.js` (??) | utilisés, origine incertaine | Moyen | Préserver; dépendances UI. |
| `reports/orca-story-musique-deploiement-test-reel.md` (??) | préexistant connu | Faible | Préserver. |

### C. Nouveaux fichiers utiles (revue)

- `src/public/js/pages/HousingDashboardPage.js`
- `src/public/js/pages/MaintenanceDashboardPage.js`
- `src/public/js/pages/PhotosDashboardPage.js`
- `src/public/js/utils/maintenanceMappings.js`
- `src/public/js/utils/housingPlanningUtils.js`
- `src/public/js/utils/publisherUtils.js`
- `tests/frontend/maintenanceMappings.test.mjs`
- `reports/audit-global/*` (rapports)
- `app/core/background_tasks.py` (lié revue mais **non suivi**)

### D. Fichiers potentiellement générés / sensibles à ne pas committer

- `reports/orca-story-musique-deploiement-test-reel.md` (préexistant, non suivi) — ne pas supprimer.
- Aucun fichier `.env` modifié constaté par cette phase; ne pas toucher.
- `app/core/http_setup.py` : statut inconnu, ne pas classifier comme généré.

## 3) Liste de contrôle "protéger le travail existant"

- [x] Aucun `git add`, `commit`, `push`, `reset`, `checkout`, `stash`, `clean`.
- [x] Aucune suppression de fichier.
- [x] Aucune modification de `.env`/secrets.
- [x] Aucune modification applicative avant cartographie.
- [ ] Séparation future en lots (à faire hors de cette phase, avec validation humaine).

## 4) Lots Phase 9 — suite recommandée

- LOT 2: corriger uniquement anomalies démontrées (candidat sûr: `test_maintenance_ai_chat.py` alignement mock/signature; vérifier avant).
- LOT 3: documenter environnement recette isolé (sans créer infra réelle).
- LOT 4: transformer PHASE-8-RECETTE en plan exécutable.
- LOT 5: mesures performance (sans scan complet 136k sans autorisation).
- LOT 6: dossiers blocages externes (Q8/Meta 2633/NAS).
- LOT 7: matrice décision prod.
