# Audit global — ForgeAI (Phase 2 initiale)

Date: 2026-12-07  
Base: cartographie code (lecture seule) + rapports sous-agents explore.  
Limite: audit statique initial; pas de modification applicative; pas d'exécution de suite complète à ce stade.

## Synthèse exécutive
ForgeAI est une application large (24 modules API, 267 services, 60 pages, 113 migrations). Le socle est riche mais présente une dette transversale: bootstrap backend surchargé, doublons UI/flux, couplage domaine Sport/CM/Meta, hétérogénéité des patterns frontend, et chaîne de tests/frontend-CI incomplète. Les corrections doivent être priorisées P0/P1 avant refonte visuelle de masse.

## Constats priorisés

### P0 — Sécurité / fiabilité / risque d'exploitation
1. **Secrets/credentials exposés dans scripts/config d'exploitation** (à traiter avec autorisation, sans toucher `.env`).
   - `deploy/sync-vps-to-local.sh`: identifiants DB en dur (constaté par cartographie tests/stack).
   - `docker-compose.yml`: défauts sensibles (mots de passe MySQL exemple) + montage `${HOME}/.ssh`, repo complet `.:/app/repo`, config/caches home dans conteneur.
   - Impact: surface d'exfiltration/erreur opérationnelle.
2. **Rate-limit/contrôles à vérifier de bout en bout**.
   - `app/main.py` contient shim slowapi + exemptions codées en dur (`/community-manager/studio/publish-job/`, assets SPA). `app/core/config.py` défaut `RATE_LIMIT_ENABLED=False` alors que compose peut activer.
   - Impact: protection inégale selon environnement/route.
3. **Double mécanisme schéma DB**.
   - `init_db()` fait `create_all()` au démarrage (`app/db/session.py`) et Alembic est aussi utilisé (`alembic/`, déploiement `alembic upgrade head`).
   - Impact: dérive schéma, bugs masqués, environnements incohérents.

### P1 — Bugs/dysfonctionnements/maintenabilité forte
1. **`app/main.py` monolithique** (bootstrap + 9 boucles background + middlewares + static/SPA + logique métier CM publish retry).
   - Impact: régressions fréquentes, testabilité faible, observabilité faible (`except Exception: pass/print`).
2. **Chevauchement domaine Sport/CM/Publication**.
   - `community_manager.sport_router` monté sur `/sport/publications` en plus de `sport_publications.router`; `app/models/sport.py` agrège sport+publications+CM+story drafts+tokens Meta.
   - Impact: responsabilités floues, duplication/effets de bord.
3. **Gestion modules double (registre mémoire + table DB + import-time registration)**.
   - Impact: états incohérents possibles, complexité boot.
4. **Frontend: hétérogénéité patterns UI**.
   - Modales/toasts/loading/tables/nav icons dupliqués dans pages/composants (voir `DOUBLONS-TECHNIQUES.md`).
   - Impact: UX incohérente, accessibilité inégale, corrections répétées.
5. **Chaîne test/CI incomplète**.
   - `npm test` placeholder; pas de CI `.github`; tests frontend non branchés; aucun `src/**/*.test.*`.
   - Impact: régressions non détectées (notamment 60 pages).

### P2 — UX/esthétique/rationalisation
1. **Design system partiel**: tokens/layout présents mais `app.css` volumineux transverse + styles feature séparés + `forgeai-ui.css` superposé.
2. **Navigation/recherche**: recherche header non branchée (`AppShell._handleSearch()` log console). Duplication Sidebar/MobileSidebar/NavItem (3 maps d'icônes).
3. **Dashboards**: dashboard global et dashboards modules à auditer fonctionnellement (données réelles, actions utiles, états vides/erreurs).
4. **Responsive**: media queries nombreuses mais hétérogènes; validation réelle 1920/1366/768x1024/390x844/375x812 non effectuée.

### P3 — Optimisations/finition
1. Polling/tâches périodiques multiples (IT/surveillance/photo/CM/meta/sport) à profiler.
2. Dépendances test dans runtime (`pyproject.toml`).
3. Standardisation scripts E2E (`e2e_*.mjs`) dans runner documenté.

## Modules à auditer en détail (ordre recommandé)
1. Auth/RBAC/Admin/Modules (fondation sécurité/navigation)
2. Community Manager + Publisher + Studio + Story + Calendar (zone sensible récente)
3. Photos/Médias (volume + stockage + jobs)
4. Sport/Garmin/Publications/Meta analytics (chevauchements)
5. Dashboard global + dashboards modules
6. Hébergement/Intendance/Maintenance/Bâtiments/Équipements
7. Agenda/Domotique/Surveillance/IT/Volunteers/Administrative/AI/Notifications

## Tests
- Exécutés: **aucun** (audit statique initial).
- Existants: 71 backend + 24 frontend scripts.
- Non exécutés: suites pytest/backend/frontend/E2E/responsive manuel.
- À lancer en priorité (quand phase correctifs): tests auth/rbac, CM/publisher/story, photos, sport/publications/meta, security/rate-limit.

## Décisions requises (propriétaire)
- Confirmer périmètre des modules "génériques placeholder" à conserver/supprimer.
- Autoriser stratégie de nettoyage secrets/scripts deploy (sans toucher `.env`).
- Valider priorités de refonte dashboard global + dashboards par module (KPIs métier attendus).
- Autoriser exécution des tests (et environnement DB requis) puis lots de correction.