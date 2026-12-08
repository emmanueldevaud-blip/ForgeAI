# Phase 7 — Recette fonctionnelle / fiabilisation (locale)

## Préparation
- Diff Git examiné (`git status --short`, `git diff --stat`) : worktree très sale, nombreuses modifications préexistantes/non liées (dont `app/main.py`, `app/services/auth.py`, nombreuses pages/modules). Aucune remise à zéro, aucun écrasement volontaire.
- Serveur local détecté sur `http://127.0.0.1:8000` (`/health` 200).

## Limite globale de recette
- **Aucune session authentifiée sûre utilisable** (pas de credentials/session test autorisés exposés). 
- Les mutations (création/modification/suppression/import) n'ont **pas** été exécutées contre la base locale pour éviter impact sur données réelles.
- Aucun secret/cookie/token affiché ou transmis.

## Parcours

| Parcours | Statut | Preuve / raison | Correction / tests |
|---|---|---|---|
| Housing - Tableau de bord | Partiellement testé | GET `/api/v1/housing/dashboard` = 200 (smoke local). UI non validée (auth/session). | Dashboard créé/intégré (`HousingDashboardPage.js`). |
| Housing - Liste et occupants | Partiellement testé | GET `/api/v1/housing/housings`=200, `/api/v1/housing/occupants`=200. CRUD UI non testé. | Loading/erreur/retry ajoutés. |
| Housing - Import | Partiellement testé | Code corrigé (stays/input disabled). Flux fichier réel non testé. | `HousingImportPage.js` fix. node --check OK. |
| Housing - Planning (création/modif/suppression/filtres/navigation) | Non testé bout-en-bout | Mutations/filtres/navigation UI nécessitent session auth + données test; non exécuté. | Erreurs chargement surfacées, helpers extraits, encodage. node --check OK. |
| Housing - Modèles d'emails (création/modif/aperçu/PJ) | Non testé bout-en-bout | GET `/api/v1/housing/email-templates`=200. CRUD/preview/PJ UI non testés. | Init try/catch+loading/retry+messages. node --check OK. |
| Maintenance - Demandes | Partiellement testé | GET `/api/v1/maintenance/requests`=200. CRUD UI non testé. | Mapping statuts/priorités/number/summaries. |
| Maintenance - OT + transitions statut | Partiellement testé | GET `/api/v1/maintenance/work-orders`=200. Transitions UI non testées. | Mapping statuts/types/priorités/summaries. |
| Maintenance - Préventif | Partiellement testé | GET `/api/v1/maintenance/plans`=200. CRUD UI non testé. | Mapping `title/frequency/frequency_value`. |
| Maintenance - Prestataires | Partiellement testé | GET `/api/v1/maintenance/providers`=200. CRUD UI non testé. | Alignement schéma backend réel. |
| Maintenance - Contrats + pièces jointes | Partiellement testé | GET `/api/v1/maintenance/contracts`=200. PJ upload/preview/suppression non testés. | Modal refactor, champs backend réels. |
| Maintenance - Filtres et permissions | Non testé | Nécessite session auth/rôles. | Permissions UI conservées; non prouvé. |
| Photos - Albums/personnes/doublons | Non testé bout-en-bout | Endpoint `/api/v1/photos` GET 200 smoke. Albums/personnes/doublons non validés UI. | Dashboard + erreurs/decoding async. |
| Photos - HEIC/MOV | Non testé | Aucun fichier test HEIC/MOV validé en UI. | Aucun changement spécifique. |
| Photos - Pagination/scroll prolongé | Partiellement testé (code) | Code utilise `PAGE_SIZE=60`, lazy+decoding async, observer; pas de test 136k réel. | `decoding="async"` ajouté. |
| Photos - Chargements réseau/mémoire | Non testé (mesure réelle) | Pas de profilage navigateur/mémoire sur volume réel. | Pas de virtualisation DOM introduite (risque/perf non mesuré). |
| Agenda - Import/Paramètres/Synthèse | Non testé bout-en-bout | Pas de session auth sûre; mutations/import non exécutés. | console.error -> notifyError sur import/settings. |
| Story Studio - Création/modif/apercu/erreurs | Partiellement testé (code) | notifyError aperçu ajouté; parcours complet non exécuté. | Correction erreur silencieuse aperçu. |
| Dashboards - Housing/Maintenance/Photos/Intendance | Partiellement testé | GET 200 sur dashboards housing/maintenance/intendance + photos endpoint. UI mobile/navigation/permissions non testées. | Routes/boutons/états erreur. |

## Tests rejoués
- `node --check` OK sur fichiers modifiés ciblés.
- `node tests/frontend/maintenanceMappings.test.mjs` : 10/10 OK.
- `pytest tests/community_manager/test_lot0_creation.py tests/community_manager/test_lot1_formats.py tests/community_manager/test_v3_publish.py -q` : 95 passed, 7 warnings.
- `pytest tests/test_maintenance_page_size.py tests/test_maintenance_providers.py tests/test_maintenance_contract_attachments.py tests/test_maintenance_writes.py -q` : 13 passed, 6 warnings.
- `pytest tests/test_maintenance_ai_chat.py::test_ai_chat_sport_question_uses_sport_context -vv` : **1 failed** (TypeError `fake_context() takes 2 positional arguments but 3 were given` dans le test). Non modifié par cette revue; diff ne touche ni `app/api/ai.py` ni ce test. Origine préexistante **plausible** (désalignement signature), **non prouvée par historique Git complet**.

## Défauts résiduels / sûrs non corrigés
- Planning Housing volumineux (refactor profond non terminé).
- Mojibake résiduel possible hors zones touchées.
- Console.error restants dans pages complexes (remplacement risqué sans feedback UI adapté).
- Pas de virtualisation Photos (mesure requise avant).
- Validation permissions/rôles réelle non effectuée.

## Blocages externes (inchangés)
- Migration Q8 idempotence publication.
- Meta publication vidéo Facebook #100.
- Retest 2633 après déploiement.
- Catalogue audio/NAS réel.

## État global
**Partiellement validé.** 
- Validé: smoke API GET local des endpoints clés + tests automatisés ciblés/non-régression sélectionnés.
- Non validé: parcours UI authentifiés bout-en-bout, mutations réelles, permissions réelles, performance/mémoire volume 136k, mobile réel.
