# CHEF-PROJET — Queue d'exécution (ForgeAI)

Date: 2026-12-07  
Dépôt: `D:\ForgeAI` (branche `master`)  
Rôle: coordination technique uniquement (aucune modification de code).  
Règle: **aucun commit / aucun push / aucun déploiement**.

## Sources lues (preuves)
- `reports/audit-global/AUDIT-GLOBAL.md`
- `reports/audit-global/PLAN-ACTIONS.md`
- `reports/audit-global/CONTRATS-API-RISQUES.md`
- `reports/audit-global/UI-MUTUALISATION-PLAN.md`
- `reports/audit-global/EXECUTION-CHANTIER.md`
- `reports/audit-global/TESTS.md`
- `reports/audit-global/LOT-A-ETAT.md`
- `reports/audit-global/BILAN-FINAL.md`
- État git actuel (`git status --short`, `git diff --stat`) lu le 2026-12-07.

## État courant (factuel)
- Branche: `master`.
- Arbre de travail: **modifié, non commité** (43 fichiers modifiés selon `git diff --stat`, ~696 insertions / 1061 suppressions). Aucun fichier non suivi dans les rapports globaux listés (le statut montre uniquement des `M`).
- Lot A déjà engagé en local (tracé par rapports): extraction `app/core/background_tasks.py` + `app/core/http_setup.py`, simplification `app/main.py`, correctifs auth/tests CM, mutualisations UI partielles (`Toast/DataState/Modal`), correctifs contrats `sportApi.js` + dédup basique publish Story/render.
- Délégation réelle déjà tracée par les rapports existants uniquement: 3 sous-agents explore (cartographie backend/frontend/tests-stack) + 1 sous-agent général pour migration toast 6 pages admin (mentionné dans `LOT-A-ETAT.md`). **Aucune autre délégation inventée.**
- Validations connues (rapports): `py_compile` ciblé OK; `test_lifespan_shutdown.py` + `test_security_fixes.py` = 16 passed; lot0/lot1 CM = 29 passed; `tests/test_auth.py` = 64 passed; syntaxe JS vérifiée sur composants/pages migrés. Suite ciblée "8 fichiers" mentionnée mais liste nominative non tracée.

## Objectif de la queue
Finir le chantier de stabilisation/refonte progressive **sans commit/push/deploy**, en sécurisant d'abord les contrats/fiabilité, puis en terminant la mutualisation UI et la couverture tests.

## Queue ordonnée

