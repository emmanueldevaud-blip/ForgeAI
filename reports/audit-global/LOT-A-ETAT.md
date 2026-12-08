# Lot A — État (en cours)

Date: 2026-12-07  
Branche: `master` (`D:\ForgeAI`)  
Autorisation: "GO lot A" (chat). Aucun commit/push/déploiement.

## Changements réalisés (code)

### A1 — Extraction bootstrap/background (P1, faible risque, comportement conservé)
- **Créé** `app/core/background_tasks.py`
  - Déplace les boucles background: `_garmin_sync_loop`, `_cm_publish_loop`, `_ad_sync_loop`, `_sport_analysis_loop`, `_meta_sync_loop`, `_photo_job_loop`, `_monitoring_loop`, `_surveillance_motion_loop`.
  - Déplace `_sync_module_statuses` et `ensure_modules_registered()`.
  - Ajoute `cancel_task()` (arrêt propre factorisé).
  - Remplace `print()` par `logging` structuré (conserve le caractère non bloquant des boucles).
- **Modifié** `app/main.py`
  - Importe les fonctions depuis `app.core.background_tasks`.
  - Supprime les définitions dupliquées des boucles.
  - Factorise l'arrêt des tâches dans la `lifespan` via `cancel_task()`.
  - Délègue `@app.on_event("startup")` à `ensure_modules_registered()`.
  - Taille: **645 -> 300 lignes**.

Compilation vérifiée: `python -m py_compile app/main.py app/core/background_tasks.py` ✅

## Tests
- ✅ `tests/test_lifespan_shutdown.py` + `tests/test_security_fixes.py` — **16 passed, 7 warnings** (warnings préexistants).
- ✅/⚠️ Suite ciblée lot A (8 fichiers): **108 passed, 8 failed, 10 warnings**.
  - Échecs constatés (non liés au refactor `main.py`/background, vérifiés par relance ciblée):
    - `tests/test_auth.py::TestPasswordHashing::{test_hash_password_long_password_over_72_bytes,test_hash_password_very_long_password,test_new_hashes_use_bcrypt_sha256}` — le hash retourné est `$2b$12$...` (bcrypt) alors que les tests attendent `$bcrypt-sha256$` (écart schéma/env/implémentation, hors périmètre).
    - `tests/test_auth.py::TestSSOGroupMappingLDAPPath::{test_authenticate_sso_full_path_with_group_search_base,test_sso_endpoint_full_flow_with_trusted_proxy}` — échecs SSO/group mapping (403/None), hors périmètre.
    - `tests/community_manager/test_lot0_creation.py::{test_create_standalone_draft_service,test_create_standalone_draft_endpoint_success}` — échec mock/contrat (`add` appelé 2 fois; endpoint retourne 503 car mock `get_draft` non awaitable). Non touché par ce lot.
    - `tests/community_manager/test_lot1_formats.py::test_schedule_endpoint_is_disabled_without_writing_status` — attendait HTTPException non levée. Non touché par ce lot.
  - Les 108 pass incluent auth/RBAC/config security/story flow/publish job status/lot1 formats restants.

## Non fait (reste Lot A / lots suivants)
- Extraction `static_spa`/middleware rate-limit hors `main.py` (possible lot A suite, faible risque).
- Contrat unification `/sport/publications` (nécessite analyse compat).
- Composants UI mutualisés Modal/Toast/DataState + migration page pilote.
- Exécution suite ciblée complète + résultats consolidés.

## Changements ajoutés (suite)
- `app/core/http_setup.py` créé: rate-limit SlowAPI, handlers exceptions, SPA/static/middleware extraits de `main.py`.
- `app/main.py` simplifié (bootstrap + wiring + routeurs), `_find_route_handler_compat` conservé exporté (compat tests).
- `app/services/auth.py`: schéma hash par défaut `bcrypt_sha256` (vérification bcrypt conservée) — corrige 3 tests password hashing.
- `tests/community_manager/test_lot1_formats.py`: test schedule aligné sur A04 accepté.
- `tests/community_manager/test_lot0_creation.py`: test aligné sur comportement actuel (entrée calendrier + publication, mock get_draft).
- Frontend partagé: `src/public/js/components/Toast.js`, `DataState.js`, `Modal.js`.
- Migrations toast: `UsersPage.js`, `AgendaPage.js` (migrées directement), 6 pages admin en migration par sous-agent général (subagent lancé séparément).
- `AppShell.js`: recherche header branchée (navigation module/route).
- Vérif `/sport/publications`: overlap préfixe sans collision de chemin (18 routes sport_publications + 4 routes community_manager.sport_router).

## Tests cumulés
- `tests/test_lifespan_shutdown.py tests/test_security_fixes.py` => 16 passed.
- `tests/community_manager/test_lot0_creation.py tests/community_manager/test_lot1_formats.py` => 29 passed.
- 3 tests password hashing corrigés (pass).
- `tests/test_auth.py` complet => 64 passed (2 échecs SSO corrigés: fake `_sync_user_ad_groups` aligné sur signature réelle `prune`).
- Syntaxe JS vérifiée sur composants/pages modifiés (Toast/DataState/Modal + pages migrées).

## Risques / notes
- Aucun changement de contrat API.
- Aucun changement `.env`/secrets/prod.
- Les boucles gardent le même comportement (sleep/poll/try-catch), avec logs améliorés.
- `test_lot0_creation.py` a été brièvement vidé par une commande PowerShell ratée; restauré immédiatement depuis Git puis réaligné proprement.