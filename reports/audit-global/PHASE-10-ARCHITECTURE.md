# Phase 10 — Architecture (analyse)

## Sources lues
- `docker-compose.yml`, `docker-compose.override.yml`, `Dockerfile`
- `app/core/config.py`, `app/main.py`, `app/db/session.py`, `app/api/auth.py`, `app/services/auth.py`, `app/services/rbac.py`, `app/api/photos.py`

## Architecture observée
- App FastAPI + frontend SPA statique (catch-all HTML). DB MySQL 8.4 async SQLAlchemy.
- Démarrage: init_db/create_all + seed RBAC + sync modules + tâches background.
- Auth locale/AD; RBAC rôles/groupes/permissions.

## Isolation recette appliquée
- `docker-compose.recette.yml` dédié (lancé avec `-f`, sans override). Projet `forgeai-recette`.
- Conteneurs/volumes dédiés, app 127.0.0.1:8001, DB non exposée.
- Pas de NAS/SSH/opencode/home/repo/data réel. Config externe désactivée/vide.

## LOT 2 — Photos (conclusion)
- API photos protégée (401/403). Seul endpoint sur public_router: `GET /photos/{id}/file` avec contrôle meta_token OU auth+`photos.view`.
- Faux positif initial dû au SPA catch-all sur `/photos/?...` (HTML 200, pas données API).
