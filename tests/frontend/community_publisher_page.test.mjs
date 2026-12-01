// Tests de la CommunityPublisherPage — wiring evenements / etapes / publication.
// Exécution : node tests/frontend/community_publisher_page.test.mjs
import fs from 'node:fs';

const FILE = new URL('../../src/public/js/pages/CommunityPublisherPage.js', import.meta.url);
let src = fs.readFileSync(FILE, 'utf8');
src = src.replace(/^import\s[\s\S]*?from\s+['"][^'"]+['"];?\s*$/gm, '');
src = src.replace(/export class/g, 'class');
src = src.replace(/export function/g, 'function');

const failures = [];
function check(name, cond) {
  if (cond) console.log(`  OK ${name}`);
  else { failures.push(name); console.log(`  KO ${name}`); }
}

// --- Stub DOM : element factice avec recherche par attribut ---
function makeFake() {
  const handlers = {};
  const subs = new Map();
  const el = {
    className: '',
    children: [],
    _html: '',
    set innerHTML(v) { this._html = String(v); this.children = []; },
    get innerHTML() { return this._html; },
    appendChild(c) { el.children.push(c); return c; },
    addEventListener(type, handler) { (handlers[type] ||= []).push(handler); },
    querySelector(sel) {
      const cached = subs.get(sel);
      if (cached) return cached;
      for (const child of el.children) {
        const found = child.querySelector(sel);
        if (found) { subs.set(sel, found); return found; }
      }
      const created = makeFake();
      subs.set(sel, created);
      return created;
    },
    querySelectorAll(sel) {
      const cached = subs.get(sel);
      if (cached) return cached;
      const found = [];
      for (const child of el.children) found.push(...child.querySelectorAll(sel));
      if (found.length) { subs.set(sel, found); return found; }
      const created = [makeFake()];
      subs.set(sel, created);
      return created;
    },
    click() { (handlers.click || []).forEach(h => h({ stopPropagation() {} })); },
    setAttribute(name, value) { this.dataset[name] = value; },
    getAttribute(name) { return this.dataset[name] ?? null; },
    __handlers: handlers,
    __subs: subs,
    dataset: {},
    disabled: false,
    textContent: '',
    style: {},
    classList: { add() {}, remove() {}, toggle() {} },
  };
  return el;
}

const documentStub = { createElement: () => makeFake() };

// --- Stubs store / services / createurs ---
const calls = {
  nextStep: 0, prevStep: 0, publish: 0, saveDraft: 0, routerNavigate: null,
  pickerMounted: false, prepareFormat: null, clearCurrent: 0, musicDestroyed: 0,
};
const listeners = new Set();
const publisherStoreStub = {
  draft: {
    format: 'post', media: [], design: {},
    caption: { title: '', content: '', hashtags: '', accountId: null },
    music: {}, garmin: { activityId: null, stats: {}, overlays: [] },
    status: 'draft',
  },
  ui: { currentStep: 'media', previewOpen: false, aiPanelOpen: false, formatSelectorOpen: false, accountSelectorOpen: false },
  subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); },
  _notify() { listeners.forEach(fn => fn({ draft: this.draft, ui: this.ui })); },
  resetDraft() { this.ui.currentStep = 'media'; this._notify(); },
  setFormat(format) {
    this.draft.format = format;
    this.draft.design = format === 'story' ? { slides: [], designDocuments: [] } : {};
    this.draft.updatedAt = Date.now();
    this._notify();
  },
  setStep(step) { this.ui.currentStep = step; this._notify(); },
  nextStep() {
    calls.nextStep++;
    const all = ['media', 'adjust', 'compose', 'music', 'caption', 'preview', 'publish'];
    const idx = all.indexOf(this.ui.currentStep);
    if (idx >= 0 && idx < all.length - 1) {
      this.ui.currentStep = all[idx + 1];
      this._notify();
    }
  },
  prevStep() {
    calls.prevStep++;
    const all = ['media', 'adjust', 'compose', 'music', 'caption', 'preview', 'publish'];
    const idx = all.indexOf(this.ui.currentStep);
    if (idx > 0) {
      this.ui.currentStep = all[idx - 1];
      this._notify();
    }
  },
  clear() { calls.cleared = true; },
  updateCaption() {},
};
const publisherDraftServiceStub = {
  currentDraftType: 'studio',
  currentDraftId: 77,
  currentFormatOverride: null,
  serverDraftError: null,
  save: async () => { calls.saveDraft++; return ({}); },
  publish: async () => { calls.publish++; return { status: 'published' }; },
  waitForPublishJobs: async () => ({ status: 'published', jobs: [] }),
  clearCurrent() {
    calls.clearCurrent += 1;
    this.currentDraftType = null;
    this.currentDraftId = null;
    this.currentFormatOverride = null;
  },
  prepareFormat(format) {
    calls.prepareFormat = format;
    this.currentDraftType = format === 'story' ? 'story' : 'studio';
    this.currentDraftId = null;
    this.currentFormatOverride = format === 'story' ? null : format;
    this.serverDraftError = null;
    return { type: this.currentDraftType, id: this.currentDraftId };
  },
};
const getInstagramConnectionStatusStub = async () => ({ configured: true, connected: true });
const createPublisherMediaPickerStub = () => {
  calls.pickerMounted = true;
  return { mount: () => {}, destroy: () => {} };
};
const createPublisherCaptionEditorStub = () => ({ mount: () => {}, destroy: () => {} });
const createPublisherPreviewStub = () => ({ mount: () => {}, destroy: () => {} });
const createPublisherMinimalComposerStub = () => ({ mount: () => {}, destroy: () => {}, save: async () => true });
const createPublisherMusicStepStub = () => {
  calls.musicMounted = true;
  return {
    destroyed: false,
    mount: () => {},
    destroy() { this.destroyed = true; calls.musicDestroyed += 1; },
  };
};
const routerStub = { navigate: (to) => { calls.routerNavigate = to; } };

