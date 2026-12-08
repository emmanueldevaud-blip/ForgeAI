# Phase 10.2 — Bilan exécution / préparation production

## Environnement recette (validé)
- Recette isolée UP: `http://127.0.0.1:8001` (health 200), DB `forgeai_recette`, volumes dédiés, pas NAS/pas prod/pas secrets externes.
- Smoke authz API réel: housing/maintenance 401/403/200 OK. Photos API protégée (faux positif SPA levé).

## Données synthétiques (partielles)
- Créées via API: site/bâtiment/room type/room, housing, occupant, occupation, template email, provider, demande maintenance, OT, contrat, site intendance, catégorie intendance, présence agenda.
- Manquants: médias photos/HEIC/MOV, album photo, import agenda CSV complet, brouillon Story/CM avec média, données intendance dépenses détaillées.

## Anomalies bloquantes corrigées
1. **Housing create/quick/unavailability non persistés** (bug confirmé)
   - Cause: `create_housing`, `create_unavailability`, `create_occupant_quick` faisaient `flush()` sans `commit()`; `delete_unavailability` supprimait sans `commit()`. Avec `get_db()` sans commit auto, la transaction était rollback à la fermeture de session.
   - Preuve: POST housing retournait 201 mais GET liste/GET id vide; après correction + restart app recette, POST 201 puis GET liste total=1 OK.
   - Fichier: `app/services/housing.py` (correction minimale: ajout `commit()` sur ces 4 méthodes).
   - Risque: régression faible (aligne sur le pattern déjà utilisé par les autres méthodes du service).

## Tests (à compléter avec résultat du run en cours)
- Run ciblé lancé: CM lot0/lot1/v3_publish/caption_sync + maintenance ciblés + maintenance_ai_chat + auth.
- Résultat connu avant run: `test_maintenance_ai_chat` fixé (5 passed), CM ciblé 111 passed, maintenance ciblé 13 passed, auth 64 passed, maintenanceMappings 10/10.
- Tests navigateur UI: non exécutés (pas d'automatisation navigateur disponible).

## Permissions / sécurité
- Housing/maintenance: 401 sans auth, 403 sans permission, 200 admin (vérifié).
- Photos: 401/403 sur API réelle; endpoint public `/photos/{id}/file` protégé par meta_token lié à la photo OU auth+photos.view (comportement prévu, à valider métier).
- Services externes recette: Meta/AI/AD/WebSearch désactivés/vides. Logs: "Configuration Meta indisponible" seulement.

## Modifications prêtes à livrer (candidates)
### Liées revue (ciblées, testées en partie)
- `app/api/community_manager.py`, `app/services/community_manager/studio.py`, `app/core/background_tasks.py` (CM planification/idempotence/locks).
- `app/api/housing.py`, `app/services/housing.py` (dead code + **fix commit create_housing/unavailability/occupant_quick/delete_unavailability**).
- `src/public/js/app-erp.js` + pages dashboards Housing/Maintenance/Photos.
- Pages Housing/Maintenance/Intendance/Photos/Agenda/Story/CM corrigées (erreurs silencieuses, mappings, loading/erreur).
- `src/public/js/utils/maintenanceMappings.js`, `housingPlanningUtils.js`, `publisherUtils.js`.
- `tests/frontend/maintenanceMappings.test.mjs`, `tests/test_maintenance_ai_chat.py` (mock signature alignée).
- Docs rapports `reports/audit-global/*`.

### Préexistantes / incertaines (NE PAS livrer sans revue)
- `app/main.py` (-529/+71), `app/services/auth.py`, `tests/test_auth.py` (modifié), `tests/community_manager/test_v3_publish.py` (diff volumineux).
- `src/public/js/components/AppShell.js`, `AIAssistantPage.js`, `SurveillancePage.js`, `SportGarminPage.js`.
- Grosses suppressions: `UsersPage.js`, `RolesPage.js`, `PermissionsPage.js`; mixtes: `GroupsPage.js`, `ModulesPage.js`.
- `app/core/http_setup.py`, `components/DataState.js/Modal.js/Toast.js` (non suivis, origine incertaine).

## Risques restants
- Worktree sale (55 modifiés + non suivis) : risque d’embarquer des changements non validés.
- Authz/permissions UI complètes non validées navigateur.
- Photos: accès 200 sans auth sur endpoint liste (à confirmer politique produit) ; perf 136k non mesurée.
- Pas de migration Q8 exécutée (idempotence DB).
- Pas de recette UI bout-en-bout, pas de tests E2E.
- Services externes: audit logs exhaustif non terminé.

## Plan de livraison (sans exécution)
1. **Vérification Git**: `git status --short`, `git diff --stat`, confirmer liste exacte des fichiers à inclure/exclure (ne pas inclure préexistants incertains).
2. **Sauvegarde préalable**: snapshot copie worktree + export DB recette/prod selon périmètre autorisé (hors prod ici) ; backup avant tout déploiement.
3. **Commit** (autorisation requise): commits atomiques par lot (CM, Housing, Maintenance, UI dashboards/utils, tests/rapports) en excluant fichiers incertains.
4. **Push GitHub** (autorisation requise): push branche après validation locale.
5. **Déploiement VPS forgeai-vps** (autorisation requise): pull/build/migrate contrôlé, fenêtre de maintenance, pas de secrets modifiés.
6. **Vérifications après déploiement**: health, login, permissions housing/maintenance, dashboard endpoints, création housing (non-régression bug commit), CM publication dry-run/idempotence, smoke UI.

## Décision
- **NON prêt prod** sans séparation du worktree et recette UI authentifiée.
- **Prêt pour lot de livraison technique ciblé** après revue des fichiers préexistants/incertains.
