# Phase 12 — Audit pré-déploiement VPS (lecture seule)

Date: 2026-12-08  
Cible: `forgeai-vps` (`vps-7e13a64a.vps.ovh.net`, ubuntu) `/var/www/forgeai` — https://forgeai.design-ede.fr  
Mode: **lecture seule** (aucun pull/fetch modifiant refs, aucune modif, aucune migration, aucun restart/build, aucun secret affiché)

## 1. État Git du VPS (réel)
- Branche: `master`
- HEAD: `f1803ea287435185182bac08295f2da18b623196` (`fix(publisher): auto-select reel format when montage video is ready`)
- Remote: `origin git@github.com:emmanueldevaud-blip/forgeai.git` (fetch/push)
- `git status --short`: `?? .env.backup-before-meta` uniquement (connu, non suivi)
- Refs locales: `master` = `origin/master` local = `f1803ea2` (pas de fetch effectué)
- Conclusion: working tree propre côté code suivi; **fast-forward possible** vers les 4 commits.

## 2. Commits attendus vs VPS
- Attendus sur GitHub (push confirmé): `a61bb3f`, `ef294b3`, `23dd613`, `785fcda` (HEAD origin/master réel = 785fcda)
- VPS HEAD: `f1803ea2` (juste avant les 4 commits)
- Écart: **4 commits en retard**, fast-forward attendu. Aucune divergence locale constatée.

## 3. Migrations Alembic (lecture seule)
- `alembic heads` (code conteneur app): `20261122_0001 (head)`
- `alembic current` (DB): `20261122_0001 (head)`
- **Aucune migration en attente.**
- Les 4 commits ne contiennent aucun fichier `alembic/versions/*`.

## 4. Sauvegarde (état)
- DB MySQL volume: `forgeai_mysql_data` -> `/var/lib/docker/volumes/forgeai_mysql_data/_data`
- Taille volume MySQL: **~14G** (`du -sh /var/lib/mysql`).
- `/var/backups` existe (root). Pas de dossier backup dédié ubuntu constaté.
- **Disque: 72G total, 68G utilisé, 4.3G disponible (95%)** — risque majeur pour dump/rebuild.
- Docker: images reclaimable ~3.1GB (70%), build cache 8MB.
- Sauvegarde **non effectuée** (conforme mission). Possibilité de restauration **non testée**.

## 5. Docker / données persistantes
- Conteneurs UP:
  - `forgeai-app` (forgeai-app:latest, up 41h) `0.0.0.0:8000->8000/tcp`
  - `forgeai-mysql` (mysql:8.4, up 2 weeks, healthy) `3306:3306`
- Volumes: `forgeai_mysql_data` (données DB persistantes), `forgeai_nas-photos`, `forgeai_nas-musiques`, `uptime-kuma`.
- Override monte NAS photos/musiques (lecture seule) et `./data:/app/data`.
- Risque rebuild: images reconstruites, conteneur app remplacé; DB volume persistant conservé si pas de `down -v`. Risque espace disque (95%).

## 6. Compatibilité des 4 commits
- Fichiers: backend Housing/CM + UI Housing/Maintenance/Photos/Agenda/Story/CM + tests/docs ciblés. Pas de `pyproject.toml`/`package.json` modifié.
- Pas de migration DB. Pas de changement de dépendance.
- Risque: `app/core/background_tasks.py` devient un fichier suivi (nouveau). Sur VPS pas de trace locale; pull fast-forward OK.
- `docker-compose`/`.env` VPS non modifiés par commits.
- Régression: risque faible/moyen UI; mitigé par 193 tests ciblés passés localement.

## 7. Plan de déploiement (si autorisé)
1. **Sauvegarde DB vérifiée** (dump gzip cohérent hors conteneur, vérifier taille/retour, espace suffisant). Compte tenu du disque à 95%, libérer espace ou choisir destination externe avant.
2. Sauvegarder état Git VPS (`git rev-parse HEAD`, `git status`) + copie configs (`.env`, compose, override) hors Git.
3. Vérifier HEAD = `f1803ea2`.
4. `git pull --ff-only origin master` (fast-forward uniquement).
5. Vérifier `alembic current/heads` (lecture seule) = identiques; n'appliquer migration que sur autorisation explicite séparée (aucune attendue).
6. `docker compose up -d --build` (contrôlé).
7. Vérifier conteneurs Up/healthy.
8. Tester `/health`.
9. Smoke tests: Housing (login/dashboard/création logement non-régression commit), Maintenance, Intendance, Photos, CM.
10. Rollback prêt.

## 8. Plan de rollback
- **Code**: revenir à `f1803ea2` (autorisation requise) puis rebuild. Les 4 commits sont sans migration.
- **DB**: restauration dump uniquement si migration/altération DB. Non attendu ici.
- **Données**: ne pas utiliser `docker compose down -v`.

## 9. Risques / blocages
- **R1 (important): disque VPS à 95% (4.3G libres), DB 14G** — backup dump et build Docker risqués.
- **R2:** procédure de sauvegarde/restauration non testée.
- **R3:** `app/core/http_setup.py`/composants partagés non suivis localement non livrés (normal) mais vérifier qu'aucun dépendant côté VPS n'est attendu (non détecté).
- **R4:** build Docker peut échouer par manque d'espace.

## 10. Autorisations nécessaires
- Autorisation pour libérer espace disque / définir emplacement de sauvegarde.
- Autorisation explicite de déploiement.
- Autorisation explicite séparée pour toute migration DB (si jamais détectée).

## Décision finale
**GO SOUS CONDITIONS** — prêt côté code (fast-forward propre, pas de migration en attente, 4 commits compatibles), mais **ne pas déployer avant**: (1) stratégie de sauvegarde DB compatible avec seulement 4.3G libres, (2) espace disque sécurisé pour build Docker, (3) confirmation explicite de déploiement.