const paramNames = [
  'publisherStore', 'publisherDraftService',
  'createPublisherMediaPicker', 'createPublisherCaptionEditor', 'createPublisherPreview',
  'createPublisherMinimalComposer',
  'document', 'router', 'createPublisherMusicStep', 'getInstagramConnectionStatus',
];
const factory = new Function(...paramNames, `${src}\nreturn { CommunityPublisherPage, FORMAT_CONFIG };`);
const { CommunityPublisherPage, FORMAT_CONFIG } = factory(
  publisherStoreStub, publisherDraftServiceStub, createPublisherMediaPickerStub,
  createPublisherCaptionEditorStub, createPublisherPreviewStub, createPublisherMinimalComposerStub,
  documentStub, routerStub, createPublisherMusicStepStub, getInstagramConnectionStatusStub,
);

function makePage() {
  calls.nextStep = 0; calls.prevStep = 0; calls.publish = 0; calls.saveDraft = 0;
  calls.routerNavigate = null; calls.pickerMounted = false; calls.musicMounted = false;
  calls.prepareFormat = null; calls.clearCurrent = 0;
  publisherDraftServiceStub.currentDraftType = 'studio';
  publisherDraftServiceStub.currentDraftId = 77;
  publisherDraftServiceStub.currentFormatOverride = null;
  publisherDraftServiceStub.serverDraftError = null;
  publisherDraftServiceStub.publish = async () => { calls.publish++; return { status: 'published' }; };
  publisherDraftServiceStub.waitForPublishJobs = async () => ({ status: 'published', jobs: [] });
  return new CommunityPublisherPage(routerStub, { format: 'post' });
}

// --- Tests ---
{
  console.log('T1: render monte le media picker et wire le footer');
  const page = makePage();
  const el = page.render();
  check('T1: media picker monte sur l etape media', calls.pickerMounted === true);
  check('T1: bouton header Retour wired', (el.__subs.get('[data-action="back"]').__handlers.click || []).length > 0);
  check('T1: bouton Brouillon wired', (el.__subs.get('[data-action="save-draft"]').__handlers.click || []).length > 0);
  const nextBtn = el.__subs.get('[data-action="next-step"]');
  check('T1: bouton Suivant wired', (nextBtn.__handlers.click || []).length > 0);
  nextBtn.click();
  check('T1: Suivant sur media -> nextStep', calls.nextStep === 1);
}

{
  console.log('T2: footer final (etape publish) -> declenche la publication');
  const page = makePage();
  page.render();
  publisherStoreStub.ui.currentStep = 'publish';
  publisherStoreStub._notify();
  const publishHost = page.element.querySelector('[data-publish-host]');
  const publishBtn = publishHost.querySelector('[data-action="publish-final"]');
  // Le vrai _publish est asynchrone (Lot 0 A01 : save avant publish) ; ce test
  // vérifie uniquement le câblage du bouton. Le parcours complet est couvert
  // par tests/frontend/lot0_creation_flow.test.mjs.
  let publishWired = 0;
  page._publish = async () => { publishWired++; };
  publishBtn.click();
  check('T2: bouton Publier declenche _publish', publishWired === 1);
}

{
  console.log('T2b: publication queued -> polling du job avant succès');
  const page = makePage();
  page.render();
  calls.cleared = false;
  let polled = null;
  publisherDraftServiceStub.publish = async () => { calls.publish++; return { status: 'queued', job_id: 'job-1' }; };
  publisherDraftServiceStub.waitForPublishJobs = async (ids) => {
    polled = ids;
    return { status: 'published', jobs: [{ job_id: 'job-1', status: 'done' }] };
  };
  await page._publish();
  check('T2b: le job renvoyé par publish est interrogé', JSON.stringify(polled) === '["job-1"]');
  check('T2b: succès annoncé seulement après le job', calls.cleared === true);
}

