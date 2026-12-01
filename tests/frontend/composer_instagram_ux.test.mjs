// UX Composer façon Instagram : validation média, aperçu légende et retour de publication.
// Exécution : node tests/frontend/composer_instagram_ux.test.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';

const root = new URL('../../', import.meta.url);
const read = (relative) => fs.readFileSync(new URL(relative, root), 'utf8');
const load = (relative, name, args, deps) => {
  let source = read(relative);
  source = source.replace(/^import\s[\s\S]*?from\s+['"][^'"]+['"];?\s*$/gm, '');
  source = source.replace(/export class/g, 'class').replace(/export function/g, 'function');
  return new Function(...args, `${source}\nreturn { ${name} };`)(...deps)[name];
};

console.log('1. Sélecteur média : MIME réel et limites Instagram');
{
  const store = {
    draft: { media: [] },
    addMedia(items) { this.draft.media.push(...items); },
    removeMedia() {},
    _notify() {},
  };
  const MediaPicker = load(
    'src/public/js/components/PublisherMediaPicker.js',
    'PublisherMediaPicker',
    ['publisherStore', 'listPhotos', 'uploadPhotos', 'listAlbums', 'listSportActivities', 'getSuggestedPhotos'],
    [store, async () => ({}), async () => ({ items: [{ id: 1 }] }), async () => ({}), async () => ({}), async () => []],
  );

  const notice = { textContent: '', hidden: true };
  const queue = { innerHTML: '' };
  const picker = new MediaPicker({ format: 'post', allowedTypes: ['photo'], maxSelection: 1 });
  picker.element = { querySelector(sel) { return sel === '[data-notice]' ? notice : queue; } };

  assert.equal(picker._fileKind({ type: 'image/jpeg', name: 'a.jpg' }), 'photo');
  assert.equal(picker._fileKind({ type: '', name: 'clip.MP4' }), 'video');
  assert.equal(picker._fileKind({ type: 'application/pdf', name: 'doc.pdf' }), null);

  picker._handleFiles([{ type: 'video/mp4', name: 'clip.mp4' }]);
  assert.match(notice.textContent, /images sont acceptées/);
  assert.equal(picker.uploadQueue.length, 0, 'une vidéo est refusée pour un post photo');

  store.draft.media = [{ id: 'photo_1' }];
  picker._handleFiles([{ type: 'image/jpeg', name: 'a.jpg' }]);
  assert.match(notice.textContent, /Limite de 1 médias/);
  assert.equal(picker.uploadQueue.length, 0, 'l’import ne contourne pas maxSelection');

  const multi = new MediaPicker({ format: 'reel', allowedTypes: ['photo', 'video'], maxSelection: 2 });
  multi.element = picker.element;
  store.draft.media = [];
  multi._handleFiles([
    { type: 'image/png', name: 'a.png' },
    { type: 'video/quicktime', name: 'b.mov' },
    { type: 'image/jpeg', name: 'c.jpg' },
  ]);
  assert.equal(multi.uploadQueue.length, 2, 'seuls les fichiers dans la limite sont files');
  assert.match(multi.notice, /1 ignoré\(s\)/);
}

