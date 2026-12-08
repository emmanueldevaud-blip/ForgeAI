# Plan d'actions — Audit global ForgeAI

Date de démarrage: 2026-12-07  
Branche: `master` (vérifiée)  
État Git au démarrage: `?? reports/orca-story-musique-deploiement-test-reel.md` (non suivi, hors périmètre, ne pas toucher)

## Règles appliquées
- Dépôt exclusif: `D:\ForgeAI` (master).
- Aucune modification massive avant cartographie/plan.
- Aucun commit/push/déploiement/modif prod/secrets/.env/migration destructive sans autorisation explicite.
- Pas de suppression de fonctionnalité métier sans validation.
- Délégation uniquement si agent réellement lancé; toute délégation sera tracée.

## Méthode (conforme mission)
1. **Cartographie complète** (en cours) — inventaire backend/frontend/DB/tests/dépendances/intégrations.
2. **Audit technique par domaine** — bugs, dette, sécurité, perf, cohérence.
3. **Audit doublons transversal** — fonctionnel + technique + mutualisation.
4. **Audit UX/esthétique/responsive** — parcours, design system, PC/tablette/iPhone.
5. **Dashboards** — refonte dashboard global + dashboard par module (sur données réelles).
6. **Performance** — requêtes, rendu, cache, traitements coûteux.
7. **Corrections priorisées P0→P3** — par module, avec tests/régression après chaque lot.
8. **Validation & bilans** — tests exécutés/échoués/non exécutés + rapports.

## Priorisation
- **P0**: bugs bloquants, sécurité, perte de données.
- **P1**: dysfonctionnements importants, responsive majeur, fonctions dégradées.
- **P2**: UX, esthétique, rationalisation/mutualisation.
- **P3**: optimisations secondaires/finitions.

## Ordre d'exécution prévu (progressif)
1. Cartographie + inventaire global + dépendances (lecture seule).
2. Fondations transversales à risque: auth/permissions, API client, gestion erreurs, layout/navigation, composants partagés.
3. Modules cœur métier (à confirmer après cartographie): Photos/Médias, Community Manager (Publisher/Calendar/Studio), Sport/Garmin, Admin/Config/Paramètres.
4. Modules secondaires et pages restantes.
5. Dashboard global puis dashboards modules (composants mutualisés).
6. Passe responsive/perf finale + régression globale.

## Avancement immédiat
- [x] Branche/statut Git vérifiés.
- [x] `AGENTS.md` lu.
- [x] Structure projet relevée (compteurs vérifiés).
- [x] Cartographie backend détaillée (explore `ses_db0686065ffeLdH8KedgjYN4lR`, complétée).
- [x] Cartographie frontend détaillée (explore `ses_db0686064ffeUVNXKV4aXnLmeT`, complétée).
- [x] Cartographie tests/stack/dépendances (explore `ses_db0686064ffdpzyfGEIEBHxs5H`, complétée).
- [x] Rapports d'audit/doublons/architecture/dashboard/perf/responsive/tests/bilan initial rédigés (pass 1).
- [ ] Exécution des tests (à autoriser/planifier).
- [ ] Corrections code P0/P1 (à autoriser par lot).

## Délégation réelle en cours
- Sous-agent `explore` (ses_db0686065ffeLdH8KedgjYN4lR) : cartographie backend — lancé.
- Sous-agent `explore` (ses_db0686064ffeUVNXKV4aXnLmeT) : cartographie frontend — lancé.
- Sous-agent `explore` (ses_db0686064ffdpzyfGEIEBHxs5H) : cartographie tests/stack — lancé.
Aucune autre délégation prétendue.
