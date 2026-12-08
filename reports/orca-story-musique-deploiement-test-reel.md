# Story Instagram avec musique — déploiement et test réel (29 nov. 2026)

## Périmètre

Autorisation explicite du propriétaire pour déployer sur le VPS puis tester la publication réelle.
Authentification via le terminal Orca déjà ouvert (`ubuntu@vps-7e13a64a`) : aucun mot de passe ni secret affiché, transmis ou persisté par l'agent.

## Déploiement

| Étape | Résultat |
| --- | --- |
| `git pull --ff-only origin master` | `14e1f03` → `cc42c2d` (1920-... musique Story), puis `2286294` (hotfix stockage) |
| `alembic upgrade head` | OK (aucune migration nouvelle) |
| `docker compose up -d --build` | `forgeai-app` et `forgeai-mysql` Up (healthy) |
| `GET /health` | `{"status":"ok","version":"1.0.0"}` |
| HEAD production | `2286294294790f6b781ad3655a86c5d31c83b709` |

## Incident détecté pendant le test

Premier essai (draft #3) : `Permission denied: 'data/photos/story_music'`.

Diagnostic en lecture seule :
- le cache MP3 était créé sous `data/photos`, répertoire `root:root 755` alors que l'app tourne en uid `1000` ;
- le MP4 technique était importé via le backend photo courant, or la production utilise `PHOTO_STORAGE_BACKEND=nas` avec un volume Docker monté **`ro`** (`docker-compose.override.yml`) : l'écriture aurait échoué même après correction du cache.

Correctif validé puis déployé (`2286294`) :
- nouveau backend `story_music` (`app/services/photo/storage.py`), racine `STORY_MUSIC_CACHE_DIR` ou, par défaut, le répertoire temporaire système (`/tmp/forgeai-story-music` dans le conteneur) ;
- cache MP3 et MP4 technique écrits dans ce backend, jamais dans la photothèque NAS ;
- le MP4 reste servi par `/photos/{id}/file` via un token signé, puis supprimé après publication ;
- tests : `tests/test_story_music.py` 10/10 verts ; baseline `tests/test_photos_storage.py` inchangée (4 échecs préexistants Windows/scan).

## Test de publication réel — réussi

Compte Instagram Business `jepepagtrail` (`17841463605067187`), job `ecdcd2fb-4149-43b0-a08f-1f047d163e89`, draft #4, plateforme **Instagram uniquement**.

- Piste catalogue : `Trailer Crash` — Auralux, `audio_id=1035451992812465`, aperçu MP3 récupéré via `download_url` (origine `download_url`).
- Story publiée : `media_id=18208040152379473`
- Permalien : https://www.instagram.com/stories/jepepagtrail/4040967456921358450
- Graph API : HTTP 200, `media_type=VIDEO`, `timestamp=2026-11-29T08:28:27+0000`
- Audio tracé dans `publication_results` : `embedded=true`, `codec=aac`, `duration=60.0`, `source=instagram`
- Nettoyage vérifié : 0 Photo technique résiduelle, 0 MP4 résiduel, 1 MP3 en cache (volontaire)

Le draft #3 de l'essai initial reste en `failed` avec l'erreur de permission : trace de diagnostic, aucune publication effectuée.

## Correctif parcours Story Publisher embarqué (29 nov. 2026, fin de journée)

Suite à la tentative UI 11:11–11:15 (`SportPublication` vides 1311/1312, `audio-proposals` 404 sur l'ID Studio, job `33f22e48…` en échec `Le contenu de la publication est vide`), un correctif frontend ciblé a été livré avec l'accord explicite « Corrigé comit push deploy et test ».

- Cause : `CommunityPublisherPage._switchFormat()` appelait `clearCurrent()` sans poser l'intention Story dans `publisherDraftService`. Le service restait en mode `studio`, conservait/réutilisait un ID `SportPublication`, et `PublisherMusicStep` déduisait l'ID Story de `draft.id`.
- Correctif :
  - `publisherDraftService.prepareFormat(format)` aligne `currentDraftType` (`story`/`studio`), remet `currentDraftId` à `null`, ajuste `currentFormatOverride` et efface `serverDraftError` ;
  - `_switchFormat()` et la bascule embarquée appellent `prepareFormat()` et remettent `publisherStore.draft.id=null` / `status='draft'` avant `setFormat()` ;
  - `PublisherMusicStep` n'utilise plus que l'ID Story explicite transmis par la page (`storyDraftId`) et ne retombe plus sur `draft.id` ;
  - garde-fou dans `_publish()` : une Story ne peut pas être publiée avec un brouillon resté en mode Studio.
- Versions statiques bumpées : `publisherDraftService.js?v=7`, `PublisherMusicStep.js?v=11`, `CommunityPublisherPage.js?v=37`, `app-erp.js?v=177`, SW `forgeai-static-v36`.
- Tests locaux : `community_publisher_page.test.mjs`, `publisher_music_step.test.mjs`, `composer_instagram_ux.test.mjs` verts ; suite frontend complète toujours 9 échecs `editor_*` préexistants, non masqués ; `git diff --check` vert.
- Commit `14403e4` (`fix(publisher): aligne le brouillon Story apres changement de format`) poussé sur `master`. Production : `git pull --ff-only` puis `docker compose up -d --build`, conteneurs Up, `/health` OK, `CommunityPublisherPage.js?v=37` sert bien `prepareFormat` et `sw.js` sert `forgeai-static-v36`.

### Test réel après correction

Toujours sans Facebook, avec un vrai `StoryDraft` (draft #6) et la piste « Trailer Crash » / Auralux :

| Vérification | Résultat |
| --- | --- |
| `GET /story-studio/draft/6/audio-proposals?photo_ids=49472` sur un ID Story valide | **200**, 2 propositions (au lieu du 404 avec l'ID Studio 1311) |
| `PATCH audio_configuration` / `validate` / `publish` | 200 / 200 / 200 |
| Job Instagram | `b96a2acf-41ff-467d-b021-aac11e7e33d3` → **published** |
| `media_id` | `17951210979358604` |
| Permalien | https://www.instagram.com/stories/jepepagtrail/4041067384318691872 |
| Audio tracé | `embedded=true`, `codec=aac`, `duration=60.0`, `source=instagram`, `origin=cache` |
| Cache après publication | MP3=1, MP4=0 |

Le parcours corrigé crée donc bien un `StoryDraft` serveur avant l'étape musique ; aucun `POST /studio/draft` vide n'est intervenu dans ce test, et aucun secret n'a été affiché ou persisté.

## Correctif canvas livré et testé en production (29 nov. 2026)

Une erreur Safari/iOS a été signalée après la livraison ci-dessus : `null is not an object (evaluating 'ctx.font = font')`.

- Cause : `EditorCanvas.textMetrics()` utilise `_mctx`, créé uniquement dans `mount()`. Or `storyPublishPipeline.renderStorySlideDesign()` exporte les slides avec un `EditorCanvas` hors écran **jamais monté**. Dès qu'une slide Story contient du texte, l'export appelle `textMetrics()` et plante sur `ctx.font = font`.
- Correctif appliqué puis livré : `_ensureMeasureCtx()` initialise paresseusement le canvas de mesure, avec repli approximatif hors navigateur.
- Tests ajoutés : mesure texte sans `mount()` dans `publisher_minimal_composer.test.mjs` ; export Story avec texte et canvas non monté dans `story_publish_pipeline.test.mjs`, y compris le cas Safari où `getContext('2d')` du canvas de mesure renvoie `null` (repli approximatif). Les 5 suites ciblées sont vertes ; `git diff --check` vert.
- Revérification complète demandée avant comité : aucun autre défaut trouvé dans le parcours Story (export canvas, ID Story, musique, validation, publication). Les 24 tests backend Story sont verts (`test_story_music`, `test_story_audio_proposals`, `test_meta_story_publish`, `test_studio_story_flow`, `test_story_orchestrator_drafts`) ; la suite `community_manager` reste à 165 pass / 12 échecs préexistants. Les 9 échecs `editor_*` de la suite frontend complète sont un problème d'import ESM sous Node 26 (`D:` au lieu de `file://`) et ne concernent pas la Story.
- Versions bumpées : editorCanvas v3, StoryEditorView v6, StudioEditorView v3, storyPublishPipeline v3, publisherDraftService v8, CommunityPublisherPage v38, Calendar v15, app-erp v178, SW `forgeai-static-v37`.
- Suite à l'accord explicite « Comit push deploy », puis au choix « Livrer + test réel » sur l'item #9, le correctif a été commité sur `master` sous `40d12fe` (`fix(publisher): initialise le contexte de mesure canvas Story`) et poussé : `14403e4..40d12fe master -> master`.
- Déploiement production terminé via le terminal SSH Orca authentifié : `git pull --ff-only` (fast-forward `14403e4f..40d12fe1`), puis `docker compose up -d --build` (image `forgeai-app` reconstruite, conteneurs Running). `HEAD` production = `40d12fe1`, `/health` = `{"status":"ok","version":"1.0.0"}`, `editorCanvas.js?v=3` contient `_ensureMeasureCtx` et `storyPublishPipeline.js?v=3` référence bien `editorCanvas.js?v=3`.

### Test réel après déploiement (Instagram uniquement)

| Contrôle | Résultat |
| --- | --- |
| Export canvas avec texte depuis `https://forgeai.design-ede.fr` | JPEG 1080×1920, 32 663 octets, produit sans erreur par `renderStorySlideDesign()` (`storyPublishPipeline.js?v=3`) |
| Média technique importé | photo `49477` via le backend local `story_music` (le NAS des originaux est monté en lecture seule en production) |
| Vrai `StoryDraft` | `#8`, design avec élément texte « Test reel Story texte » |
| Musique catalogue Instagram | `Shizuka` / Adam Griffith, Austin Woodward, `audio_id=358728548154546` |
| Validation / publication | HTTP 200 / HTTP 200, `platforms=["instagram"]` |
| Job | `21577b13-4329-439a-a10d-7da994ecf9c1` → `done`, `publication_status=published` |
| `media_id` | `18145282369619415` |
| Permalink | https://www.instagram.com/stories/jepepagtrail/4041119332065838470 |
| Audio tracé | `embedded=true`, `codec=aac`, `duration=60.0`, `source=instagram`, `origin=download_url` |
| Cache après publication | MP3=2, MP4=0 |
| Facebook | aucun test, aucun paramètre Meta `audio_name`/`audio_configuration` envoyé à `publish()` Story |

Aucun secret Meta/SSH ni JWT n'a été affiché ou persisté : le jeton de test a été généré en mémoire dans le conteneur puis utilisé uniquement par `httpx`.

## Non-fait / à suivre

- Facebook Story : **non retestée** ; toujours bloquée côté Meta par `(#200) Permissions error` faute de `pages_manage_posts` et `business_management` sur le jeton système. Nouveau SUAT attendu.
- Suite au test, le bug préexistant `NameError: name 'sa' is not defined` dans `list_drafts` a été corrigé, poussé et déployé séparément (commit `e92cf7b`) ; `/community-manager/story-studio/drafts` répond désormais 200.
- Aucun secret Meta/SSH n'a été affiché ou écrit dans ce rapport.