console.log('2. Légende : aperçu live et hashtags suggérés');
{
  const store = {
    draft: {
      caption: { title: 'Trail du dimanche', content: 'Belle sortie', hashtags: '#running', accountUsername: '@forgeai' },
      media: [{ thumbnail_url: '/photos/12/file?size=small' }],
    },
    updateCaption(name, value) { this.draft.caption[name] = value; },
    _notify() {},
  };
  const CaptionEditor = load(
    'src/public/js/components/PublisherCaptionEditor.js',
    'PublisherCaptionEditor',
    ['publisherStore', 'getMetaInstagramAccount'],
    [store, async () => ({})],
  );

  const fields = {
    '[name="hashtags"]': { value: '#running' },
  };
  const previewNodes = {
    '[data-preview-caption]': { textContent: '' },
    '[data-preview-account]': { textContent: '' },
    '[data-preview-thumb]': { style: {} },
  };
  const editor = new CaptionEditor();
  editor.element = {
    querySelector(sel) { return fields[sel] || (sel === '[data-caption-preview]' ? card : null); },
  };
  const card = { querySelector(sel) { return previewNodes[sel] || null; } };

  editor._appendHashtag('#trailrunning');
  assert.equal(fields['[name="hashtags"]'].value, '#running #trailrunning');
  editor._appendHashtag('#trailrunning');
  assert.equal(fields['[name="hashtags"]'].value, '#running #trailrunning', 'pas de doublon');

  editor._updateCaptionPreview();
  assert.match(previewNodes['[data-preview-caption]'].textContent, /Trail du dimanche/);
  assert.equal(previewNodes['[data-preview-account]'].textContent, '@forgeai');
  assert.match(previewNodes['[data-preview-thumb]'].style.backgroundImage, /photos\/12\/file/);
}

