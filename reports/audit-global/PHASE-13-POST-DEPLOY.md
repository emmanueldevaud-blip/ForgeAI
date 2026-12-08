# Phase 13 — Recette post-déploiement (production)

Date: 2026-12-08  
Cible: `forgeai-vps` `/var/www/forgeai` (master) — https://forgeai.design-ede.fr  
Mode: **lecture seule** (aucune modif code/DB, aucune migration, aucun restart, aucun nettoyage Docker, aucune publication Meta)

## Contexte déploiement
- Déployé sur autorisation explicite ("DEPLOY VPS OK" + backup/espace confirmés par l'utilisateur).
- `git pull --ff-only origin master`: `f1803ea2` -> `785fcda`.
- Commits: `a61bb3f`, `ef294b3`, `23dd613`, `785fcda`.
- Alembic (lecture seule): `current = head = 20261122_0001` (aucune migration en attente/appliquée).
- `docker compose up -d --build` exécuté; app recréée.

## 1. Conteneurs / santé
- `forgeai-app` (forgeai-app:latest) : Up (depuis redémarrage), port `0.0.0.0:8000->8000/tcp`.
- `forgeai-mysql` (mysql:8.4) : Up 2 weeks (healthy), port 3306.
- Healthcheck Docker app: aucun (`no-healthcheck` configuré). MySQL: `healthy`.
- `GET /health` => `200 {"status":"ok","version":"1.0.0"}`.
- `GET /` => `200`.

## 2. Endpoints (smoke HTTP, sans auth / sans mutation)
| Endpoint testé | HTTP | Observation |
|---|---:|---|
| `/health` | 200 | OK |
| `/` | 200 | SPA |
| `/photos?page=1&page_size=1` | 401 | API réelle, protection auth OK |
| `/maintenance/dashboard` | 401 | API réelle, protection auth OK (`{"detail":"Non authentifié"}`) |
| `/api/v1/auth/me` | 200 | Réponse SPA HTML (catch-all, faux positif chemin) |
| `/api/v1/housing` | 200 | Réponse SPA HTML (catch-all) |
| `/api/v1/maintenance/dashboard` | 200 | Réponse SPA HTML (catch-all) |
| `/api/v1/intendance/dashboard` | 200 | Réponse SPA HTML (catch-all) |
| `/api/v1/community-manager/publications` | 200 | Réponse SPA HTML (catch-all) |
| `/housing` | 200 | Réponse SPA HTML (catch-all) |
| `/intendance/dashboard` | 200 | Réponse SPA HTML (catch-all) |
| `/community-manager/publications` | 200 | Réponse SPA HTML (catch-all) |

Conclusion endpoints: **aucun 500 observé**. Les 200 sur chemins `/api/v1/*`/pages sont des faux positifs SPA catch-all (déjà connu), pas une preuve fonctionnelle métier. Les endpoints API réels testés sans auth renvoient 401 JSON comme attendu.

## 3. Logs depuis redémarrage
- Erreurs observées: uniquement `AttributeError` dans `community_manager/pipeline.py` (voir section 4).
- Pas d'autre traceback/erreur 500 observé dans les logs post-redémarrage.
- Requêtes de vérification présentes en 200/401 attendus.

## 4. Erreur investiguée
**Erreur:** `AttributeError: 'SportPublication' object has no attribute 'carousel_media_ids'`  
**Fichier:** `/app/app/services/community_manager/pipeline.py`  
**Trace:**
- `refresh_after_activity_update()` ligne ~195: `reasons = checklist(pub)`
- `checklist()` ligne 54: `has_media = bool(pub.photo_id) or bool(pub.carousel_media_ids) or bool(pub.slide_photo_ids)`
- aussi références lignes 143/156 à `carousel_media_ids`/`slide_photo_ids`

**Occurrences observées (fenêtre ~15 min post-restart):** 3 traces, activités `1400` et `1399`.
- `[CM-PIPELINE] refresh_after_activity_update failed for activity 1400`
- `[CM-PIPELINE] refresh_after_activity_update failed for activity 1399` (x2)

**Origine (code/DB):**
- `app/models/sport.py` définit `SportPublication` (ligne ~327) avec `photo_id` mais **aucun attribut** `carousel_media_ids` ni `slide_photo_ids`.
- Aucune migration Alembic ne contient `carousel_media_ids`/`slide_photo_ids` (recherche locale sur `alembic/versions/*.py`).
- Le code pipeline référence ces attributs (préexistant, **non modifié par les 4 commits déployés**).
- Conclusion: **mismatch code pipeline / modèle (et probablement schéma)** préexistant. Pas une régression introduite par ce déploiement.

**Impact:**
- Exception capturée par `try/except` + `logger.exception` => **pas de crash** de l'app/process.
- Le refresh automatique post-activité (`refresh_after_activity_update`) échoue pour les publications concernées avant commit; l'état calculé/`ready` n'est pas mis à jour pour ce passage.
- Impact limité aux activités/publications passant par ce chemin (observé sur 1399/1400). Pas d'erreur 500 HTTP observée.

## 5. Disque / volumes / images
- Disque: `/dev/sda1 72G 65G used 7.6G avail 90%` (toujours tendu).
- Docker: Images 92 total / 3 actives / 4.363GB (3.093GB reclaimable 70%); Containers 3; Volumes locaux 2 actifs 14.56GB; Build cache 8.045MB.
- Volumes: `forgeai_mysql_data`, `forgeai_nas-photos`, `forgeai_nas-musiques`, `uptime-kuma`.
- Aucun nettoyage effectué.

## 6. Régressions / risques
- **R1 (préexistant, moyen):** pipeline CM échoue sur `carousel_media_ids`/`slide_photo_ids` manquants -> refresh auto Garmin peut ne pas aboutir pour certaines publications.
- **R2 (infra):** disque à 90% / 7.6G libres (amélioré vs 95% mais encore limite).
- **R3 (monitoring):** faux positifs 200 SPA sur `/api/v1/*` à corriger côté monitoring/chemins.

## 7. Actions recommandées (hors périmètre, non exécutées)
- Corriger le mismatch pipeline/modèle (`carousel_media_ids`/`slide_photo_ids`) : soit ajouter attributs/modèle+migration, soit adapter pipeline aux champs réels. (modif code/DB -> autorisation requise).
- Surveiller logs CM pour volume d'occurrences.
- Prévoir nettoyage contrôlé Docker/images seulement avec autorisation (espace disque).

## Décision finale
**GO fonctionnel (avec réserve connue)**.
- Déploiement sain: conteneurs up, MySQL healthy, `/health` 200, aucun 500 observé, aucun crash.
- Réserve: erreur CM pipeline préexistante (`carousel_media_ids`) récurrente sur certaines activités (1399/1400), capturée mais à corriger; disque encore tendu (90%).
