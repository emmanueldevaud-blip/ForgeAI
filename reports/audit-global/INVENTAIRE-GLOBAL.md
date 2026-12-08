# Inventaire global — ForgeAI

Date: 2026-12-07  
Branche: `master` | Statut Git départ: `?? reports/orca-story-musique-deploiement-test-reel.md` (intouché)  
Méthode: lecture seule code + cartographie 3 sous-agents explore (`ses_db0686065ffeLdH8KedgjYN4lR` backend, `ses_db0686064ffeUVNXKV4aXnLmeT` frontend, `ses_db0686064ffdpzyfGEIEBHxs5H` tests/stack).

## 1. Baseline mesurée
- `app/api`: 24 fichiers | `app/services`: 267 fichiers | `app/models`: 21 fichiers | `alembic/versions`: 113
- `src/public/js/pages`: 60 | `components`: 21 | `services`: 20 | `stores`: 3
- `tests`: 71 fichiers (64 racine + 8 `tests/community_manager/` + `conftest.py`)
- `tests/frontend`: 24 fichiers (`.test.mjs/.test.js`) ; **aucun** `src/**/*.test.*`

## 2. Backend

### Point d'entrée / bootstrap (`app/main.py`)
- FastAPI + `lifespan`: `init_db()` (`create_all`), `register_all_modules()` (import + startup fallback), seed RBAC, sync statuts modules DB↔registre, applique config AI gateway + VAPID depuis DB, seed domotique.
- Boucles background: Garmin sync (15 min), AD sync nocturne (03:00 Europe/Paris), analyse sport (60s), meta sync (4h), boucle domotique, surveillance motion (5s), photo jobs poll + scan NAS planifié, publication CM planifiée (60s), monitoring IT (5 min) + refresh interfaces web; shutdown/cancel propre.
- Middlewares/handlers: shim compat slowapi/FastAPI + exemptions rate-limit assets SPA et polling publish-job CM; `SlowAPIMiddleware`; handler `PhotoServiceError`; CORS.
- SPA/static: sert `src/public` (`/css,/js,/images,/vendor,/icons,/music`), `/`, `/manifest.webmanifest`, `/sw.js`; middleware fallback SPA + catchall; `/files/*` 404. Santé: `GET /health`.

### API (`app/api`, 24 fichiers, ~440 routes observées par cartographie)
- `/auth` (29) auth locale/SSO/JWT/profil/users/register.
- `/admin/users` (33) + `/admin/settings` settings/admin.
- `/admin/audit-logs` (3).
- `/modules` (13) registre/navigation/enable/disable/install.
- `/dashboard` (2) widgets.
- `/buildings` (25), `/equipment` (11), `/housing` (45), `/maintenance` (37), `/intendance/expenses` (28), `/it-assets` (28), `/volunteers` (5), `/administration` (20), `/agenda` (17).
- `/sport` (25), `/sport/publications` (18 + public router) **aussi monté via** `community_manager.sport_router` (3 routes) => chevauchement préfixe.
- `/community-manager` (61) stratégie/calendrier/studio/drafts/publish/story/music/suggestions.
- `/sport/analytics/meta` (16).
- `/domotique` (34), `/photos` (52 + public router), `/ai` (5), `/development` (3), `/notifications` (8).
- `deps.py`: auth bearer+cookie, RBAC (`require_permission/any/all`), `require_module_enabled` (DB), SSO Kerberos proxy de confiance + CSRF double-submit.

### Services (`app/services`, 267 fichiers)
- Cœur: auth/rbac/admin/audit/modules, buildings/equipment/housing/maintenance/intendance/it_asset/volunteer/administrative/agenda, dashboard.
- Sport: `sport*.py`, `garmin.py`, `sport_agent/*`, `community_manager/*`, `studio_render.py`, `story_orchestrator.py`, `video_montage/*`.
- IA: `ai_gateway/*`, `ai/model_router.py`, `sport_ai.py`.
- Meta/analytics: `meta_analytics/*`, `sport_instagram*.py`, `sport_media_publish.py`.
- Photos: `photo/*` (storage/thumbnails/metadata/analysis/embeddings/faces/geocoding/ai_search/edits/scan/jobs).
- Domotique/surveillance: `domotique/*`, `surveillance*.py`, `notification*.py`.
- Dev/agent: `development_agent/*`. Réseau/IT: `web_detect.py`, scan SNMP/ARP/DHCP/DNS/WOL/RDP.

### Modèles DB (`app/models`, 21 fichiers) + Alembic (113)
- Domaines: users/RBAC/AD/audit/modules, buildings/equipment, housing, maintenance(+AI conversations/messages), intendance, it_asset, volunteer/administrative, agenda, sport (agrégat large: activités/analyses/Garmin/publications/CM/story drafts/tokens Meta), meta_analytics, domotique/surveillance, photos, notifications, development, todo.
- `db/session.py`: engine async `mysql+asyncmy`, `create_all()` au startup + Alembic présent (double voie schéma).