console.log('3. Câblage et styles');
{
  const page = read('src/public/js/pages/CommunityPublisherPage.js');
  assert.match(page, /publisherDraftService\.prepareFormat\(format\);/, 'changement de format aligne le type de brouillon');
  assert.match(page, /publisherStore\.draft\.id = null;/, 'changement de format détache l’ancien ID serveur');
  assert.match(page, /Publication envoyée · traitement en cours/, 'statut queued annoncé correctement');
  assert.match(page, /shortCaption\(caption\.title\)/, 'résumé de publication échappé');
  const picker = read('src/public/js/components/PublisherMediaPicker.js');
  assert.match(picker, /data-notice/);
  assert.match(picker, /_allowedFile\(f\)/);
  const caption = read('src/public/js/components/PublisherCaptionEditor.js');
  assert.match(caption, /data-caption-preview/);
  assert.match(caption, /data-hashtag=/);
  const css = read('src/public/css/publisher.css');
  assert.match(css, /\.pmp-notice\s*\{/);
  assert.match(css, /\.pce-live-preview\s*\{/);
  assert.match(css, /\.pce-hashtag-suggestions\s*\{/);
  assert.match(css, /\.pmc-media-strip\s*\{/);
  assert.match(css, /\.pmc-layer-list\s*\{/);
  assert.match(css, /\.pmc-layer-add\s*\{/);
  assert.match(css, /\.pmc-overlay--slot-1\s*\{/);
  assert.match(css, /\.pmc-preview\s*\{/);
  assert.match(css, /\.pmc-overlay-actions\s*\{/);
  assert.match(css, /touch-action: manipulation/);
  // iPad (≥ 900 px, tactile) doit utiliser la grille PC : le bloc mobile ne doit plus
  // s'y cumuler, sinon le panneau reste absolu et recouvre la photo.
  assert.match(css, /@media \(max-width: 899px\)/);
  assert.doesNotMatch(css, /@media \(hover: none\), \(max-width: 899px\)/);
  assert.match(css, /@media \(min-width: 900px\) and \(min-height: 620px\) and \(hover: none\)/);
  assert.match(css, /@media \(min-width: 900px\) and \(min-height: 620px\)/);
  const pcBlock = css.indexOf('@media (min-width: 900px) and (min-height: 620px) {');
  const touchBlock = css.indexOf('@media (min-width: 900px) and (min-height: 620px) and (hover: none) {');
  assert.ok(touchBlock > pcBlock, 'les cibles tactiles iPad doivent surcharger la grille PC');
  // iPad : tap direct sur le texte = focus explicite + sélection tactile large.
  assert.match(css, /-webkit-user-select: text/);
  const component = read('src/public/js/components/PublisherMinimalComposer.js');
  assert.match(component, /function isTouchLayout\(\)/);
  assert.match(component, /addEventListener\?\.\('pointerdown'/);
  const pageSrc = read('src/public/js/pages/CommunityPublisherPage.js');
  assert.match(pageSrc, /PublisherMinimalComposer\.js\?v=20/);
  assert.match(pageSrc, /PublisherMusicStep\.js\?v=14/);
  assert.match(pageSrc, /waitForPublishJobs\(jobIds\)/, 'le vrai statut du job est vérifié avant succès');
  assert.match(pageSrc, /Instagram n'est pas connecté/, 'préflight Meta explicite avant publication');
  const serviceSrc = read('src/public/js/services/publisherDraftService.js');
  assert.match(serviceSrc, /waitForPublishJobs\(jobIds/, 'le service expose le polling des jobs');
  const apiSrc = read('src/public/js/services/api.js');
  assert.match(apiSrc, /Accept: 'application\/json'/, 'les appels API ne récupèrent pas le HTML du SPA');
  assert.match(apiSrc, /cache = options\.cache \|\| 'no-store'/, 'les GET API ne sont pas mis en cache');
  const sportApiSrc = read('src/public/js/services/sportApi.js');
  assert.match(sportApiSrc, /Réponse inattendue du catalogue musical Instagram/, 'réponse HTML rejetée');
  assert.match(sportApiSrc, /api\.js\?v=3/, 'api.js chargé dans une version de cache unifiée');
  assert.match(sportApiSrc, /jsonGet\(\{ params \}\)/, 'Accept JSON forcé sur les proposals musique');
  // L'étape Musique doit proposer une piste à l'arrivée, même pour une Story
  // standalone (aucun brouillon serveur) : repli sur les photos du brouillon.
  const musicSrc = read('src/public/js/components/PublisherMusicStep.js');
  assert.match(musicSrc, /_draftPhotoIds\(/, 'présélection IA sur les photos déjà sélectionnées');
  assert.match(musicSrc, /await this\._requestSuggestion\(null, draftPhotoIds\)/, 'appel proposals sans brouillon serveur');
  assert.match(musicSrc, /item\?\.audio_id && item\.recommended/, 'la piste recommandée par l’IA est prioritaire');
  // Le sticker de marque est visible dans le composer, pas seulement au save.
  assert.match(component, /_syncBrandSticker\(\)/, 'sticker #jepepagtrail montré dans le composer');
  assert.match(component, /this\._syncBrandSticker\(\);\s+this\.activeLayerIndex = 0;/, 'sticker appliqué au montage');
  // Étape Musique : aucune sortie de la largeur iPhone.
  assert.match(css, /\.music-step-portion-slider \{ flex:1 1 0; min-width:0; width:auto; \}/, 'slider borné');
  assert.match(css, /\.music-step-selected \.pre-music-button \{[^}]*flex: 1 1 40%;/, 'actions empilées sur iPhone');
  const pickerSrc = read('src/public/js/components/PublisherMediaPicker.js');
  assert.match(pickerSrc, /_removeSelectedMedia\(mediaId\)/, 'méthode de retrait présente');
  assert.ok(
    (pickerSrc.match(/onSelectionChange\(\[\.\.\.this\.selectedIds\]\)/g) || []).length >= 2,
    'le retrait d\'une photo recalcule la présélection musicale',
  );
  const cssMobile = css.slice(css.indexOf('@media (max-width: 767px)'));
  assert.match(cssMobile, /height: 100dvh/, 'picker iPhone suit le viewport visible');
  assert.match(cssMobile, /width: min\(100%, 16dvh\)/, 'aperçu Story compact après sélection');
  const index = read('src/public/index.html');
  assert.match(index, /publisher\.css\?v=38/);
  assert.match(index, /api\.js\?v=3/);
  assert.match(index, /app-erp\.js\?v=185/);
  const appSrc = read('src/public/js/app-erp.js');
  assert.match(appSrc, /CommunityManagerCalendarPage\.js\?v=17/, 'import Calendar rafraîchi après correction');
  const swSrc = read('src/public/sw.js');
  assert.match(swSrc, /forgeai-static-v45/, 'cache static purgé après correction');
  assert.match(swSrc, /fetch\(request, \{ cache: 'reload' \}\)/, 'revalidation SW sans 304 périmé');
}

console.log('UX Composer Instagram OK.');
