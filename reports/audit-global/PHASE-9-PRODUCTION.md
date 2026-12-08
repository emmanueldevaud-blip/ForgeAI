# Phase 9 — Décision préparation mise en production

## Matrice

| Domaine | État | Risque | Action restante |
|---|---|---|---|
| Code (correctifs revue) | Partiellement validé | Moyen | Séparer lots revue vs préexistants incertains; revue ciblée app/main.py et pages admin. |
| Tests automatisés ciblés | Partiellement validé | Moyen | CM/maintenance/auth/mapping OK; suite complète backend non exécutée; E2E absent. |
| Authentification | Partiellement validé | Moyen | `test_auth.py` 64 passed mais fichier modifié préexistant; recette login réelle requise. |
| Permissions | Non validé | Élevé | Recette isolée par rôles (403/lecture seule/écriture) requise. |
| Base de données | Bloqué pour migration | Élevé | Q8 non autorisée; aucune migration destructive. |
| Photos (fonctionnel) | Partiellement validé | Moyen | API smoke OK; UI/parcours non validés. |
| Photos (perf 136k) | Non validé | Élevé | Mesures réelles requises (DOM/mémoire/réseau) avant virtualisation. |
| Community Manager | Partiellement validé | Moyen/Élevé | Tests ciblés OK; idempotence Q8 en attente; pas de publication réelle. |
| NAS/audio | Bloqué | Moyen | Catalogue/NAS réel indisponible pour validation complète. |
| Interface mobile | Non validé | Moyen | Pas de test viewport/réel. |
| Sauvegardes | Non validé | Élevé | Procédure backup/restore à confirmer avant migration/deploy. |
| Déploiement | Bloqué | Élevé | Aucun deploy/retest 2633; dépend décision GO. |

## Anomalies traitées (Phase 9)
- `tests/test_maintenance_ai_chat.py::test_ai_chat_sport_question_uses_sport_context` : mock aligné sur signature réelle `_build_sport_context(db, user, question=None)` + assertion non-régression sur passage du message. Test passe (5 passed dans le fichier).

## Anomalies/risques non traités (justifiés)
- `app/main.py` (-529/+71), `app/services/auth.py`, `test_auth.py`, grosses suppressions Users/Roles/Permissions/AppShell/etc. : origine incertaine, pas de défaut démontré isolable sans risque. **Préservés.**
- Q8 migration, Meta #100, retest 2633, NAS réel : blocages externes/autorisations.

## Conditions indispensables avant mise en production
1. Séparer/valider les changements préexistants incertains (P0).
2. Recette UI authentifiée isolée sur parcours critiques Housing/Maintenance/CM/Photos/Agenda.
3. Validation permissions par rôle.
4. Décision + migration Q8 testée avec backup/rollback.
5. Vérification sauvegarde/restauration.
6. Smoke post-deploy (2633) autorisé.

## Décision
**NON PRÊT pour mise en production.**  
**Partiellement prêt pour recette technique isolée** (smoke API + tests ciblés verts, plan de recette prêt).
