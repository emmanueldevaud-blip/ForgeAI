# Phase 8 — Régressions / tests (audit)

## Périmètre
Audit lecture seule + exécution tests ciblés. Aucune correction applicative.

## Tests exécutés (preuves)

| Suite | Résultat | Détail |
|---|---|---|
| `tests/frontend/maintenanceMappings.test.mjs` | **PASS (10/10)** | Mapping Maintenance canonical/legacy/null/unknown. |
| `tests/community_manager/test_lot0_creation.py test_lot1_formats.py test_v3_publish.py test_studio_caption_sync.py -q` | **PASS (111 passed, 7 warnings)** | Non-régression CM ciblée (rerun confirmé). |
| `tests/test_maintenance_page_size.py test_maintenance_providers.py test_maintenance_contract_attachments.py test_maintenance_writes.py -q` | **PASS (13 passed, 6 warnings)** | Maintenance backend ciblé. |
| `tests/test_maintenance_ai_chat.py::test_ai_chat_sport_question_uses_sport_context -vv` | **FAIL (1)** | `TypeError: fake_context() takes 2 positional arguments but 3 were given` |
| `tests/community_manager/*` (suite complète) | **Résultat précédent connu: 187 passed, 1 failed** (`test_audio_selection...no_french_eligible`, catalogue/NAS local). Suite complète non rerunnée en Phase 8. | Échec connu hors correctifs mapping/housing. |

## Analyse échec `test_maintenance_ai_chat`
- Test: `tests/test_maintenance_ai_chat.py::test_ai_chat_sport_question_uses_sport_context`.
- Erreur: le mock local `fake_context()` accepte 2 args, mais le code appelle `_build_sport_context(db, current_user, data.message)` (3 args).
- Signature réelle observée: `app/api/ai.py:85` `async def _build_sport_context(db: AsyncSession, user: User, question: str | None = None) -> dict | None`.
- Conclusion: **incompatibilité test/signature** (test non aligné sur signature actuelle). Aucune modification de `app/api/ai.py` ni du test par cette revue (non présents dans mes corrections). Origine préexistante **plausible**, non prouvée par historique complet.

## Régressions constatées
- Aucune régression démontrée sur les suites ciblées rejouées.
- L'échec ai_chat est isolé et non attribué aux corrections CM/Housing/Maintenance/UI.

## Risques de régression (worktree)
- `app/main.py` modifié (-529/+71) origine incertaine => risque élevé de régression globale non évalué par tests complets.
- Grosses suppressions `UsersPage.js`, `RolesPage.js`, `PermissionsPage.js` (origine incertaine) => risque UI admin.
- `test_v3_publish.py` modifié fortement (origine incertaine) => fiabilité de la baseline test à vérifier.

## Tests non exécutés / manquants
- Suite backend complète `pytest`.
- Tests frontend automatisés hors `maintenanceMappings.test.mjs` (pas d'infra jest/vitest détectée).
- Parcours UI authentifiés E2E.
- Tests Housing backend (aucun test `*housing*` dédié trouvé).
