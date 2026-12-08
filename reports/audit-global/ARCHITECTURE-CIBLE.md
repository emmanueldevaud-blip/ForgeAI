# Architecture cible — ForgeAI

Date: 2026-12-07

## Principes
- Domaines métier explicites, frontières API claires, composants UI mutualisés.
- Une seule source de vérité pour schéma (Alembic), navigation/modules, et contrats publication/média.
- Compatibilité progressive (adapters) sans big-bang.

## Backend (cible)

### 1. Découpage bootstrap
- `app/main.py` réduit à: création app, config, middlewares, montage routeurs, santé.
- Extraire: `app/core/startup.py`, `app/core/background_jobs.py`, `app/core/http_middleware.py`, `app/core/static_spa.py`.

### 2. Domaines
- `auth_rbac/`, `admin_modules/`, `buildings_equipment/`, `housing/`, `maintenance/`, `intendance/`, `agenda/`, `it_assets/`, `domotique_surveillance/`, `photos_media/`, `sport/`, `community_manager/`, `meta_analytics/`, `notifications/`, `ai/`.
- Pour chaque domaine: `api.py`, `service.py`, `schemas.py`, `models.py` (ou sous-dossier), tests associés.

### 3. Publication/média unifiés
- Contrat unique "PublicationDraft/PublicationJob" pour Post/Carousel/Reel/Story.
- Pipeline média commun: sélection -> préparation -> rendu/validation -> planification -> publication -> statut.
- Adapters Meta/IG/FB/Story spécifiques, pas de logique dupliquée dans pages.

### 4. Schéma & migrations
- Alembic = source de vérité.
- `create_all()` limité aux tests/bootstraps explicitement contrôlés.

### 5. Observabilité/sécurité
- Logging structuré sur jobs background (début/fin/erreur/durée).
- Rate limit centralisé, exemptions documentées.
- Audit des scripts deploy/secrets (hors `.env`).

## Frontend (cible)

### 1. Shell
- `AppShell` + nav unique (desktop/mobile) alimentée par config nav partagée.

### 2. Design system
- Tokens (`design-tokens.css`) + primitives (`Button/Input/Select/Modal/Table/Toast/Card/Badge/Tabs`).
- `app.css` découpé: base, layout, components, pages.

### 3. Dashboard framework
- `DashboardGrid`, `StatCard`, `ChartCard`, `ActivityList`, `AlertList`, `QuickActions`.
- Contrat data: `{value, label, delta?, status?, source, updatedAt, emptyState}`.

### 4. Modules pages
- Pattern page: header actions + filtres + contenu + états loading/empty/error.
- Formulaires/modales standardisés.

## Migration progressive
- Lot A (fondations): Modal/Toast/Table/States + extraction main.py.
- Lot B (CM/Publisher): unifier parcours et composants média.
- Lot C (Dashboards): global puis modules.
- Lot D (nettoyage): routes placeholder, code mort, découpe CSS.