{
  console.log('T2c: job failed -> erreur visible et brouillon conservé');
  const page = makePage();
  page.render();
  calls.cleared = false;
  const errors = [];
  page._showError = (message) => { errors.push(message); };
  publisherDraftServiceStub.publish = async () => { calls.publish++; return { status: 'queued', job_id: 'job-2' }; };
  publisherDraftServiceStub.waitForPublishJobs = async () => ({ status: 'failed', error: 'Meta a refusé' });
  await page._publish();
  check('T2c: erreur réelle du job affichée', errors.some((message) => /Meta a refusé/.test(message)));
  check('T2c: brouillon local conservé après échec', calls.cleared === false);
}

{
  console.log('T2d: jobs encore en cours -> reprise du polling sans republier');
  const page = makePage();
  page.render();
  calls.cleared = false;
  calls.publish = 0;
  let polls = 0;
  publisherDraftServiceStub.publish = async () => { calls.publish++; return { status: 'queued', job_id: 'job-3' }; };
  publisherDraftServiceStub.waitForPublishJobs = async () => {
    polls += 1;
    return polls === 1
      ? { status: 'queued', jobs: [{ job_id: 'job-3', status: 'running' }] }
      : { status: 'published', jobs: [{ job_id: 'job-3', status: 'done' }] };
  };
  await page._publish();
  check('T2d: statut encore inconnu -> sortie en arriere-plan + purge store', calls.cleared === true);
  check('T2d: redirection vers le Community Manager en attente', calls.routerNavigate === '/community-manager');
  await page._publish();
  check('T2d: second clic relance le polling', polls === 2);
  check('T2d: aucun nouvel enfilement de publication', calls.publish === 1);
  check('T2d: succès final -> brouillon effacé', calls.cleared === true);
}

{
  console.log('T3: bouton Retour header -> navigation back');
  const page = makePage();
  const el = page.render();
  el.__subs.get('[data-action="back"]').click();
  check('T3: retour -> navigate community-manager', calls.routerNavigate === '/community-manager');
}

{
  console.log('T4: etape music (story) — steps et montage');
  check('T4: FORMAT_CONFIG story contient music apres compose',
    JSON.stringify(FORMAT_CONFIG.story.steps) === JSON.stringify(['media', 'adjust', 'compose', 'music', 'caption', 'preview', 'publish']));
  check('T4: FORMAT_CONFIG reel avec music apres compose',
    JSON.stringify(FORMAT_CONFIG.reel.steps) === JSON.stringify(['media', 'adjust', 'compose', 'music', 'caption', 'preview', 'publish']));
  const page = new CommunityPublisherPage(routerStub, { format: 'story' });
  page.render();
  publisherStoreStub.ui.currentStep = 'music';
  publisherStoreStub._notify();
  check('T4: music step monte le PublisherMusicStep', calls.musicMounted === true);
  page.destroy();
  publisherStoreStub.ui.currentStep = 'media';
  publisherStoreStub._notify();
}

{
  console.log('T5: restauration etape — abonnement avant render (rechargement)');
  publisherStoreStub.draft.format = 'story';
  publisherStoreStub.ui.currentStep = 'music';
  const page = new CommunityPublisherPage(routerStub, { format: 'story' });
  publisherStoreStub._notify();
  check('T5: currentStep resync depuis le store avant render', page.currentStep === 'music');
  page.render();
  check('T5: premier rendu directement sur letape restauree', page._renderedStep === 'music');
  check('T5: pas de rendu media initial apres rechargement', page._renderedStep !== 'media');
  page.destroy();
  publisherStoreStub.ui.currentStep = 'caption';
  publisherStoreStub._notify();
  check('T5: destroy desabonne la page', page.currentStep === 'music');
  publisherStoreStub.draft.format = 'post';
  publisherStoreStub.ui.currentStep = 'media';
  publisherStoreStub._notify();
}

{
  console.log('T6: Suivant/Precedent depuis etape restauree — pas de decalage');
  publisherStoreStub.draft.format = 'story';
  publisherStoreStub.ui.currentStep = 'music';
  const page = new CommunityPublisherPage(routerStub, { format: 'story' });
  publisherStoreStub._notify();
  page.render();
  const nextBtn = page.element.querySelector('[data-action="next-step"]');
  nextBtn.click();
  check('T6: Suivant avance exactement d\'une etape (music -> caption)',
    publisherStoreStub.ui.currentStep === 'caption' && page.currentStep === 'caption'
    && page._renderedStep === 'caption');
  page._navLocked = false;
  const prevBtn = page.element.querySelector('[data-action="prev-step"]');
  prevBtn.click();
  check('T6: Precedent revient a music',
    publisherStoreStub.ui.currentStep === 'music' && page.currentStep === 'music'
    && page._renderedStep === 'music');
  page.destroy();
  publisherStoreStub.draft.format = 'post';
  publisherStoreStub.ui.currentStep = 'media';
  publisherStoreStub._notify();
}

