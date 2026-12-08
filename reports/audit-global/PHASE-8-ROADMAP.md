# Phase 8 — Roadmap avant mise en production

## Priorisation

### P0 (bloquant critique)
1. **Séparer le worktree sale** : cartographier/valider les changements préexistants incertains (`app/main.py`, `app/services/auth.py`, grosses suppressions Users/Roles/Permissions/AppShell/etc.). Impact: risque régression globale/prod. Action: revue humaine + split par lots.
2. **Valider permissions réelles** sur modules modifiés (Housing/Maintenance/CM/Photos/Agenda). Impact: fuite ou blocage fonctionnel. Action: recette isolée avec comptes par rôle.
3. **Q8 idempotence publication** (migration contrainte unique jobs actifs) : décision + migration contrôlée. Impact: double publication possible. Action: autorisation explicite + backup + migration test.

### P1 (important)
1. **Recette UI authentifiée Housing/Maintenance** (CRUD, transitions, PJ, planning/import). 
2. **Photos volume réel 136k**: mesurer mémoire/temps/réseau avant virtualisation. 
3. **Contrat backend Maintenance permissif** (enums strings) : renforcer validation côté schéma/API.
4. **Échec `test_maintenance_ai_chat`** : aligner test ou signature selon intention métier.

### P2 (nécessaire mais non bloquant immédiat)
1. Refactor progressif `HousingPlanningPage.js` (gros fichier).
2. Nettoyage mojibake résiduel hors zones touchées.
3. Ajouter tests backend Housing ciblés.
4. Standardiser composants/états UI (DataState/confirm/toast) sur pages restantes.

### P3 (amélioration)
1. Dashboard global/Agenda/CM avec KPIs réels uniquement.
2. Virtualisation DOM Photos après mesure.
3. Documentation design system.

## Mise en production
- **Indispensable avant prod**: P0 + recette P1 Housing/Maintenance/CM sur env isolé + validation migration Q8.
- **Avant ouverture tous utilisateurs**: P1 complet + perf Photos mesurée.
- **Peut attendre**: P2/P3.

## Autorisations nécessaires
- Toute migration DB (Q8).
- Toute modification `.env`/secrets.
- Tout déploiement/push/commit.
- Toute action Meta/NAS/infra externe.
