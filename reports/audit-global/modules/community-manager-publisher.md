# Module Community Manager / Publisher

## Rôle
- Pilotage éditorial social media: stratégie, génération calendrier, suggestions, studio de publication, publication Instagram/Facebook.
- Orchestration des brouillons story/post, prévisualisation, planification et suivi jobs de publication.

## Routes/API principales
- `app/api/community_manager.py` (prefix `/community-manager`):
  - Stratégie: `POST/GET/PUT /community-manager/strategy`
  - Calendrier/suggestions: `POST /generate-calendar`, `GET /calendar`, `PATCH/DELETE /calendar/{entry_id}`, `POST /calendar/{entry_id}/regenerate-hashtags`, `GET /calendar/month|week`, `POST /suggestions/generate`, `POST /suggestions/{entry_id}/accept|refuse|reschedule`
  - Studio publication: `POST /studio/from-calendar`, `POST/GET/PATCH/DELETE /studio/draft*`, génération texte/variantes, preview/prepare/validate/schedule, publish IG/FB/both, publish-job status
  - Média/musique: recherche musique IG/locale, audio-match/proposals, suggested-photos, editorial-brief, companion-video, montage analyze/plan/render
  - Story studio: CRUD draft story, audio proposals, update slide, render slide/jobs/cancel, validate/publish/preview/delete
- `app/api/sport_publications.py` est aussi monté (publication sport/publications) et complète la chaîne publication.

## Services / composants clés
- Backend: `app/services/community_manager/` (`service.py`, `pipeline.py`, `studio.py`, `story_music.py`, `audio*.py`, `hashtags.py`, `prompts.py`, `ig_music.py`, `suggestions.py`), `app/services/story_orchestrator.py`, `app/services/studio_render.py`, `app/services/sport_publications.py`, `app/services/sport_instagram.py`, `app/services/sport_instagram_publish.py`, `app/services/sport_media_publish.py`.
- Meta/analytics: `app/services/meta_analytics/*` (collector, clients IG/FB, report, scheduler).
- Frontend: `src/public/js/pages/CommunityManagerPage.js`, `CommunityManagerCalendarPage.js`, `CommunityManagerStudioPage.js`, `CommunityPublisherPage.js`, `StoryStudioPage.js`.

## Dépendances
- Auth/RBAC (`community_manager_*`, `sport_publish`).
- Modules/config Meta (tokens/app id) et stockage média.
- Sport/activités/photos pour suggestions et médias.
- Providers IA (génération texte/hashtags/brief).

## Problèmes / risques / dettes
- **Monolithe fonctionnel**: un seul routeur très large (calendrier, studio, story, montage, musique) -> complexité élevée.
- **Dépendances externes multiples** (Meta/IG/FB, stockage, IA, ffmpeg/rendu) => nombreux points de panne.
- **Gestion secrets/tokens Meta** sensible (stockage/chiffrement/config) ; erreurs de config visibles dans tests dédiés.
- **Asynchronisme/jobs** (publish job, render jobs) : nécessite observabilité et reprise sur erreur.
- **Duplication de logique** entre studio post, story studio et sport publications.

## Recommandations concrètes
1. Découper l'API en sous-routeurs (strategy/calendar/studio/story/publish).
2. Standardiser un modèle de job (statut, erreurs, retries, logs) pour render/publish.
3. Ajouter tableaux de bord d'échec publication/rendu et alerting.
4. Renforcer tests contractuels sur intégrations Meta (mocks API) et idempotence publication.

## Priorité
- **P1** (module visible business, intégrations externes critiques).

## Tests existants / manquants
- Existants: `tests/community_manager/*` (audio_selection, community_manager, lot0/lot1, studio_* , story_orchestrator_drafts, v3_publish), `tests/test_meta_*`, `tests/test_publish_job_status.py`, `tests/test_story_*`, `tests/test_sport_publications.py`.
- Manquants: tests de charge/render concurrent, tests d'idempotence publish-both complet (échec partiel IG/FB), tests permissions fines par endpoint.