{
  console.log('T6b: quitter l etape Musique detruit le composant (stopPreview)');
  publisherStoreStub.draft.format = 'story';
  publisherStoreStub.ui.currentStep = 'music';
  calls.musicDestroyed = 0;
  const page = new CommunityPublisherPage(routerStub, { format: 'story' });
  publisherStoreStub._notify();
  page.render();
  const music = page.musicStep;
  check('T6b: musicStep monte a l entree de l etape', music !== null && music.destroyed === false);
  publisherStoreStub.ui.currentStep = 'caption';
  publisherStoreStub._notify();
  check('T6b: sortie music -> caption detruit musicStep (audio coupe)', music.destroyed === true && page.musicStep === null);
  check('T6b: etape caption rendue', page._renderedStep === 'caption');
  page.destroy();
  check('T6b: destroy page ne double pas la destruction', music.destroyed === true && page.musicStep === null);
  publisherStoreStub.draft.format = 'post';
  publisherStoreStub.ui.currentStep = 'media';
  publisherStoreStub._notify();
}

{
  console.log('T7: abonnement unique — constructeur + render + destroy');
  const n0 = listeners.size;
  const page = new CommunityPublisherPage(routerStub, { format: 'post' });
  const n1 = listeners.size;
  page.render();
  const n2 = listeners.size;
  check('T7: +1 abonnement a la construction', n1 === n0 + 1);
  check('T7: render ne double pas abonnement', n2 === n1);
  page.destroy();
  check('T7: destroy retire abonnement', listeners.size === n0);
}

{
  console.log('T8: bascule embarquée post -> Story — service et store alignés');
  const serviceSrc = fs.readFileSync(new URL('../../src/public/js/services/publisherDraftService.js', import.meta.url), 'utf8');
  check('T8: service expose prepareFormat avec bonne intention',
    /prepareFormat\(format = 'post'\)/.test(serviceSrc)
    && /currentDraftType = nextFormat === 'story' \? 'story' : 'studio'/.test(serviceSrc)
    && /currentDraftId = null/.test(serviceSrc));
  publisherStoreStub.draft.format = 'post';
  publisherStoreStub.draft.id = 1311;
  publisherStoreStub.draft.status = 'validated';
  publisherStoreStub.ui.currentStep = 'media';
  calls.routerNavigate = null;
  const page = new CommunityPublisherPage(routerStub, { format: 'post', onBack: () => {} });
  page.render();
  page._switchFormat('story');
  check('T8: prepareFormat remplace clearCurrent', calls.prepareFormat === 'story' && calls.clearCurrent === 0);
  check('T8: service passe en Story sans ID Studio',
    publisherDraftServiceStub.currentDraftType === 'story' && publisherDraftServiceStub.currentDraftId === null);
  check('T8: ID Studio détaché du store',
    publisherStoreStub.draft.id === null && publisherStoreStub.draft.status === 'draft'
    && publisherStoreStub.draft.format === 'story');
  check('T8: bascule embarquée sans navigation', calls.routerNavigate === null);
  page.destroy();
}

{
  console.log('T9: garde-fou — jamais publier une Story avec un brouillon Studio');
  publisherStoreStub.draft.format = 'story';
  publisherStoreStub.draft.id = 1311;
  publisherDraftServiceStub.currentDraftType = 'studio';
  publisherDraftServiceStub.currentDraftId = 1311;
  calls.publish = 0;
  calls.cleared = false;
  const errors = [];
  const page = new CommunityPublisherPage(routerStub, { format: 'story' });
  page.render();
  page._showError = (message) => { errors.push(message); };
  await page._publish();
  check('T9: aucun publish Studio déclenché',
    calls.publish === 0 && publisherDraftServiceStub.currentDraftId === 1311);
  check('T9: brouillon local conservé', calls.cleared === false);
  check('T9: erreur explicite affichée', errors.some((message) => /n’est pas une Story/.test(message)));
  page.destroy();
  publisherStoreStub.draft.format = 'post';
  publisherStoreStub.draft.id = null;
}

console.log(failures.length === 0 ? '\nTOUS LES TESTS PASSENT' : `\n${failures.length} ECHEC(S)`);
process.exit(failures.length === 0 ? 0 : 1);
