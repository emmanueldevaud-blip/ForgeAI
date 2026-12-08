# Module Studio / Garmin / Montage

## Rôle
- Studio de création média (story studio, rendus) et montage vidéo.
- Intégration Garmin (connexion, sync activités) pour alimenter le contenu sport/studio.

## Routes/API principales
- Garmin (dans `app/api/sport.py`, prefix `/sport`): `GET /sport/garmin`, `POST /sport/garmin/connect`, `POST /sport/garmin/sync`, `DELETE /sport/garmin`.
- Studio/montage (dans `app/api/community_manager.py`): 
  - Story: `/community-manager/story-studio/draft*` (create/list/get/update/render/validate/publish/preview/delete), render jobs.
  - Montage: `GET /studio/draft/{publication_id}/montage`, `POST /studio/draft/{publication_id}/montage/analyze`, `PUT /studio/draft/{publication_id}/montage`, `POST /studio/draft/{publication_id}/montage/render`.
  - Médias associés: suggested-photos, companion-video, music/audio proposals.
- Rendu photo/studio jobs: `app/api/photos.py` expose `POST /photos/jobs/studio-render`, `GET /photos/jobs/{job_id}` etc.

## Services / composants clés
- Backend montage/vidéo: `app/services/video_montage/` (`service.py`, `analyzer.py`, `planner.py`, `renderer_ffmpeg.py`, `narrative.py`, `presets.py`, `segmentation.py`, `color.py`, `parallax.py`).
- Rendu story/studio: `app/services/studio_render.py`, `app/services/story_orchestrator.py`.
- Garmin/sport: `app/services/garmin.py`, `app/services/sport.py`, `app/services/sport_agent/tools/garmin.py`.
- Frontend: `src/public/js/pages/StoryStudioPage.js`, `src/public/js/pages/SportGarminPage.js`, parties studio de `CommunityManagerStudioPage.js`.

## Dépendances
- Auth/RBAC (`community_manager_*`, `sport_view/manage`).
- Dépendances binaires/média: FFmpeg, stockage fichiers, assets/images.
- Garmin Connect (credentials/API externe) pour sync.
- Données sport/activités/photos.

## Problèmes / risques / dettes
- **Périmètre éclaté** entre `sport`, `community_manager`, `photos` et `video_montage` (pas un module unique côté API).
- **Traitements lourds** (rendu vidéo/FFmpeg, analyse) : risque timeout, consommation CPU/disque, besoin de jobs robustes.
- **Garmin**: gestion credentials/sync externe fragile (changements API, auth, rate-limit).
- **Montage/story**: forte complexité d'état (draft/slide/render job) et couplage au stockage.

## Recommandations concrètes
1. Définir un "media pipeline" commun (jobs, statuts, stockage, nettoyage fichiers temporaires).
2. Ajouter quotas/limites (taille, durée, concurrence rendu) et monitoring des jobs.
3. Isoler les erreurs Garmin (retry/backoff, statut clair de dernière sync).
4. Tests d'intégration FFmpeg en CI optionnelle + fixtures média petites.

## Priorité
- **P2** (fonctionnalité avancée, coûteuse techniquement).

## Tests existants / manquants
- Existants: `tests/test_studio_render.py`, `tests/test_studio_design.py`, `tests/test_studio_story_flow.py`, `tests/test_studio_caption_sync.py`, `tests/test_studio_ig_music.py`, `tests/test_story_orchestrator_drafts.py`, `tests/test_sport_garmin.py`, `tests/test_sport_api.py` (partiel).
- Manquants: tests end-to-end montage (`video_montage`), tests de reprise/échec rendu FFmpeg, tests robustesse sync Garmin (erreurs réseau/auth).
