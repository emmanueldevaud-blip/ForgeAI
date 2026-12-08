# Tests — cartographie et écarts (vérifié)

Date: 2026-12-07  
Source: cartographie lecture seule (`tests/`, `package.json`, `pyproject.toml`, `build.js`, scripts/deploy/docker) + résultat sous-agent explore `ses_db0686064ffdpzyfGEIEBHxs5H`.

## 1. Backend (pytest)
- **71 fichiers** sous `tests/` (mesure) dont `64` tests racine + `8` sous `tests/community_manager/` + `conftest.py`.
- Config pytest: `pyproject.toml` (`asyncio_mode=auto`, `testpaths=["tests"]`, marker `integration`).
- `tests/conftest.py`: fixtures DB async (SQLite in-memory par défaut / MySQL via `TEST_DATABASE_URL`), seed RBAC, client ASGI, users admin/auth, désactivation rate-limit/opencode/web-detect/geocoding/jobs photo.

### Domaines couverts (noms de tests)
- Auth/RBAC/sécurité: `test_auth.py`, `test_admin_users.py`, `test_role_crud.py`, `test_rbac_effective_permissions.py`, `test_config_security.py`, `test_security_fixes.py`.
- AD: `test_ad_config*.py`, `test_ad_sync.py`.
- Admin/settings: `test_admin_ai_settings.py`, `test_admin_meta_settings.py`.
- Modules/navigation: `test_modules_management.py`, `test_navigation.py`.
- AI/gateway/provider: `test_ai_gateway.py`, `test_model_cascade.py`, `test_opencode_provider.py`.
- Agenda/bâtiments: `test_agenda.py`, `test_calendar_suggestions.py`, `test_buildings.py`.
- Domotique/surveillance: `test_domotique.py`, `test_surveillance.py`.
- IT asset: `test_it_asset*.py`.
- Maintenance: `test_maintenance_*.py`.
- Intendance: `test_intendance_*.py`.
- Notifications: `test_notifications.py`, `test_vapid_config.py`.
- Photos: `test_photos*.py`.
- Sport: `test_sport_*.py`.
- Studio/story/publish: `test_studio_*.py`, `test_story_*.py`, `test_publish_job_status.py`.
- Meta/IG/FB: `test_meta_*.py`, `test_facebook_page_token.py`, `test_instagram_*.py`, `test_ig_music.py`.
- Dev/lifecycle/intégration: `test_development_*.py`, `test_lifespan_shutdown.py`, `test_integration_mysql.py`.
- Community Manager: `tests/community_manager/*.py`.

## 2. Frontend
- **Aucun** `src/**/*.test.*`.
- `tests/frontend/` contient **24** fichiers (`.test.mjs`/`.test.js`) ciblant surtout éditeur/publisher/story/studio/lots.
- `package.json` script test: `"test": "echo \"Error: no test specified\" && exit 1"` (pas de runner frontend standard câblé).
- Scripts E2E manuels à la racine: `e2e_music_workflow.mjs`, `e2e_step_restore.mjs`.

## 3. Stack / outillage
- Python >=3.11; FastAPI, SQLAlchemy async, Alembic, Pydantic, JWT/passlib/bcrypt, httpx/aiohttp, Pillow/pillow-heif, slowapi, etc. (voir `pyproject.toml`).
- Dépendances test dans bloc runtime (`pytest`, `pytest-asyncio`, `pytest-cov`, `faker`) — à rationaliser.
- Ruff/MyPy configurés dans `pyproject.toml` (pas de scripts CI détectés).
- Frontend: `playwright` dep, `esbuild` devDep; build via `build.js` (`src/public/js/app-erp.js` -> `src/public/dist`).
- Déploiement: `docker-compose.yml/.override.yml`, `Dockerfile`, `deploy-forgeai.sh`, `start-forgeai.ps1`, `deploy/sync-vps-to-local.*`.

## 4. Écarts majeurs (à confirmer par audit code)
- Pas de test nommément associé visible pour API/domaines: `administrative`, `equipment`, `volunteer`, `housing`, `dashboard`, `audit` (et services correspondants).
- Couverture indirecte possible mais non nommée pour plusieurs services (`web_detect`, `surveillance_capture`, `coach_feed`, `sport_normalizer/personality/media_publish/instagram`, `notification`, `config_modules`, `dashboard_widgets`, etc.).
- Frontend source non testée en co-localisation; tests frontend non branchés npm; pas de CI visible (`.github/` absent).
- Pas de tests détectés pour scripts d’exploitation (`scripts/`, `deploy/`, `start-forgeai.ps1`, `deploy-forgeai.sh`) ni config Docker.

## 5. Risques qualité/perf/sécurité (niveau structure, à valider)
- `app/main.py` très centralisé (bootstrap + enregistrement modules + nombreuses boucles background + middleware SPA/rate-limit) => couplage/risque régression.
- Double mécanisme schéma: `create_all()` au démarrage + Alembic migrations => risque dérive.
- Rate-limit: config/exemptions à auditer (défaut config vs compose, exemptions codées en dur).
- `docker-compose.yml` monte `.ssh`, repo complet, config/caches home; `deploy/sync-vps-to-local.sh` contient identifiants DB en dur (risque sécurité/opsec).
- Nombreuses tâches asyncio périodiques (polling/scan réseau) => risque charge/fiabilité.
- Exceptions silencieuses dans boucles background (`pass/print`) => observabilité faible.

## 6. Statut
- Cartographie tests/stack: **complétée (baseline)**.
- Exécution des suites: **non lancée** à ce stade (audit en cours; exécution à planifier par lots avec résultats consignés).
