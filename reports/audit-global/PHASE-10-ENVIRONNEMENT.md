# Phase 10 — Environnement de recette

## Statut
- **Démarré et accessible** (local, isolé). `http://127.0.0.1:8001` health 200.

## LOT 1 — Contrôle (vérifié)
- Conteneurs UP: `forgeai-recette-app`, `forgeai-recette-db` (healthy).
- Volumes: uniquement `forgeai_recette_mysql_data`, `forgeai_recette_app_data` (+ bind mounts code/scripts/public/mysql-conf).
- DB: `forgeai_recette` (confirmé par `DATABASE_URL` masqué dans conteneur).
- Pas de NAS mount, pas de SSH/opencode/deploy-home, pas de `./data` réel.
- Config recette: `PHOTO_STORAGE_BACKEND=local`, `AD_ENABLED=false`, `AI_GATEWAY_ENABLED=false`, `WEB_SEARCH_ENABLED=false`, META/SMTP/AI vides. `PUBLIC_URL=http://127.0.0.1:8001`.
- Aucun secret réel affiché. Aucun volume supprimé/reconstruit.

## Smoke technique
- Login admin OK. AuthZ housing/maintenance OK (401/403/200).
- Photos API réelle protégée; faux positif SPA `/photos/?` identifié.

## LOT 5 — Services externes (partiel)
- Config env désactive AI/web search/AD/Meta vides. Pas d'appel Meta observé pendant smokes.
- Audit logs exhaustif non réalisé (à compléter: `docker logs` inspection ciblée).
- Tâches background démarrent au lifespan (selon code) mais sans clés externes; risque résiduel théorique à confirmer par logs.

## Commandes utiles
- Status: `docker compose -p forgeai-recette -f docker-compose.recette.yml ps`
- Logs: `docker compose -p forgeai-recette -f docker-compose.recette.yml logs --tail=200 app`
