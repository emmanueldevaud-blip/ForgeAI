# Doublons techniques — ForgeAI

Date: 2026-12-07 (audit statique initial)

## Backend

| ID | Constat | Preuves | Impact | Action |
|---|---|---|---|---|
| T1 | Bootstrap monolithique | `app/main.py`: init DB, registre modules, 9 boucles background, middlewares, SPA/static, retry publish CM | P1 | Extraire `startup_tasks.py`, `background_jobs.py`, `spa_static.py`, `middlewares.py`. |
| T2 | Double voie schéma | `app/db/session.py` `init_db()` -> `create_all()` + Alembic (`alembic/versions` 113) | P0/P1 | Définir stratégie unique (Alembic source of truth en env normal), garder create_all seulement test contrôlé. |
| T3 | Préfixes API chevauchants | `app/main.py` inclut `sport_publications.router` et `community_manager.sport_router` sur `/sport/publications` | P1 | Unifier routeur/publication endpoints, conserver compatibilité par alias explicite documenté. |
| T4 | Modèle agrégat Sport | `app/models/sport.py` contient sport + publications + CM + story drafts + tokens Meta | P1 | Scinder par domaine (`sport_activity.py`, `sport_publication.py`, `community_calendar.py`, `story_draft.py`, `meta_tokens.py`) avec imports compat. |
| T5 | Normalisation/import dupliquée | `services/agenda_import.py` et `services/housing_import.py` (fonctions norm/parse similaires) | P2 | Utilitaire commun `services/import_utils.py` (sans changer règles métier). |
| T6 | Exceptions silencieuses | boucles background `except Exception: pass/print` (`app/main.py`) | P1 | Logger structuré + métriques/compteurs d'échec. |
| T7 | Config surchargée | `app/core/config.py` centralise tous domaines/intégrations | P2 | Scinder settings par domaine (compat `Settings` façade). |
| T8 | Dépendances test dans runtime | `pyproject.toml` inclut pytest/faker dans dépendances principales | P3 | Déplacer vers extra `[project.optional-dependencies].test`. |

## Frontend

| ID | Constat | Preuves | Impact | Action |
|---|---|---|---|---|
| T9 | Modales custom dupliquées | `UsersPage`, `AgendaPage`, `BuildingsPage`, `HousingEmailTemplatesPage`, `ITAssetPage`, `ActiveDirectoryPage`, `AuditPage`, `SurveillancePage`, etc. | P1 | Composant `Modal` générique (header/body/footer, ESC, focus trap, overlay). |
| T10 | Toasts dupliqués | `UsersPage.showToast`, `AgendaPage._toast`; pas de composant toast partagé | P2 | `ToastService` + composant unique `aria-live`. |
| T11 | Tables manuelles vs `Table.js` | `Table.js`/`UserTable.js` existent mais beaucoup de pages rendent `<table>` custom | P2 | Étendre `Table` (colonnes/actions/loading/empty/accessibilité) et migrer progressivement. |
| T12 | États loading/error/empty dispersés | `MainContent` existe mais pages ont `renderTableState`/markup local | P2 | Helpers UI communs (`LoadingBlock`, `EmptyState`, `ErrorState`). |
| T13 | Navigation/icônes dupliquées | `Sidebar.js`, `MobileSidebar.js`, `NavItem.js` portent maps SVG/rendu nav redondants | P2 | Source icônes/nav unique (`navIcons.js`, modèle nav partagé). |
| T14 | Cartes KPI/dashboard dupliquées | Dashboard/Intendance/Sport/Analytics/Domotique pages construisent cartes à la main | P2 | Composants `StatCard`, `ChartCard`, `DashboardGrid`. |
| T15 | API client patterns hétérogènes | `services/api.js` existe mais certains services/pages peuvent gérer erreurs/loading différemment (à confirmer) | P1/P2 | Normaliser erreurs/loading/retry via client unique. |
| T16 | Cache SW sensible au versioning | `sw.js` stale-while-revalidate assets versionnés; nombreux `?v=` | P2 | Garder politique version bump automatique/documentée; éviter HTML/API cache. |

## CSS

| ID | Constat | Preuves | Impact | Action |
|---|---|---|---|---|
| T17 | `app.css` volumineux transverse | `src/public/css/app.css` + `forgeai-ui.css` + fichiers domaine | P2 | Découper par couches (base/components/layout/pages) et supprimer règles mortes. |
| T18 | Styles focus/états possiblement incohérents | focus-visible présent globalement mais beaucoup de règles locales | P2 | Normaliser composants boutons/inputs/modales/tableaux. |