### Intégrations externes
Meta/Instagram/Facebook (OAuth/Graph/publish/insights), Garmin, LLM (Groq/Gemini/OpenRouter/Ollama), OpenCode agent dev, web search (brave/duckduckgo/serper), stockage local/NAS, FFmpeg, caméras RTSP/MJPEG, Web Push VAPID, AD/LDAP/SSO Kerberos, SNMP/ARP/DHCP/DNS.

## 3. Frontend

### Entrée/shell
- `src/public/index.html`: SPA (`#app`), PWA metas, CSS ordonnés versionnés, scripts ES modules (`api.js`, `stores/auth.js`, `router/router.js`, bootstrap `app-erp.js`).
- `src/public/js/app-erp.js`: bootstrap SW, `AppShell`, routes explicites + garde auth/module/permission, préchargement pages, redirection `/`.
- `src/public/sw.js`: cache statique `forgeai-static-v63`, stale-while-revalidate pour `/css|/js|/icons` seulement (pas API/HTML), push + notification click.

### Router/stores/services
- `router/router.js`: SPA history, params, guards `beforeEach`, 404/403/error, `createAuthGuard`.
- Stores: `auth.js`, `modules.js`, `publisherStore.js`.
- Services: `api.js` (`ApiClient`/`ApiError`) + 16 wrappers domaine + `publisherDraftService.js`, `storyPublishPipeline.js`.

### Pages (60) par domaine
- Auth/compte: Login, Register, Profile, UserSettings.
- Dashboard: Dashboard.
- Admin: Administration, Users, Groups, Roles, Permissions, Audit, Modules, ActiveDirectory, SmtpSettings, AiSettings, AdministrativePrograms.
- Bâtiments/équipements: Buildings, BuildingRefs, Equipment, EquipmentRefs.
- Maintenance: MaintenanceRequests/WorkOrders/Preventive/Providers/Contracts/Refs/Calendar.
- Hébergement/intendance: Housing, HousingPlanning, HousingList, HousingOccupants, HousingCleaning, HousingEmailTemplates, HousingImport, CleaningVolunteers, IntendanceDashboard, IntendanceExpenses.
- Agenda: Agenda, AgendaSettings, AgendaSynthesis, AgendaImport.
- Sport: SportDashboard, SportActivities, SportGoals, SportGarmin, SportHealth.
- Domotique/surveillance: Domotique, DomotiqueConfig, Surveillance.
- Photos/souvenirs: Photos, Souvenirs.
- IT: ITAsset.
- Community/Social: CommunityManager, CommunityManagerCalendar, CommunityManagerStudio, CommunityPublisher, StoryStudio, AnalyticsIntelligence.
- IA/dev/autres: AIAssistant, AiSettings, Development (via routes? à confirmer), Volunteer/AdministrativePrograms pages, ModulePlaceholder + routes génériques placeholder.

### Composants (21)
Shell/layout: `AppShell`, `Sidebar`, `MobileSidebar`, `Header`, `MainContent`, `NavItem`, `NotificationBell`.
UI réutilisable: `Table`, `ConfirmDialog` (+ User*/Group* spécialisés).
Publisher: `PublisherCaptionEditor`, `PublisherMediaPicker`, `PublisherMinimalComposer`, `PublisherMusicStep`, `PublisherPreview`.

### CSS (9 fichiers)
`design-tokens.css`, `erp-layout.css`, `app.css` (volumineux transverse), `forgeai-ui.css`, `photos.css`, `publisher.css`, `intendance.css`, `it-asset.css`, `story-editor.css`.

## 4. Tests / qualité / outillage
- Backend pytest configuré (`pyproject.toml`), 71 fichiers tests; couverture forte sur auth/rbac/photos/sport/studio/CM/meta/IT/maintenance/agenda/domotique/notifications/IA.
- Frontend: 24 tests `tests/frontend` mais `npm test` placeholder; pas de CI `.github`.
- Lint/type: Ruff+MyPy configurés, pas de pipeline CI détecté.
- Build: `build.js` (esbuild) ; Dockerfiles/compose/deploy scripts présents.

## 5. Écarts de cartographie restants (à compléter en phase 2)
- Inventaire endpoint-par-endpoint exhaustif (méthode/params/schéma) non généré.
- Matrice permissions par route/page non consolidée.
- Mesures perf réelles (temps API, bundle, requêtes SQL) non exécutées.
- Vérification responsive réelle PC/tablette/iPhone par captures non exécutée sur tous écrans.
- Liste des fonctionnalités obsolètes à confirmer par usage métier/propriétaire.