| ID | Statut | Priorité | Lot | Objectif | Fichiers ciblés (indicatifs) | Risque | Prérequis | Test / validation | Critère done | Parallélisable |
|---|---|---|---|---|---|---|---|---|---|---|
| Q1 | doing | P1 | Gel & baseline de contrôle | Figer l'état local non commité comme baseline de travail (inventaire des diffs, pas de mélange de sujets). | `reports/audit-global/*`, `git status/diff` (lecture), aucun fichier code | Faible (process) | Aucun | Capturer `git status --short`, `git diff --stat`, liste des tests déjà passés (rapports) | Baseline écrite; aucun nouveau lot lancé sans rattachement à la queue | Non (point d'entrée) |
| Q2 | todo | P1 | Contrats planification/publication (**SENSIBLE**) | Clarifier le contrat de planification/publication (statut cible, `scheduled_at`, comportement worker/API/UI) avant autres changements CM. | `app/api/community_manager.py`, `app/services/community_manager/studio.py`, `app/core/background_tasks.py`, `src/public/js/services/sportApi.js`, pages CM/Studio concernées, tests `tests/community_manager/*`, `tests/test_publish_job_status.py` | Élevé (états métier divergents, publication réelle) | Q1; décision propriétaire sur statut (`validated+scheduled_at` vs `scheduled`) | Tests ciblés CM publish/schedule; test unitaire du worker `_cm_publish_loop`; vérif manuelle flux planifier->publier en local | Contrat écrit/implémenté de façon cohérente API+worker+UI+tests; aucun état ambigu non documenté | Non (décision/contrat transverse) |
| Q3 | todo | P1 | Idempotence DB/publication/render (**SENSIBLE**) | Durcir l'idempotence (Story publish, CM publish, montage render) contre double-clic/concurrence/multi-instance. | `app/api/community_manager.py`, `app/services/community_manager/studio.py`, `app/core/background_tasks.py`, modèles/jobs photo (`app/models/*photo*`, jobs), migrations Alembic **seulement si autorisées** | Élevé (doublons de publication, effets externes Meta) | Q2 (contrat statut clarifié); décision sur stratégie DB/transaction | Tests concurrence simulée (double appel publish/render), vérif dédup atomique, non-régression jobs existants | Un double appel ne crée qu'un job/effet cible; garde atomique documentée; cas `force` défini | Non (touche flux publication critique) |
| Q4 | todo | P1 | Harmonisation préfixe `/sport/publications` | Unifier ownership/permissions/dépendances module entre `sport_publications.router` et `community_manager.sport_router`. | `app/main.py`, `app/api/sport_publications.py`, `app/api/community_manager.py`, `app/api/sport.py`, `src/public/js/services/sportApi.js` | Moyen/Élevé (auth/module gating, compat clients) | Q2; décision propriétaire sur routeur propriétaire/compat | Tests API permissions/module (sport activé/désactivé, CM activé/désactivé), non-régression endpoints existants | Matrice auth/module cohérente et testée; surfaces dupliquées documentées ou dépréciées | Partiellement (analyse possible en parallèle, changement code séquencé) |
| Q5 | todo | P1 | Stabilisation tests/traçabilité | Rendre les validations reproductibles (liste nominative des suites ciblées, résultats consignés). | `tests/**`, `tests/frontend/**`, `package.json` (lecture d'abord), `reports/audit-global/TESTS.md` (mise à jour rapport si demandé) | Moyen (faux positifs / environnement DB) | Q1; autorisation exécution tests + env DB | Exécuter suites ciblées P0/P1 nommées; consigner commandes/résultats; ajouter tests contrats Q2-Q4 | Chaque lot critique a une commande de test explicite et un résultat consigné | Oui (lots de tests par domaine) |
| Q6 | todo | P2 | UI mutualisation — toasts locaux restants | Remplacer les toasts locaux restants par `Toast.js` (flux sensibles en dernier). | `src/public/js/pages/PhotosPage.js`, `src/public/js/pages/CommunityPublisherPage.js`, `src/public/js/components/Toast.js` | Moyen (feedback utilisateur/publication) | Q1; Q5 pour non-régression ciblée | Vérif syntaxe JS; smoke test manuel pages Photos/Publisher; pas de double-toast | Aucun `_showToast`/toast DOM local restant sur pages ciblées (ou wrapper justifié documenté) | Oui (Photos séparable de Publisher) |
| Q7 | todo | P2 | UI mutualisation — `confirm/alert` natifs simples | Migrer les `confirm/alert` natifs des pages simples/moyennes vers `confirmModal`/`ConfirmDialog`. | Pages Maintenance*, Housing* (hors Planning), Photos, ITAsset, Equipment, StoryStudio, AgendaImport, AIAssistant, etc. (cf. UI-MUTUALISATION-PLAN) | Moyen (actions destructives) | Q6 ou au moins Toast disponible; Q5 smoke checks | Vérif syntaxe JS; tests manuels suppressions/annulations | Confirmations destructives critiques passent par modal partagé; pas de régression annuler/confirmer | Oui (par module/page) |
| Q8 | todo | P2 | CommunityPublisherPage fetch refactor (**SENSIBLE**) | Migrer les `fetch()` directs restants vers `ApiClient`/service dédié sans changer les contrats métier. | `src/public/js/pages/CommunityPublisherPage.js` (11 `fetch()` détectés), `src/public/js/services/sportApi.js` ou service CM dédié, `src/public/js/services/api.js` | Élevé (publication/studio/montage, flux long) | Q2-Q4 stabilisés; Q6 toast unifié; Q5 | Tests manuels flux draft/génération/analyze/render/publish; vérif erreurs API/toasts; tests frontend si ajoutés | Plus de `fetch()` direct métier dans `CommunityPublisherPage.js`; gestion erreurs centralisée | Non (page sensible, gros volume) |
| Q9 | todo | P2 | HousingPlanningPage décomposition (**SENSIBLE, volumineuse**) | Réduire la taille/complexité de `HousingPlanningPage.js` (1867 lignes) sans régression fonctionnelle; confirm/alert déjà migrés. | `src/public/js/pages/HousingPlanningPage.js`, composants housing/planning partagés à extraire | Élevé (page volumineuse, risque régression planning) | Q7 (patterns modaux/toasts stabilisés), Q5 | Vérif syntaxe JS; smoke test planning (création/édition/suppression/affichage) | Comportement inchangé; logique découpée en modules/composants; page plus petite et lisible | Non (refactor structurant) |
| Q10 | todo | P2 | Mutualisation DataState / formatters / FormModal | Généraliser états loading/empty/error et formatters, puis modales CRUD répétitives. | `src/public/js/components/DataState.js`, `Modal.js`, `utils/*` (à créer si lot autorisé), pages admin/Maintenance/Housing/Intendance | Moyen (UI hétérogène) | Q6-Q7; Q8/Q9 sur pages sensibles | Vérif syntaxe JS; smoke test listes/formulaires; captures responsive ciblées | Pages ciblées utilisent DataState/formatters partagés; moins de helpers dupliqués | Oui (par famille de pages) |
| Q11 | blocked | P0 | Sécurité/opsec scripts & config deploy (**décision propriétaire**) | Traiter secrets hardcodés/montages sensibles Docker/deploy sans toucher `.env`. | `deploy/sync-vps-to-local.sh`, `docker-compose.yml`, docs/scripts associés | Très élevé (secret leak / opsec) | Autorisation propriétaire explicite; périmètre validé; ne pas toucher `.env`/prod | Revue statique + test démarrage local/dev autorisé; scan secrets | Aucun secret hardcodé restant dans scripts ciblés; montages sensibles justifiés/réduits | Oui (séparable du code applicatif) après autorisation |
| Q12 | blocked | P0/P1 | Schéma DB `create_all()` vs Alembic (**décision propriétaire**) | Choisir et appliquer une stratégie unique de gestion de schéma. | `app/db/session.py`, `app/main.py`, `alembic/`, `docker`/scripts démarrage | Très élevé (dérive schéma) | Autorisation propriétaire; stratégie migration/rollback | Boot sur base vierge + base existante; `alembic upgrade head`; tests ciblés DB | Une seule source de vérité de schéma; comportement documenté | Non (fondation transverse) |
| Q13 | todo | P2 | Responsive/perf/dashboards (mesures réelles) | Valider responsive/perf et lancer refonte dashboard pilotée par données réelles. | `src/public/js/pages/Dashboard*`, `components/*Dashboard*`, `app.css`, modules CM/Photos/Sport | Moyen (UX/perf perçue) | Q5 minimum; Q10 recommandé | Captures 1920/1366/768x1024/390x844/375x812; mesures latence/requêtes; smoke tests | Dashboards utiles sur données réelles; pas de régression responsive critique | Oui (dashboard module par module) |

## Lots sensibles (à traiter explicitement)

### S1 — CommunityPublisherPage fetch refactor (**SENSIBLE**)
- Constat actuel: `src/public/js/pages/CommunityPublisherPage.js` contient encore **11 appels `fetch()` directs** et un wrapper toast local (`_showToast`, ligne ~1786) alors que `Toast` partagé est importé.
- Pourquoi sensible: page centrale publication/studio/montage; risque de régression sur brouillons, rendu, publication, erreurs réseau.
- Règle: ne pas mixer ce refactor avec le changement de contrat planification/publication; migrer derrière service API mutualisé et valider chaque flux.

### S2 — HousingPlanningPage déjà migrée confirm/alert mais reste volumineuse (**SENSIBLE**)
- Constat actuel: `src/public/js/pages/HousingPlanningPage.js` ne contient **plus de `confirm/alert` natifs** détectés, mais reste **très volumineuse (1867 lignes)**.
- Pourquoi sensible: dette de lisibilité/maintenabilité élevée; tout refactor structurel peut casser le planning.
- Règle: refactor de découpe uniquement (extraction composants/services), sans changement fonctionnel ni changement UX non demandé.

### S3 — Contrats planification/publication (**SENSIBLE**)
- Constat actuel (rapports + code): endpoint schedule planifie réellement (`scheduled_at` posé) mais statut conservé `validated`; le worker CM consomme `validated/scheduled` avec `scheduled_at` échu. Dédup basique ajoutée côté publish/story/render, mais pas contrat unifié.
- Pourquoi sensible: ambiguïté d'état métier, risque de double publication ou de non-publication selon client/worker.
- Règle: prendre une décision de contrat explicite avant migration UI/worker supplémentaire.

### S4 — Idempotence DB (**SENSIBLE**)
- Constat actuel: dédup basique par recherche de jobs `pending/running` (Story/CM/render) présente; pas de garde atomique transactionnelle/claim robuste.
- Pourquoi sensible: double-clic, retry réseau, concurrence multi-instance peuvent créer des doublons.
- Règle: viser une protection atomique côté DB/transaction (ou contrainte équivalente) et couvrir par test de concurrence; ne pas se limiter à un check-then-insert.

## Relance (quand un lot se termine) — checklist opérationnel

- [ ] 1. **Clôture factuelle du lot**
  - [ ] Noter le lot terminé (ID), la date/heure, et le périmètre exact (fichiers touchés).
  - [ ] Confirmer qu'aucun commit/push/déploiement n'a été fait.
  - [ ] Mettre à jour le statut du lot (`done` / `blocked` / `partial`) dans cette queue.
- [ ] 2. **Contrôle qualité minimal**
  - [ ] Lister les tests/commandes réellement exécutés (nom complet des fichiers de test + résultat).
  - [ ] Lister les tests NON exécutés mais impactés.
  - [ ] Vérifier absence de régression sur les flux sensibles du lot (auth, publication, planning, etc.).
- [ ] 3. **Contrôle git**
  - [ ] Relire `git status --short` et `git diff --stat`.
  - [ ] Vérifier qu'il n'y a pas de dérive hors périmètre (fichiers non liés).
  - [ ] Si un fichier hors périmètre a changé: stop, documenter, demander arbitrage.
- [ ] 4. **Décision de suite (immédiate)**
  - [ ] Si le lot a révélé une décision propriétaire: marquer le lot dépendant `blocked` + écrire la question précise.
  - [ ] Sinon, prendre le **premier lot `todo` non bloqué** dans l'ordre Q1→Q13.
  - [ ] Vérifier les prérequis du lot choisi (contrat, autorisation test, env DB, dépendance lot précédent).
- [ ] 5. **Lancement du lot suivant (cadre)**
  - [ ] Rédiger un brief d'exécution: objectif, fichiers cibles, hors périmètre, tests attendus, critère done.
  - [ ] Limiter le lot à un seul thème (ou deux thèmes clairement parallélisables).
  - [ ] Interdire explicitement commit/push/deploy/migration destructive sans autorisation.
- [ ] 6. **Traçabilité**
  - [ ] Mettre à jour le rapport de lot concerné (`LOT-A-ETAT.md` ou rapport dédié) avec preuves.
  - [ ] Ajouter les risques résiduels et le prochain lot recommandé.

## Prochaine action immédiate (si relance maintenant)
1. Exécuter Q1 complètement: produire un snapshot de baseline (statut git + diff stat + validations déjà connues) et confirmer le point d'arrêt "aucun commit/push/deploy".
2. Obtenir la décision propriétaire pour Q2 (contrat planification/publication: `validated+scheduled_at` ou statut `scheduled`) car Q3/Q4/Q8 en dépendent.
3. Après décision Q2, lancer Q5 (tests ciblés nominatifs contrats planification/publication/idempotence) avant toute nouvelle retouche code sur les flux sensibles.


## Q8 - Idempotence publication (état)
- Fait (code, sans migration): dédup Story publish ajoutée (jobs pending/running même draft_id/kind) + retour `deduped`; dédup montage render quand `force=false` et job actif existant.
- Existant conservé: endpoints publish Studio font déjà une dédup par `publication_id` sur jobs pending/running.
- Fait (lot suivant): `_cm_publish_loop` utilise désormais un claim atomique `UPDATE ... WHERE status in (validated,scheduled) AND shared_at IS NULL` avant enqueue (réduit double prise inter-process) + correction bug critique `user.id` indéfini -> `fresh.user_id` + garde `user_id` manquant.
- Fait (lot suivant): endpoints `publish_draft` et `publish_story_draft` ajoutent un verrou best-effort `SELECT ... FOR UPDATE` (fallback rollback pour SQLite/mocks) avant la dédup/enqueue.
- Limite restante (robustesse multi-instance): pas de contrainte DB unique sur jobs actifs publication; le verrou best-effort dépend du moteur/transaction.
- Proposition (NON exécutée, nécessite décision/migration): contrainte/index unique partielle sur jobs actifs (`type`, `payload publication_id`) ou table lock dédiée via migration Alembic. Ne pas exécuter sans validation propriétaire.
