# Audit contrats API / routes à risque

Périmètre (lecture seule, `D:\ForgeAI`, branche `master`) :
- Backend : `app/main.py`, `app/api/community_manager.py`, `app/api/sport_publications.py`, `app/api/sport.py`, `app/core/background_tasks.py`, `app/services/community_manager/studio.py`
- Frontend : `src/public/js/services/sportApi.js`, usages `src/public/js/pages/CommunityPublisherPage.js` (montage), navigation `DashboardPage.js`/`AppShell.js`
- Méthode : inspection statique (routes, dépendances, payloads, appels front). Aucun test exécuté.

## 1) Cartographie des montages de routes (overlaps)

| Point de montage | Source | Préfixe / dépendances | Preuve |
|---|---|---|---|
| API CM principale | `app.include_router(community_manager.router)` | préfixe `/community-manager`, dépendance module `require_module_enabled("community_manager")` | `app/main.py:153`; `app/api/community_manager.py:147-152` |
| API Sport publications (legacy/Instagram SUAT) | `app.include_router(sport_publications.router)` | préfixe `/sport/publications`, dépendance module `require_module_enabled("sport")` | `app/main.py:144`; `app/api/sport_publications.py:35-39` |
| Callback OAuth public Meta | `app.include_router(sport_publications.public_router)` | préfixe `/sport/publications` (pas d'auth session, state CSRF) | `app/main.py:145`; `app/api/sport_publications.py:43-46`, `378-456` |
| Pont "sport -> CM" (même préfixe que sport_publications) | `app.include_router(community_manager.sport_router)` | préfixe `/sport/publications`, **aucune dépendance module** au niveau router | `app/main.py:154`; `app/api/community_manager.py:1868-1873` |
| API Sport (Garmin/activités/analyses) | `app.include_router(sport.router)` | préfixe `/sport` | `app/main.py:143`; `app/api/sport.py:39-43` |

Constat overlap : **2 routeurs différents montés sur le même préfixe `/sport/publications`** (`sport_publications.router` + `community_manager.sport_router`). Aucune collision méthode+chemin observée aujourd'hui, mais ownership/auth/module checks divergents (voir risques).

## 2) Endpoints et contrats critiques

### 2.1 CM / Studio / Publisher (`/community-manager`, `community_manager.router`)

- Stratégie : `POST/GET/PUT /community-manager/strategy` (schémas `CommunityManagerStrategy*`). `app/api/community_manager.py:215,228,239`.
- Calendrier : `POST /community-manager/generate-calendar` (`CalendarGenerateRequest`), `GET /community-manager/calendar`, `PATCH /community-manager/calendar/{entry_id}`, `POST /community-manager/calendar/{entry_id}/regenerate-hashtags`, `DELETE /community-manager/calendar/{entry_id}`. `257,272,280,293,305`.
- Calendrier vues/suggestions : `GET /calendar/month?year&month`, `GET /calendar/week?monday`, `POST /suggestions/generate`, `POST /suggestions/{entry_id}/accept|refuse|reschedule?new_date=`. `2023,2153,2284,2292,2310,2328`.
- Studio brouillon : `POST /studio/from-calendar` (body `PublicationGenerateFromCalendarRequest`), `POST /studio/draft`, `GET/PATCH/DELETE /studio/draft/{publication_id}`. `324,346,358,380,398`.
- Studio édition/IA : `POST /studio/draft/{id}/variants`, `POST /studio/draft/{id}/generate-text`, `GET /studio/draft/{id}/suggested-photos`, `GET /studio/activity/{activity_id}/suggested-photos`, `GET /studio/draft/{id}/editorial-brief`, lock titre/contenu/photo (`PATCH .../lock/*?locked=`). `612,976,715,728,745,928,944,960`.
- Prévisualisation/validation : `POST /studio/draft/{id}/preview` (`PublicationPreviewRequest`), `POST /studio/draft/{id}/validate` (`PublicationValidateRequest`) -> `PublicationValidateResponse` (status + `validated_at`). `701,661`.
- Planification : `POST /studio/draft/{id}/schedule?scheduled_at=<datetime>` (query obligatoire). Service impose brouillon `validated`; pose `scheduled_at` et conserve status `validated`. `app/api/community_manager.py:681-699`; `app/services/community_manager/studio.py:1633-1658`.
- Publication (asynchrone, job queue) : `POST /studio/draft/{id}/publish` / `publish-facebook` / `publish-both` (`PublicationPublishRequest`) -> `PublicationPublishResponse` (`status="queued"`, `job_id`). Idempotence active : réutilise un `PhotoJob` `community_publish` `pending/running` pour le même `publication_id` + même cible (`target` instagram/facebook/both). `1002-1060,1125-1174,1176-1230`.
- Suivi job : `GET /studio/publish-job/{job_id}` (autorisé si payload.user_id == user courant). `1055-1123`.
- Montage (studio vidéo compagnon) : `GET/PUT /studio/draft/{id}/montage`, `POST /studio/draft/{id}/montage/analyze`, `POST /studio/draft/{id}/montage/render?force=` (met `montage.status=rendering`, `companion_video_status=pending`, enfile job `studio_render` kind `cinematic_montage`). `780-835,871-892,892-927`.
- Média compagnon : `GET /studio/draft/{id}/companion-video` (FileResponse mp4, seulement si `companion_video_status=="ready"` et fichier présent). `757-779`.
- Story Studio : `POST/GET/PATCH/DELETE /story-studio/draft...`, rendu slide `POST /story-studio/draft/{id}/render-slide/{slide_index}`, jobs rendu `GET .../render-jobs`, validate `POST .../validate` (sans body), publish `POST .../publish` (`StoryDraftPublishRequest`: `confirm`, `platforms` instagram/facebook/both). `1232,1265,1283,1517,1549,1575,1629,1696,1721,1818`.

### 2.2 Ponts `/sport/publications` exposés par CM (`community_manager.sport_router`, même préfixe)

- `GET /sport/publications/community-strategy?athlete_id=` (permission `sport.publications.read`, vérifie ownership athlète). `1876-1902`.
- `POST /sport/publications/community-generate?count=` (Query, défaut 5). `1905-1923`.
- `GET /sport/publications/community-calendar?athlete_id=`. `1925-1942`.
- `POST /sport/publications/studio/from-calendar` (body `PublicationGenerateFromCalendarRequest`). `1953-1980`.
- Particularité : router **sans** `require_module_enabled("community_manager")` ni `("sport")` (contrairement aux 2 autres routeurs du même préfixe). `1871-1873`.

### 2.3 Sport publications legacy / Meta (`/sport/publications`, `sport_publications.router`)

- Réglages/styles/liste : `GET /styles`, `GET/PUT /settings`, `GET /` (liste paginée, filtre `status`), `GET /activities?limit=`. `63,70,77,85,105`.
- CRUD/génération : `GET /activity/{activity_id}`, `POST /activity/{activity_id}/generate` (`SportPublicationGenerateRequest`), `GET/PATCH/DELETE /{publication_id}`. `114,127,152,167,353`.
- Workflow publication legacy : `POST /{publication_id}/validate`, `POST /{publication_id}/share`, `POST /{publication_id}/card` (génération carte). `179,193,204`.
- Meta/Instagram : `GET /meta/auth`, `GET /meta/preflight`, `GET /meta/status`, `DELETE /meta`, `GET /meta/callback` (public_router). Permissions settings_view/update pour auth/status/preflight/disconnect. `220,231,332,342,378`.
- Notifications : `POST /notifications/run` (background task). `364-372`.

### 2.4 Garmin / Sport (`/sport`)

- Connexion/sync Garmin : `GET /sport/garmin`, `POST /sport/garmin/connect` (`GarminConnectRequest`, 409 si MFA requis), `POST /sport/garmin/sync?full_history=`, `DELETE /sport/garmin`. `app/api/sport.py:305,314,330,363`.
- Contrat critique sync : réponse `GarminSyncResponse`; en cas de succès avec imports > 0, planifie tâches de fond post-sync (`schedule_post_sync_events`, `schedule_publication_notifications`) et commit côté service. `330-361`.
- Notifications push/VAPID : `GET/POST/PUT /sport/notifications/config` + `/generate`. `377-416`.

## 3) Incohérences frontend / backend (preuves)

| Flux | Frontend | Backend | Constat |
|---|---|---|---|
| Génération sujets via pont sport | `generateCommunityTopics(count)` envoie `POST /sport/publications/community-generate` avec body `{count}` (`sportApi.post('/publications/community-generate', { count })`). `src/public/js/services/sportApi.js:190-193` | Backend lit `count: int = Query(5, ge=1, le=20)` (query param), pas de body. `app/api/community_manager.py:1905-1912` | **Incohérence contrat** : le count envoyé en JSON est ignoré; la valeur effective reste le défaut query (5). |
| Planification studio | `scheduleStudioDraft()` appelle `POST /community-manager/studio/draft/{id}/schedule?scheduled_at=...`. `sportApi.js:269-274` | Endpoint actif; planifie réellement (`schedule_publication`, `scheduled_at` persisté). `community_manager.py:681-699`, `studio.py:1633-1658` | Contrat d'appel OK, mais sémantique produit ambiguë (voir risque P1). |
| Validation Story | `validateStoryDraft()` envoie `POST /community-manager/story-studio/draft/{id}/validate` body `{status:'awaiting_validation'}`. `sportApi.js:456-458` | Backend `validate_story_draft` n'accepte aucun body, fixe lui-même `draft.status='awaiting_validation'`. `community_manager.py:1696-1720` | Incohérence mineure (body ignoré). |
| Double surface "studio from calendar" | Front n'utilise que `/community-manager/studio/from-calendar` (`sportApi.js:234-236`). | Backend expose aussi `/sport/publications/studio/from-calendar` (pont sport_router). `community_manager.py:1953-1980` | Surface dupliquée / maintenance. |
| Deux systèmes publication | Front utilise legacy `/sport/publications/*` (`list/generate/validate/share/card/meta`) et aussi CM Studio `/community-manager/studio/*`. `sportApi.js:63-188,234-418` | Backend a 2 modèles de workflow distincts (sport_publications legacy share/validate/card/meta vs CM studio validate/schedule/publish jobs). `sport_publications.py:85-218`, `community_manager.py:661-1230` | Risque de confusion métier/états (deux "validate" différents, pas le même cycle). |

## 4) Risques (P0-P2) avec preuves

### P0
- **Aucun P0 de collision HTTP active observé** sur le même préfixe (pas de même méthode+chemin dupliqué entre `sport_publications.router` et `community_manager.sport_router`). Risque surtout P1/P2 de dérive.

### P1
1. **Planification ambiguë / contrat trompeur (schedule).**
   - L'API déclare `SCHEDULING_DISABLED_MESSAGE` ("La programmation ... est désactivée...") mais ne l'utilise jamais; l'endpoint `/studio/draft/{id}/schedule` planifie réellement. `community_manager.py:137-144,681-699`.
   - Le service pose `scheduled_at` et garde le statut `validated` (pas `scheduled`). `studio.py:1633-1658`.
   - Le worker `_cm_publish_loop` consomme `status in [validated, scheduled]` avec `scheduled_at` échu et enfile un job `community_publish`. `background_tasks.py:29-93`, démarré dans `main.py:114,145`.
   - Impact : incohérence produit/contrat (UI/doc peuvent croire scheduling absent), états multiples (`validated+scheduled_at` vs `scheduled`) à gérer côté clients.

2. **Idempotence publication Story incomplète (double enqueue possible).**
   - `POST /story-studio/draft/{id}/publish` boucle sur chaque slide/plateforme et enfile un job `community_publish` sans vérifier de job actif existant ni marquer le draft en cours de publication atomiquement avant enqueue. `community_manager.py:1721-1805`.
   - À l'inverse, les publish CM (instagram/facebook/both) dédupliquent sur job `pending/running` même `publication_id`+cible. `community_manager.py:1024-1044,1147-1168,1198-1219`.
   - Impact : double-clic/retry réseau peut créer des publications doublons côté Meta.

3. **Contrôles module/auth non homogènes sur le préfixe partagé `/sport/publications`.**
   - `sport_publications.router` exige `require_module_enabled("sport")`. `sport_publications.py:35-39`.
   - `community_manager.sport_router` (même préfixe) n'a aucune dépendance module, seulement permissions par endpoint. `community_manager.py:1871-1890`.
   - `community_manager.router` exige `require_module_enabled("community_manager")`. `community_manager.py:147-152`.
   - Impact : comportement d'accès incohérent selon route (module désactivé mais ponts encore évalués par permission), surface difficile à raisonner.

### P2
1. **Mélange de contrats "count" query/body sur pont sport.** Front envoie body `{count}` ; backend attend query `count`. `sportApi.js:190-193`; `community_manager.py:1905-1912`. Impact : paramètre silencieusement ignoré.

2. **Validation Story: contrat relâché.** Front envoie `{status:'awaiting_validation'}` alors que backend ignore le body. `sportApi.js:456-458`; `community_manager.py:1696-1720`. Impact faible (bruit contrat / dette).

3. **Duplication de surface "from-calendar".** Deux endpoints équivalents (`/community-manager/studio/from-calendar` et `/sport/publications/studio/from-calendar`) avec auth/permission différentes (`community_manager.calendar_generate` vs `sport.publications.write`). `community_manager.py:324-345,1953-1980`. Impact : divergence future.

4. **Deux workflows "publication" coexistants (legacy vs CM Studio).** Legacy: `/sport/publications/{id}/validate|share|card` (état "shared/validated" legacy). CM Studio: validate/schedule/publish async jobs + publish-job + multi-plateforme. `sport_publications.py:179-218`; `community_manager.py:661-1230`. Impact : mapping d'état/UI potentiellement confus (mêmes notions, sémantiques différentes).

5. **Risque de double exécution publication (fenêtre check-then-enqueue).** La déduplication publish CM/studio se fait par lecture puis `enqueue_job` sans verrou transactionnel explicite; le worker CM fait aussi claim/status puis enqueue. `community_manager.py:1024-1045`; `background_tasks.py:60-93`. Impact : doublon rare en concurrence.

## 5) Points de vigilance contrats (factuel)

- Publication CM = **asynchrone** (`queued` + `job_id`), pas de publication Meta synchrone dans la requête. `community_manager.py:1002-1053`.
- Planification = `scheduled_at` requis en query; pas de garde "scheduling désactivé" malgré le message présent. `community_manager.py:137-144,681-699`.
- Story publish = exige `status == awaiting_validation` et slides exportées (`published_photo_id` présent pour chaque slide). `community_manager.py:1740-1764`.
- Montage render = force `companion_video_status=pending` et enfile job `studio_render`; pas de déduplication de job de rendu visible dans l'endpoint. `community_manager.py:892-927`.
- Garmin sync = peut déclencher effets de fond post-sync (événements/publications notifications) uniquement sur succès avec imports > 0. `sport.py:330-361`.


## Corrections appliquees (Lot A suite, local non commite)
- Corrige (frontend): `src/public/js/services/sportApi.js` `generateCommunityTopics()` envoie maintenant `count` en query (`/publications/community-generate?count=...`) au lieu d'un body JSON ignore par le backend.
- Corrige (frontend): `validateStoryDraft()` n'envoie plus de body inutile a `POST /community-manager/story-studio/draft/{id}/validate`.
- Corrige (backend): `app/api/community_manager.py` `publish_story_draft` ajoute une dedup basique des jobs `community_publish` Story `pending/running` pour le meme `draft_id` (retourne les jobs existants, `deduped: true`; evite double file sur double-clic).
- Corrige (backend): `render_montage` ajoute une dedup quand `force=false` et un job rendu `pending/running` existe deja (`deduped: true`).
- Nettoyage (backend): suppression de la constante legacy `SCHEDULING_DISABLED_MESSAGE` (A04 accepte; worker `_cm_publish_loop` actif). Commentaire aligne.

## Reste a traiter
- Idempotence/claim atomique plus robuste (DB/transaction) pour publication Story/CM en concurrence multi-instance.
- Clarifier contrat statut planification (`validated` + `scheduled_at` vs statut `scheduled`).
- Harmoniser protections module/perms sur le prefixe `/sport/publications` (router sport vs bridge CM).
- Migrer `CommunityPublisherPage.js` (fetch directs) vers service API mutualise.
