/**
 * CommunityPublisherPage â€” Point d'entrÃ©e unique pour la crÃ©ation
 * Publication, Carrousel, Reel, Story â€” Interface unifiÃ©e style Instagram
 *
 * Chrome unifiÃ© :
 *   - header (retour + sÃ©lecteur de format + sauvegarde) : masquÃ© sur `media`
 *     (le sÃ©lecteur de mÃ©dias possÃ¨de son propre header)
 *   - barre de progression segmentÃ©e : masquÃ©e avec le header
 *   - footer unique PrÃ©cÃ©dent/Suivant : masquÃ© sur `media` et sur `publish`
 *     (le CTA y est `publish-final` dans le contenu)
 */

import { publisherStore } from '../stores/publisherStore.js';
import { publisherDraftService } from '../services/publisherDraftService.js?v=9';
import { getMetaSettings } from '../services/adminApi.js';
import { getInstagramConnectionStatus, getSuggestedPhotosForActivity } from '../services/sportApi.js?v=20';
import { createPublisherMediaPicker } from '../components/PublisherMediaPicker.js?v=4';
import { createPublisherCaptionEditor } from '../components/PublisherCaptionEditor.js?v=2';
import { createPublisherPreview } from '../components/PublisherPreview.js?v=6';
import { createPublisherMusicStep } from '../components/PublisherMusicStep.js?v=12';
import { createPublisherPostEditor } from '../editors/PublisherPostEditor.js?v=3';
import { createPublisherMinimalComposer } from '../components/PublisherMinimalComposer.js?v=19';
import { storySlidesReady } from '../services/storyPublishPipeline.js?v=4';

/**
 * MÃ©tadonnÃ©es des Ã©tapes (libellÃ© + icÃ´ne).
 */
const STEP_META = {
  media: { label: 'MÃ©dias', icon: 'ðŸ“·' },
  adjust: { label: 'Ajuster', icon: 'âœ‚ï¸' },
  compose: { label: 'Composer', icon: 'âœ¨' },
  music: { label: 'Musique', icon: 'ðŸŽµ' },
  caption: { label: 'LÃ©gende', icon: 'ðŸ“' },
  preview: { label: 'AperÃ§u', icon: 'ðŸ‘ï¸' },
  publish: { label: 'Publier', icon: 'ðŸš€' },
};

/**
 * Configuration unique des formats.
 *
 * Copie locale alignÃ©e sur `FORMAT_CONFIG` de `stores/publisherStore.js` :
 * les tests frontend suppriment les imports du module, la table doit donc
 * rester dÃ©clarÃ©e ici. Modifier les deux ensemblages ensemble.
 */
const FORMAT_CONFIG = {
  post: {
    label: 'Publication',
    icon: 'ðŸ“¸',
    steps: ['media', 'adjust', 'caption', 'preview', 'publish'],
    maxMedia: 1,
    minMedia: 1,
    allowedTypes: ['photo'],
  },
  carousel: {
    label: 'Carrousel',
    icon: 'ðŸ–¼ï¸',
    steps: ['media', 'adjust', 'caption', 'preview', 'publish'],
    maxMedia: 10,
    minMedia: 2,
    allowedTypes: ['photo'],
  },
  reel: {
    label: 'Reel',
    icon: 'ðŸŽ¬',
    steps: ['media', 'adjust', 'compose', 'caption', 'preview', 'publish'],
    maxMedia: 20,
    minMedia: 1,
    allowedTypes: ['photo', 'video'],
  },
  story: {
    label: 'Story',
    icon: 'ðŸ“–',
    steps: ['media', 'adjust', 'compose', 'music', 'caption', 'preview', 'publish'],
    maxMedia: 10,
    minMedia: 1,
    allowedTypes: ['photo'],
  },
};

const CAPTION_MAX_LENGTH = 2200;

/** DÃ©tail API lisible (FastAPI `detail`, message JS ou erreur rÃ©seau). */
function errorDetail(error) {
  const detail = error?.data?.detail ?? error?.detail ?? error?.message
    ?? String(error ?? 'Erreur inconnue');
  if (Array.isArray(detail)) {
    return detail.map(d => `${d?.loc ? `${d.loc.join('.')}: ` : ''}${d?.msg || ''}`.trim()).join(' | ');
  }
  return String(detail);
}

/** PrÃ©fixe l'erreur avec son statut HTTP quand il est connu. */
function errorLabel(error) {
  const status = error?.status ?? error?.serverDraftError?.status;
  return `${errorDetail(error)}${status ? ` (${status})` : ''}`;
}

/** Cause explicite d'un Ã©chec de crÃ©ation serveur de brouillon (A01). */
function serverDraftErrorLabel(serverError, action) {
  const detail = errorDetail(serverError || 'crÃ©ation serveur indisponible');
  const status = serverError?.status ? ` (${serverError.status})` : '';
  const hint = /stratÃ©gie/i.test(detail)
    ? ' Configurez une stratÃ©gie Ã©ditoriale pour activer la sauvegarde serveur.'
    : '';
  return `${action} : ${detail}${status}. Le contenu reste conservÃ© localement.${hint}`;
}

/** Normalise un identifiant d'URL (le segment peut Ãªtre une chaÃ®ne). */
function positiveId(value) {
  if (value === null || value === undefined || value === '') return null;
  const raw = String(value).trim();
  if (!/^\d+$/.test(raw)) return null;
  const id = Number(raw);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

export class CommunityPublisherPage {
  constructor(router, options = {}) {
    this.router = router;
    // A02 : publication_id (URL/calendrier) et calendar_entry_id (calendrier)
    // sont deux identifiants distincts. `entryId` n'est conservÃ© que comme
    // alias historique pour les appelants prÃ©-Lot 0.1.
    // A02/A03 : un segment de route vide (ex. /publisher/post?garmin=1) ne
    // doit pas activer le mode publication et court-circuiter le parcours
    // Story Garmin. Seul un identifiant rÃ©ellement fourni ou le flag explicite
    // du calendrier ouvre une publication existante.
    const publicationMode = (options.publicationId !== undefined
      && options.publicationId !== null
      && options.publicationId !== '')
      || options.isExistingPublication === true;
    this.publicationId = publicationMode ? (options.publicationId ?? options.entryId ?? null) : null;
    this.calendarEntryId = options.calendarEntryId !== undefined
      ? options.calendarEntryId
      : (publicationMode ? null : (options.entryId ?? null));
    this.entryId = options.entryId ?? null; // compatibilitÃ© (tests/anciens callers)
    this.format = FORMAT_CONFIG[options.format] ? options.format : 'post';
    this.garminActivityId = options.garminActivityId || null;
    this.preselectedMedia = options.preselectedMedia || [];
    this.freshDraft = !!options.freshDraft;
    this.onBack = options.onBack || null;
    this.isExistingPublication = publicationMode;

    this.element = null;
    this.mediaPicker = null;
    this.captionEditor = null;
    this.preview = null;
    this.formatEditor = null; // Compositeur minimal (texte superposÃ©)
    this.adjustEditor = null; // PublisherPostEditor (recadrage / rÃ©organisation)
    this.musicStep = null; // Ã‰tape Musique (Story)
    this.storyPlatforms = ['instagram']; // Destinations Story : Instagram, Facebook ou les deux
    this._pendingStoryMusicPhotoIds = []; // Photos sÃ©lectionnÃ©es en attente de prÃ©sÃ©lection IA
    this.currentStep = 'media';
    this.loading = false;
    this.error = null;
    // A02 : un Ã©chec de chargement est bloquant â€” on n'affiche jamais un
    // brouillon vierge Ã  la place d'une publication introuvable.
    this.loadError = false;
    this._loadErrorRendered = false;
    this._pendingError = null;
    this._shellRendered = false;
    this._renderedStep = null;
    this._unsubscribeStore = null;
    this._garminListener = null;
    this._navLocked = false;
    this._mediaRestored = false;
    this._subscribeStore();
  }

  async initialize() {
    // Charger le brouillon existant ou en crÃ©er un nouveau
    if (this.isExistingPublication || this.publicationId !== null) {
      const id = positiveId(this.publicationId);
      if (id === null) {
        this._setLoadError('Identifiant de publication invalide.');
      } else {
        await this._loadExistingPublication(id);
      }
    } else if (this.calendarEntryId !== null) {
      await this._loadFromCalendarEntry();
    } else if (this.garminActivityId) {
      await this._loadFromGarmin();
    } else if (this.freshDraft) {
      await publisherDraftService.createBlank(this.format);
      this._notifyServerDraftFallback('CrÃ©ation du brouillon');
    } else {
      await this._restoreOrResetDraft();
      this._notifyServerDraftFallback('CrÃ©ation du brouillon');
    }

    // Appliquer les mÃ©dias prÃ©-sÃ©lectionnÃ©s
    if (this.loadError) return;
    if (this.preselectedMedia.length) {
      publisherStore.draft.media = this.preselectedMedia.map((m, i) => ({
        ...m,
        id: String(m.id ?? `media_${Date.now()}_${i}`),
        photoId: m.photoId ?? m.id,
        order: i,
      }));
      publisherStore._notify();
    }
  }

  /** A01 : rend visible l'erreur serveur tout en conservant le repli local. */
  _notifyServerDraftFallback(action = 'CrÃ©ation du brouillon') {
    const serverError = publisherDraftService.serverDraftError;
    if (!serverError) return;
    this._queueError(serverDraftErrorLabel(serverError, action));
  }

  /** Erreur bloquante de chargement : aucune publication vierge affichÃ©e. */
  _setLoadError(message) {
    this.error = message;
    this._pendingError = null;
    this.loadError = true;
  }

  /** Erreur non bloquante : rendue dans l'alerte du Publisher. */
  _queueError(message) {
    this.error = message;
    if (this._shellRendered && this.element && !this.loadError) this._showError(message);
    else this._pendingError = message;
  }

  /**
   * Reprend le brouillon local persistÃ© s'il contient des donnÃ©es,
   * sinon en crÃ©e un propre pour le format demandÃ©.
   * Ne jamais Ã©craser un brouillon en cours.
   */
  async _restoreOrResetDraft() {
    const draft = publisherStore.draft;
    const caption = draft.caption || {};
    const hasData = (draft.media && draft.media.length > 0)
      || !!(caption.title || caption.content || caption.hashtags)
      || !!(draft.design && Object.keys(draft.design).length > 0);

    if (!hasData) {
      // Nouveau brouillon : crÃ©er un brouillon serveur standalone (Lot 0 A01).
      // Le store local est rÃ©initialisÃ© puis le contenu sauvegardÃ© dessus via
      // la crÃ©ation serveur dÃ©jÃ  liÃ©e au service.
      await publisherDraftService.createBlank(this.format);
    } else if (draft.format !== this.format) {
      // Le store local peut conserver l'ID d'un SportPublication alors que le
      // format demandÃ© est Story (ou inversement) : dÃ©tacher le brouillon
      // serveur avant de changer le format, sinon musique et publication
      // utiliseraient le mauvais type de brouillon.
      publisherDraftService.prepareFormat(this.format);
      publisherStore.draft.id = null;
      publisherStore.draft.status = 'draft';
      publisherStore.setFormat(this.format);
      // Le format conditionne la sÃ©lection : limiter le nombre et les types
      // de mÃ©dias autorisÃ©s pour le nouveau format.
      this._enforceFormatLimits();
    } else {
      // Simule une notification pour resynchroniser la page sur l'Ã©tat restaurÃ©
      publisherStore._notify();
    }
  }

  /**
   * Le format de publication conditionne la sÃ©lection : le nombre de mÃ©dias
   * et leurs types doivent respecter les limites du format courant
   * (ex : un Carrousel peut contenir 10 photos, une Publication 1).
   */
  _enforceFormatLimits() {
    const format = publisherStore.draft.format;
    const config = FORMAT_CONFIG[format] || FORMAT_CONFIG.post;
    const media = publisherStore.draft.media || [];
    const kept = media
      .filter((m) => config.allowedTypes.includes(m.type === 'video' ? 'video' : 'photo'))
      .slice(0, config.maxMedia)
      .map((m, i) => ({ ...m, order: i }));
    if (kept.length === media.length) return;
    publisherStore.draft.media = kept;
    publisherStore.draft.updatedAt = Date.now();
    publisherStore._notify();
  }

  async _loadFromCalendarEntry() {
    try {
      const visualType = this.format === 'carousel' ? 'carousel'
        : this.format === 'reel' ? 'reel'
          : 'photo';
      await publisherDraftService.createFromCalendar({
        calendarEntryId: this.calendarEntryId,
        format: this.format,
        visualType,
      });
      // Le service met Ã  jour le store
    } catch (error) {
      this._setLoadError(`Ouverture de l'entrÃ©e de calendrier impossible : ${errorLabel(error)}.`);
    }
  }

  async _loadFromGarmin() {
    // A03 : un lien ?garmin=<id> impose Story, mÃªme si un brouillon Post existe
    // dÃ©jÃ  dans le store local (sans quoi l'UI resterait sur le format post).
    if (publisherStore.draft.format !== 'story') publisherStore.setFormat('story');
    // Pour l'instant, on attend la sÃ©lection de photos via le MediaPicker
    // Le MediaPicker Ã©mettra un Ã©vÃ©nement pmp:garmin-select
    publisherStore.setGarmin(this.garminActivityId, {}, []);

    // Lot 0 (A03) : charger les photos suggÃ©rÃ©es pour l'activitÃ© Garmin au lieu
    // d'ignorer le rÃ©sultat â€” la sÃ©lection part des suggestions de l'activitÃ©.
    const format = this.format;
    const maxMedia = (FORMAT_CONFIG[format] || FORMAT_CONFIG.post).maxMedia || 10;
    try {
      const photos = await getSuggestedPhotosForActivity(this.garminActivityId, maxMedia);
      const items = Array.isArray(photos) ? photos : (photos?.items || []);
      const currentMedia = publisherStore.draft.media || [];
      const existing = new Set(currentMedia.map(
        m => String(m.photoId ?? String(m.id).replace(/^photo_/, '')),
      ));
      const remaining = Math.max(0, maxMedia - currentMedia.length);
      const toAdd = [];
      for (const p of (remaining > 0 ? items : [])) {
        const key = String(p.id);
        if (existing.has(key)) continue;
        existing.add(key);
        toAdd.push({
          id: p.id,
          photoId: p.id,
          url: `/photos/${p.id}/file`,
          thumbnail_url: p.thumbnail_url || `/photos/${p.id}/file?size=small`,
          type: 'photo',
          source: 'garmin',
        });
        if (toAdd.length >= remaining) break;
      }
      if (toAdd.length) publisherStore.addMedia(toAdd);
    } catch (error) {
      // A03 : l'erreur doit Ãªtre visible, pas seulement dans la console.
      console.warn('[Publisher] Suggestions Garmin indisponibles :', errorDetail(error));
      this._queueError(`Suggestions Garmin indisponibles pour l'activitÃ© ${this.garminActivityId} : ${errorLabel(error)}.`);
    }
  }

  async _loadExistingPublication(publicationId) {
    try {
      if (this.format === 'story') {
        await publisherDraftService.loadStory(publicationId);
      } else {
        await publisherDraftService.load(
          publicationId,
          this.format === 'story' ? 'story' : null,
        );
      }
      // Le service met Ã  jour le store
      // RafraÃ®chir le media picker si on est sur l'Ã©tape media
      if (this.currentStep === 'media' && this.mediaPicker) {
        this.mediaPicker._updateSelectionUI();
        this.mediaPicker._updateCounter();
        this.mediaPicker._updateGridSelection();
      }
    } catch (error) {
      this._setLoadError(`Publication #${publicationId} introuvable : ${errorLabel(error)}.`);
    }
  }

  render() {
    if (!this.element) {
      this.element = document.createElement('div');
      this.element.className = 'publisher-page';
    }
    // A02 : sur 404/erreur de chargement, afficher uniquement l'erreur.
    // Le wizard vierge ne doit jamais Ãªtre pris pour la publication demandÃ©e.
    if (this.loadError) {
      if (!this._loadErrorRendered) {
        this.element.innerHTML = this._renderLoadError();
        this._bindErrorEvents();
        this._loadErrorRendered = true;
      }
      return this.element;
    }
    if (this.element.children.length === 0) {
      this.element.innerHTML = this._renderShell();
      this._shellRendered = true;
      this._bindEvents();
      this._renderStep();
      this._updateChrome();
      this._updateStepIndicator();
      this._updateFooterButtons();
      if (this._pendingError) {
        const pending = this._pendingError;
        this._pendingError = null;
        this._showError(pending);
      }
    }
    return this.element;
  }

  mount(host) {
    if (!this.element) this.render();
    host.appendChild(this.element);

    // Ã‰couter les Ã©vÃ©nements Garmin du MediaPicker
    this._garminListener = (e) => this._onGarminSelect(e.detail.activityId);
    this.element.addEventListener('pmp:garmin-select', this._garminListener);
  }

  _subscribeStore() {
    if (this._unsubscribeStore) return;
    this._unsubscribeStore = publisherStore.subscribe(state => {
      this.format = FORMAT_CONFIG[state.draft.format] ? state.draft.format : 'post';
      this.currentStep = state.ui.currentStep;
      this._updateStepContent();
    });
  }

  _renderShell() {
    const config = FORMAT_CONFIG[this.format];
    const canSwitchFormat = !this.calendarEntryId && !this.publicationId && !this.isExistingPublication;
    return `
      <header class="publisher-header">
        <div class="publisher-header-bar">
          <div class="publisher-header-left">
            <button type="button" class="publisher-btn publisher-btn-back" data-action="back" aria-label="Retour">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>
              </svg>
            </button>
            ${canSwitchFormat ? `
              <div class="publisher-format" data-format-root>
                <button type="button" class="publisher-format-btn" data-action="select-format" aria-haspopup="menu" aria-expanded="false">
                  <span class="publisher-format-icon">${config.icon}</span>
                  <span class="publisher-format-label">${config.label}</span>
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><polyline points="6 9 12 15 18 9"/></svg>
                </button>
                <div class="publisher-format-menu" data-format-menu hidden role="menu">
                  ${Object.entries(FORMAT_CONFIG).map(([key, c]) => `
                    <button type="button" role="menuitem" class="publisher-format-option ${key === this.format ? 'active' : ''}" data-format="${key}">
                      <span class="publisher-format-icon">${c.icon}</span>
                      <span>${c.label}</span>
                    </button>
                  `).join('')}
                </div>
              </div>
            ` : `
              <h1 class="publisher-header-title">
                <span class="publisher-format-icon">${config.icon}</span>
                <span class="publisher-format-label">${config.label}</span>
              </h1>
            `}
          </div>
          <div class="publisher-header-right">
            <button type="button" class="publisher-btn publisher-btn-secondary" data-action="save-draft">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/></svg>
              <span class="publisher-btn-label">Brouillon</span>
            </button>
          </div>
        </div>
        <div class="publisher-progress" data-progress>
          <div class="publisher-progress-track" data-progress-track></div>
          <div class="publisher-progress-label" data-progress-label></div>
        </div>
      </header>

      <main class="publisher-main" data-main>
        <!-- A01/A02/A03 : les erreurs sont rendues ici, pas seulement en console -->
        <div class="publisher-alerts" data-alerts role="status" aria-live="polite"></div>
        <!-- Contenu dynamique par Ã©tape -->
        <div class="publisher-step-content" data-step-content></div>
      </main>

      <footer class="publisher-footer" data-footer>
        <div class="publisher-footer-left">
          <button type="button" class="publisher-btn publisher-btn-ghost" data-action="prev-step" disabled>PrÃ©cÃ©dent</button>
        </div>
        <div class="publisher-footer-right">
          <button type="button" class="publisher-btn publisher-btn-primary" data-action="next-step" disabled>Suivant</button>
        </div>
      </footer>

      <!-- Modales -->
      <div class="publisher-modals" data-modals></div>
    `;
  }

  /** Ã‰cran d'erreur bloquante : pas de wizard vierge sur un 404. */
  _renderLoadError() {
    return `
      <header class="publisher-header">
        <div class="publisher-header-bar">
          <div class="publisher-header-left">
            <button type="button" class="publisher-btn publisher-btn-back" data-action="back" aria-label="Retour">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>
              </svg>
            </button>
            <h1 class="publisher-header-title">Publication indisponible</h1>
          </div>
        </div>
      </header>
      <main class="publisher-main" data-main>
        <div class="publisher-alert" role="alert" data-error-message>${this._esc(this.error || 'Chargement impossible')}</div>
        <div class="publisher-empty">Aucune publication Ã  afficher.</div>
      </main>
    `;
  }

  _bindErrorEvents() {
    this.element.querySelector('[data-action="back"]')?.addEventListener('click', () => this._goBack());
  }

  _config() {
    return FORMAT_CONFIG[this.format] || FORMAT_CONFIG.post;
  }

  _isStepCompleted(stepId) {
    const steps = this._config().steps;
    const currentIdx = steps.indexOf(this.currentStep);
    const stepIdx = steps.indexOf(stepId);
    return stepIdx >= 0 && currentIdx >= 0 && stepIdx < currentIdx;
  }

  _renderStep() {
    if (this._renderedStep === this.currentStep) {
      return;
    }
    // L'aperÃ§u musical est un <audio> dÃ©tachÃ© du DOM : remplacer le contenu
    // de l'Ã©tape ne suffit pas Ã  couper le son. DÃ©truire le composant sortant
    // appelle _stopPreview() et dÃ©sabonne son Ã©coute du store.
    if (this.currentStep !== 'music' && this.musicStep) {
      this.musicStep.destroy();
      this.musicStep = null;
    }
    this._renderedStep = this.currentStep;
    const content = this.element.querySelector('[data-step-content]');
    content.innerHTML = this._getStepContent(this.currentStep);
    this._bindStepEvents(this.currentStep);
  }

  _getStepContent(step) {
    switch (step) {
      case 'media':
        return '<div class="publisher-media-host" data-media-host></div>';
      case 'adjust':
        return '<div class="publisher-adjust-host" data-adjust-host></div>';
      case 'compose':
        return '<div class="publisher-compose-host" data-compose-host></div>';
      case 'music':
        return '<div class="publisher-music-host" data-music-host></div>';
      case 'caption':
        return '<div class="publisher-caption-host" data-caption-host></div>';
      case 'preview':
        return '<div class="publisher-preview-host" data-preview-host></div>';
      case 'publish':
        return '<div class="publisher-publish-host" data-publish-host></div>';
      default:
        return '<div class="publisher-empty">Ã‰tape inconnue</div>';
    }
  }

  _bindStepEvents(step) {
    switch (step) {
      case 'media':
        this._mountMediaPicker();
        break;
      case 'adjust':
        this._mountAdjustEditor();
        break;
      case 'compose':
        this._mountComposeEditor();
        break;
      case 'music':
        this._mountMusicStep();
        break;
      case 'caption':
        this._mountCaptionEditor();
        break;
      case 'preview':
        this._mountPreview();
        break;
      case 'publish':
        this._mountPublish();
        break;
    }
  }

  _mountMediaPicker() {
    const host = this.element.querySelector('[data-media-host]');
    if (!host) {
      console.warn('[Publisher] Media host not found, retrying...');
      setTimeout(() => this._mountMediaPicker(), 50);
      return;
    }
    if (this.mediaPicker) {
      this.mediaPicker.destroy();
      this.mediaPicker = null;
    }
    const config = this._config();
    const canSwitchFormat = !this.calendarEntryId && !this.publicationId && !this.isExistingPublication;
    this.mediaPicker = createPublisherMediaPicker({
      format: this.format,
      multiSelect: true,
      maxSelection: config.maxMedia,
      minSelection: config.minMedia,
      allowedTypes: config.allowedTypes,
      formats: FORMAT_CONFIG,
      canSwitchFormat,
      onFormatChange: (nextFormat) => this._switchFormat(nextFormat),
      onSelectionChange: (ids) => this._onMediaSelectionChange(ids),
      onComplete: () => publisherStore.nextStep(),
      onCancel: () => this._goBack(),
    });
    // RÃ©initialiser le flag de restauration Ã  chaque remontÃ©e sur l'Ã©tape media
    this._mediaRestored = false;
    try {
      this.mediaPicker.mount(host);
    } catch (e) {
      console.error('[Publisher] Media picker mount failed:', e);
    }
  }

  _mountAdjustEditor() {
    const host = this.element.querySelector('[data-adjust-host]');
    // Recadrage / rÃ©organisation des mÃ©dias (post, carousel, reel, story)
    if (this.adjustEditor) {
      this.adjustEditor.destroy();
      this.adjustEditor = null;
    }
    // Diagnostique : si le draft est vide alors que le picker a une sÃ©lection,
    // on restaure les mÃ©dias depuis le picker avant de monter l'Ã©diteur.
    // Cela couvre le cas oÃ¹ addMedia n'a pas persistÃ© dans le draft.
    if (
      !this._mediaRestored &&
      publisherStore.draft.media.length === 0 &&
      this.mediaPicker?.selectedIds?.size
    ) {
      const media = [];
      for (const id of this.mediaPicker.selectedIds) {
        const photo = this.mediaPicker.photos.find(p => String(p.id) === String(id));
        if (photo) {
          media.push({
            id: String(photo.id),
            url: photo.file_url || `/photos/${photo.id}/file`,
            thumbnail_url: photo.thumbnail_url || `/photos/${photo.id}/file?size=small`,
            type: photo.mime_type?.startsWith('video/') ? 'video' : 'photo',
            source: 'library',
          });
        }
      }
      if (media.length) {
        // Insertion directe dans le draft + un seul _notify pour Ã©viter la boucle
        // avec _subscribeStore du MediaPicker (qui recrÃ©e selectedIds depuis draft.media).
        publisherStore.draft.media.push(...media);
        publisherStore.draft.updatedAt = Date.now();
        publisherStore._notify();
        this._mediaRestored = true;
      }
    }
    console.log('[Publisher] adjust step mounted, media count =', publisherStore.draft.media.length);
    this.adjustEditor = createPublisherPostEditor({
      draft: publisherStore.draft,
      format: this.format,
      onSave: () => publisherStore.nextStep(),
      onBack: () => publisherStore.prevStep(),
    });
    this.adjustEditor.mount(host);
  }

  _mountComposeEditor() {
    const host = this.element.querySelector('[data-compose-host]');

    // Refonte progressive : Story et Reel partagent le mÃªme compose minimal.
    // Post/Carrousel ne passent pas par compose ; sÃ©curitÃ©
    if (this.format !== 'story' && this.format !== 'reel') {
      publisherStore.nextStep();
      return;
    }

    if (this.formatEditor) {
      this.formatEditor.destroy();
      this.formatEditor = null;
    }
    this.formatEditor = createPublisherMinimalComposer({ format: this.format });
    this.formatEditor.mount(host);
  }

  _mountMusicStep() {
    const host = this.element.querySelector('[data-music-host]');
    if (!host) return;
    if (this.musicStep) {
      this.musicStep.destroy();
      this.musicStep = null;
    }
    const storyDraftId = this.format === 'story'
      && publisherDraftService.currentDraftType === 'story'
      ? publisherDraftService.currentDraftId
      : null;
    this.musicStep = createPublisherMusicStep({
      // Un ID prÃ©sent dans le store peut venir d'un SportPublication : ne jamais
      // l'envoyer Ã  l'endpoint audio-proposals Story. Seul l'ID du service,
      // explicitement en mode Story, est utilisable ici.
      publicationId: storyDraftId,
    });
    this.musicStep.mount(host);
    const pending = this._pendingStoryMusicPhotoIds;
    this._pendingStoryMusicPhotoIds = [];
    // DÃ©clenchement Â« juste aprÃ¨s la sÃ©lection Â» en attente (arriÃ¨re-plan).
    if (pending && pending.length) {
      this.musicStep.suggestForPhotoIds(pending).catch(() => {});
    }
  }

  /**
   * DÃ©clenchement post-sÃ©lection : pour une Story, lance en arriÃ¨re-plan la
   * prÃ©sÃ©lection musicale IA sur les photos dÃ©sormais sÃ©lectionnÃ©es. Les
   * protections (choix explicite, retrait, rÃ©sultat tardif, limite IA) restent
   * portÃ©es par le MusicStep.
   */
  _onMediaSelectionChange(ids) {
    const selectedIds = Array.isArray(ids) ? ids.map((id) => String(id)) : [];
    if (this.format !== 'story' || selectedIds.length === 0) return;
    if (this.musicStep) {
      this.musicStep.suggestForPhotoIds(selectedIds).catch(() => {});
      return;
    }
    // L'Ã©tape Musique n'est pas encore montÃ©e (Ã©tape courante = mÃ©dia) : la
    // prÃ©sÃ©lection est mÃ©morisÃ©e puis exÃ©cutÃ©e Ã  l'ouverture de l'Ã©tape.
    this._pendingStoryMusicPhotoIds = selectedIds;
  }

  _mountCaptionEditor() {
    const host = this.element.querySelector('[data-caption-host]');
    if (this.captionEditor) {
      this.captionEditor.destroy();
      this.captionEditor = null;
    }
    this.captionEditor = createPublisherCaptionEditor({
      draft: publisherStore.draft,
      aiAvailable: !!publisherDraftService.currentDraftId,
      onAIRequest: (request) => this._handleAIRequest(request),
    });
    this.captionEditor.mount(host);
  }

  _mountPreview() {
    const host = this.element.querySelector('[data-preview-host]');
    if (this.preview) {
      this.preview.destroy();
      this.preview = null;
    }
    this.preview = createPublisherPreview({
      draft: publisherStore.draft,
      format: this.format,
      onBack: () => publisherStore.prevStep(),
    });
    this.preview.mount(host);
  }

  _storyPublishStatus() {
    const design = publisherStore.draft.design || {};
    const slideCount = (design.slides || []).length;
    if (slideCount === 0) {
      return { canPublish: false, label: 'Aucune slide â€” revenez Ã  Â« Composer Â».' };
    }
    if (storySlidesReady(design)) {
      return { canPublish: true, label: `${slideCount} slide(s) exportÃ©e(s), prÃªte(s).` };
    }
    // Le pipeline final exporte les slides non prÃ©parÃ©es avant publication.
    return { canPublish: true, label: `${slideCount} slide(s) Ã  exporter Ã  la publication.` };
  }

  _mountPublish() {
    const host = this.element.querySelector('[data-publish-host]');
    const storyStatus = this.format === 'story' ? this._storyPublishStatus() : null;
    const storyPlatforms = this.format === 'story'
      ? (this.storyPlatforms || ['instagram'])
      : null;
    // Lot 1 / A05 : le carrousel ne peut pas encore Ãªtre publiÃ© sans conteneur
    // album Meta ; on dÃ©sactive le bouton et on explique pourquoi.
    const carouselBlocked = this.format === 'carousel';
    const draft = publisherStore.draft;
    const caption = draft.caption || {};
    const shortCaption = (value) => value
      ? `${this._esc(String(value).substring(0, 50))}${String(value).length > 50 ? 'â€¦' : ''}`
      : 'â€”';
    host.innerHTML = `
      <div class="publisher-publish">
        <h2>PrÃªt Ã  publier</h2>
        ${carouselBlocked ? `
        <p class="publisher-publish-warning" data-carousel-blocked role="status">
          Le format carrousel ne peut pas encore Ãªtre publiÃ© : Meta recevrait une seule photo au lieu d'un album.
          Revenez Ã  Â« MÃ©dias Â» et sÃ©lectionnez une photo unique.
        </p>` : ''}
        <div class="publisher-publish-summary">
          ${storyStatus ? `
          <div class="publisher-publish-item">
            <label>Rendu Story</label>
            <span>${this._esc(storyStatus.label)}</span>
          </div>` : ''}
          ${storyPlatforms ? `
          <div class="publisher-publish-item">
            <label>Destination</label>
            <span class="publisher-platforms" data-story-platforms>
              <label><input type="checkbox" value="instagram" ${storyPlatforms.includes('instagram') ? 'checked' : ''}> Instagram</label>
              <label><input type="checkbox" value="facebook" ${storyPlatforms.includes('facebook') ? 'checked' : ''}> Facebook</label>
            </span>
          </div>` : ''}
          <div class="publisher-publish-item">
            <label>Compte Instagram</label>
            <span>${this._esc(caption.accountUsername || 'Compte configurÃ©')}</span>
          </div>
          <div class="publisher-publish-item">
            <label>Format</label>
            <span>${this._config().icon} ${this._config().label}</span>
          </div>
          <div class="publisher-publish-item">
            <label>MÃ©dias</label>
            <span>${draft.media.length} mÃ©dia${draft.media.length > 1 ? 's' : ''}</span>
          </div>
          <div class="publisher-publish-item">
            <label>LÃ©gende</label>
            <span>${shortCaption(caption.title)}</span>
          </div>
          <div class="publisher-publish-item">
            <label>Hashtags</label>
            <span>${shortCaption(caption.hashtags)}</span>
          </div>
          ${draft.garmin.activityId ? `
            <div class="publisher-publish-item">
              <label>ActivitÃ© Garmin</label>
              <span>#${this._esc(draft.garmin.activityId)}</span>
            </div>
          ` : ''}
        </div>
        <div class="publisher-publish-actions">
          <button type="button" class="publisher-btn publisher-btn-secondary" data-action="back">Annuler</button>
          <button type="button" class="publisher-btn publisher-btn-success" data-action="publish-final" ${(storyStatus && !storyStatus.canPublish) || carouselBlocked ? 'disabled' : ''}>Publier maintenant</button>
        </div>
      </div>
    `;
    host.querySelectorAll('[data-story-platforms] input').forEach((input) => {
      input.addEventListener('change', () => {
        this.storyPlatforms = [...host.querySelectorAll('[data-story-platforms] input:checked')]
          .map((element) => element.value);
      });
    });
    host.querySelector('[data-action="back"]').addEventListener('click', () => publisherStore.prevStep());
    host.querySelector('[data-action="publish-final"]').addEventListener('click', () => this._publish());
  }

  _bindEvents() {
    // Header
    this.element.querySelector('[data-action="back"]').addEventListener('click', () => this._goBack());
    this.element.querySelector('[data-action="save-draft"]').addEventListener('click', () => this._saveDraft());

    // SÃ©lecteur de format
    const formatBtn = this.element.querySelector('[data-action="select-format"]');
    if (formatBtn) {
      formatBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        this._toggleFormatMenu();
      });
      this.element.querySelectorAll('[data-format]').forEach(opt => {
        opt.addEventListener('click', () => this._switchFormat(opt.dataset.format));
      });
    }

    // Footer
    this.element.querySelector('[data-action="prev-step"]').addEventListener('click', () => {
      this._navLock(() => {
        this._saveCompose();
        publisherStore.prevStep();
      });
    });
    this.element.querySelector('[data-action="next-step"]').addEventListener('click', async () => {
      const stepOrder = this._config().steps;
      const currentIdx = stepOrder.indexOf(this.currentStep);
      if (currentIdx === stepOrder.length - 1) {
        this.element.querySelector('[data-action="publish-final"]')?.click();
        return;
      }
      const nextBtn = this.element.querySelector('[data-action="next-step"]');
      this._navLock(async () => {
        // Sauvegarder le design du Studio avant de quitter l'Ã©tape compose
        if (this.currentStep === 'compose' && this.formatEditor?.save) {
          try {
            nextBtn.disabled = true;
            nextBtn.textContent = 'Enregistrementâ€¦';
            await this.formatEditor.save();
            nextBtn.textContent = 'Suivant';
            nextBtn.disabled = false;
            this._showToast('Modifications enregistrÃ©es');
          } catch (error) {
            nextBtn.textContent = 'Suivant';
            nextBtn.disabled = false;
            this._showError(`Ã‰chec de la sauvegarde : ${error.message}`);
            throw error; // bloquer la transition
          }
        }
        publisherStore.nextStep();
      }).catch(() => {
        // Erreur dÃ©jÃ  affichÃ©e par le bloc ci-dessus, on reste sur l'Ã©tape courante
      });
    });

    // Fermer le menu de format si on clique ailleurs
    this.element.addEventListener('click', () => this._toggleFormatMenu(false));
  }

  /** Sauvegarde le compose quel que soit le chemin de sortie de l'Ã©tape. */
  _saveCompose() {
    if (this.currentStep !== 'compose' || !this.formatEditor?.save) return;
    try {
      this.formatEditor.save();
    } catch (error) {
      console.error('[Publisher] sauvegarde du compose impossible', error);
    }
  }

  /**
   * Verrou anti double-transition : un second clic rapprochÃ© pendant que
   * l'Ã©tape change est ignorÃ©. Si l'Ã©tape n'a pas bougÃ© (rien Ã  faire),
   * le verrou est relÃ¢chÃ© immÃ©diatement. Supporte les fonctions async.
   */
  _navLock(fn) {
    // Toujours renvoyer une promesse : les appelants enchaÃ®nent `.catch()`.
    if (this._navLocked) return Promise.resolve();
    this._navLocked = true;
    const before = this.currentStep;
    return Promise.resolve(fn()).then(() => {
      if (this.currentStep === before) {
        this._navLocked = false;
      } else {
        setTimeout(() => { this._navLocked = false; }, 300);
      }
    }).catch(() => {
      this._navLocked = false;
    });
  }

  _toggleFormatMenu(force) {
    const btn = this.element.querySelector('[data-action="select-format"]');
    const menu = this.element.querySelector('[data-format-menu]');
    if (!btn || !menu) return;
    const open = force !== undefined ? force : menu.hidden;
    menu.hidden = !open;
    btn.setAttribute('aria-expanded', String(open));
  }

  _switchFormat(format) {
    this._toggleFormatMenu(false);
    if (!FORMAT_CONFIG[format] || format === this.format) return;
    this._saveCompose();
    if (this.onBack) {
      // Publisher embarquÃ© (ex : calendrier) : changer de format sur place,
      // sans quitter le contexte courant. Le brouillon serveur courant porte le
      // format prÃ©cÃ©dent : le dÃ©tacher ET poser la nouvelle intention (Story ou
      // Studio) pour que la sauvegarde/publish crÃ©ent le bon type de brouillon.
      publisherDraftService.prepareFormat(format);
      // L'ID du SportPublication restÃ© dans le store serait sinon envoyÃ© Ã 
      // l'endpoint audio-proposals Story (404) puis rÃ©utilisÃ© comme ID Story.
      publisherStore.draft.id = null;
      publisherStore.draft.status = 'draft';
      this._renderedStep = null; // force le remontage avec les nouvelles rÃ¨gles
      publisherStore.setFormat(format);
      this._enforceFormatLimits();
      this._updateFormatSelector();
      return;
    }
    this.router.navigate(`/publisher/${format}`);
  }

  /** Met Ã  jour le libellÃ© et l'Ã©tat actif du sÃ©lecteur de format (header). */
  _updateFormatSelector() {
    if (!this.element) return;
    const root = this.element.querySelector('.publisher-header [data-format-root]');
    if (!root) return;
    const config = FORMAT_CONFIG[this.format] || FORMAT_CONFIG.post;
    const icon = root.querySelector('.publisher-format-icon');
    const label = root.querySelector('.publisher-format-label');
    if (icon) icon.textContent = config.icon;
    if (label) label.textContent = config.label;
    root.querySelectorAll('[data-format]').forEach((opt) => {
      opt.classList.toggle('active', opt.dataset.format === this.format);
    });
  }

  _updateStepIndicator() {
    const config = this._config();
    const track = this.element.querySelector('[data-progress-track]');
    const label = this.element.querySelector('[data-progress-label]');
    if (track) {
      track.innerHTML = config.steps.map(id => {
        const meta = STEP_META[id] || { label: id };
        const state = id === this.currentStep ? 'active' : (this._isStepCompleted(id) ? 'done' : '');
        return `<span class="publisher-progress-seg ${state}" data-seg="${id}" title="${meta.label}"></span>`;
      }).join('');
    }
    if (label) {
      const idx = config.steps.indexOf(this.currentStep);
      const meta = STEP_META[this.currentStep] || { label: '' };
      label.textContent = `${idx + 1}/${config.steps.length} Â· ${meta.label}`;
    }
  }

  /** Masque le header/le footer selon l'Ã©tape (chrome unifiÃ©). */
  _updateChrome() {
    if (!this.element) return;
    const noHeader = this.currentStep === 'media';
    const noFooter = this.currentStep === 'media' || this.currentStep === 'publish';
    const immersive = this.currentStep === 'compose';
    this.element.classList.toggle('publisher-page--no-header', noHeader && !immersive);
    this.element.classList.toggle('publisher-page--no-footer', noFooter);
    this.element.classList.toggle('publisher-page--immersive', immersive);
  }

  _updateStepContent() {
    if (!this.element) return;
    this._renderStep();
    this._updateChrome();
    this._updateStepIndicator();
    this._updateFooterButtons();
  }

  _captionLength() {
    const c = publisherStore.draft.caption || {};
    return [c.title, c.content, c.hashtags].filter(Boolean).join('\n\n').length;
  }

  _updateFooterButtons() {
    const config = this._config();
    const stepOrder = config.steps;
    const currentIdx = stepOrder.indexOf(this.currentStep);

    const prevBtn = this.element.querySelector('[data-action="prev-step"]');
    const nextBtn = this.element.querySelector('[data-action="next-step"]');
    if (!prevBtn || !nextBtn) return;

    const atFirst = currentIdx <= 0;
    const atLast = currentIdx === stepOrder.length - 1;
    const mediaCount = (publisherStore.draft.media || []).length;
    const mediaTooFew = this.currentStep === 'adjust' && mediaCount < (config.minMedia || 1);
    const captionOver = this.currentStep === 'caption' && this._captionLength() > CAPTION_MAX_LENGTH;

    prevBtn.disabled = atFirst;
    nextBtn.disabled = atLast || mediaTooFew || captionOver;

    if (atLast) {
      nextBtn.textContent = 'Publier';
      nextBtn.classList.add('publisher-btn-success');
      nextBtn.classList.remove('publisher-btn-primary');
    } else {
      nextBtn.textContent = 'Suivant';
      nextBtn.classList.add('publisher-btn-primary');
      nextBtn.classList.remove('publisher-btn-success');
    }
  }

  async _saveDraft() {
    try {
      this._saveCompose();
      const draft = publisherStore.draft;
      if (!publisherDraftService.currentDraftId && publisherDraftService.currentDraftType === 'story') {
        // Brouillon local : une Story standalone n'a pas encore de brouillon serveur (A01 hors pÃ©rimÃ¨tre).
        this._showToast('Brouillon sauvegardÃ© localement');
        return;
      }
      // Lot 0 (A01) : sans brouillon serveur, le service crÃ©e le brouillon
      // standalone puis persiste le contenu local (conservation en attendant).
      await publisherDraftService.save({
        caption: draft.caption,
        media: draft.media,
        design: draft.design,
        music: draft.music,
      });
      if (publisherDraftService.serverDraftError) {
        this._queueError(serverDraftErrorLabel(
          publisherDraftService.serverDraftError,
          'Sauvegarde serveur indisponible',
        ));
        this._showToast('Brouillon conservÃ© localement Â· sauvegarde serveur indisponible');
      } else {
        this._showToast('Brouillon sauvegardÃ©');
      }
    } catch (error) {
      this._showError(error.message);
    }
  }

  /**
   * Suite d'un POST Â« queued Â» : vÃ©rifie le vrai rÃ©sultat Meta avant de
   * considÃ©rer la publication terminÃ©e. Retourne true seulement si le
   * brouillon local peut Ãªtre effacÃ©.
   */
  async _pollPublishOutcome(jobIds) {
    const button = () => this.element?.querySelector?.('[data-action="publish-final"]');
    if (!jobIds?.length || typeof publisherDraftService.waitForPublishJobs !== 'function') return true;
    const btn = button();
    if (btn) btn.textContent = 'VÃ©rificationâ€¦';

    const outcome = await publisherDraftService.waitForPublishJobs(jobIds);
    if (outcome?.status === 'failed') {
      this._showError(outcome.error || 'Publication impossible');
      this._pendingPublishJobIds = null;
      const failedBtn = button();
      if (failedBtn) {
        failedBtn.disabled = false;
        failedBtn.textContent = 'Publier maintenant';
      }
      return false;
    }
    if (outcome?.status === 'queued') {
      // Jobs encore en cours : garder le brouillon et leurs IDs. Le bouton
      // redevient Â« VÃ©rifier le statut Â» : aucun nouvel enfilement possible.
      this._pendingPublishJobIds = jobIds;
      const waitingBtn = button();
      if (waitingBtn) {
        waitingBtn.disabled = false;
        waitingBtn.textContent = 'VÃ©rifier le statut';
      }
      this._showToast('Traitement en cours Â· vÃ©rifiez le statut dans un instant');
      return false;
    }
    this._pendingPublishJobIds = null;
    const labels = { instagram: 'Instagram', facebook: 'Facebook' };
    const targets = (this.storyPlatforms || ['instagram']).map((key) => labels[key] || key);
    this._showToast(`PubliÃ© sur ${targets.join(' + ')} !`);
    return true;
  }

  _selectedStoryPlatforms() {
    const checked = [...(this.element?.querySelectorAll?.('[data-story-platforms] input:checked') || [])]
      .map((input) => input.value)
      .filter((value) => value === 'instagram' || value === 'facebook');
    return checked.length ? checked : (this.storyPlatforms || ['instagram']);
  }

  async _publish() {
    const button = () => this.element?.querySelector?.('[data-action="publish-final"]');
    try {
      // Des jobs dÃ©jÃ  enfilement peuvent encore Ãªtre en cours : reprendre le
      // polling au lieu de publier une deuxiÃ¨me fois.
      if (this._pendingPublishJobIds?.length) {
        const resumed = await this._pollPublishOutcome(this._pendingPublishJobIds);
        if (!resumed) return;
        publisherStore.clear();
        if (this.onBack) this.onBack();
        return;
      }

      // Garde-fou : une Story composÃ©e doit rester sur le pipeline Story. Sans
      // ce contrÃ´le, un ancien ID Studio pouvait Ãªtre republiÃ© en tant que
      // publication vide (`ValueError: Le contenu de la publication est vide`).
      if (this.format === 'story' && publisherDraftService.currentDraftType !== 'story') {
        throw new Error('Ce brouillon nâ€™est pas une Story. RÃ©ouvrez le compose Story avant de publier.');
      }

      const btn = button();
      if (btn) {
        btn.disabled = true;
        btn.textContent = 'Publicationâ€¦';
      }

      const platforms = this.format === 'story' ? this._selectedStoryPlatforms() : ['instagram'];
      this.storyPlatforms = platforms;

      // PrÃ©flight Meta : sans compte connectÃ©, aucun job ne peut aboutir. On
      // laisse passer un Ã©chec de permissions sur l'endpoint de statut, mais on
      // bloque une absence de connexion avÃ©rÃ©e avec un message actionnable.
      if (platforms.includes('instagram')) {
        try {
          const connection = await getInstagramConnectionStatus();
          if (connection && connection.connected === false) {
            throw new Error("Instagram n'est pas connectÃ© Â· connectez Meta dans ParamÃ¨tres > Meta");
          }
        } catch (error) {
          if (/pas connectÃ©|ParamÃ¨tres > Meta/i.test(error?.message || '')) throw error;
        }
      }
      if (platforms.includes('facebook')) {
        try {
          const settings = await getMetaSettings();
          if (!settings?.facebook_page_id) {
            throw new Error("Page Facebook non configurÃ©e Â· renseignez le Facebook Page ID dans ParamÃ¨tres > Meta");
          }
        } catch (error) {
          if (/Page Facebook non configurÃ©e/i.test(error?.message || '')) throw error;
        }
      }

      // Le sÃ©lecteur met Ã  jour le store local. Persister les changements avant
      // l'appel de publication, qui travaille sur le brouillon cÃ´tÃ© serveur.
      const draft = publisherStore.draft;
      if (publisherDraftService.currentDraftType !== 'story') {
        // Lot 0 (A01) : save() crÃ©e le brouillon standalone serveur si besoin,
        // puis persiste le contenu (caption/mÃ©dias/design) avant publication.
        await publisherDraftService.save({
          caption: draft.caption,
          media: draft.media,
          design: draft.design,
          music: draft.music,
        });
      }
      // A01 : ne pas annoncer une publication qui n'a jamais Ã©tÃ© envoyÃ©e
      // au serveur lorsque la crÃ©ation du brouillon a Ã©chouÃ© (422).
      // Une Story standalone n'a pas encore d'ID : publish() crÃ©e son
      // StoryDraft serveur Ã  partir des slides du Composer.
      if (publisherDraftService.serverDraftError
        || (publisherDraftService.currentDraftType !== 'story' && !publisherDraftService.currentDraftId)) {
        throw new Error(serverDraftErrorLabel(
          publisherDraftService.serverDraftError || { detail: 'aucun brouillon serveur' },
          'Publication impossible',
        ));
      }

      const result = await publisherDraftService.publish({ platforms });

      // Le backend met en file le job de publication : le rÃ©sultat Meta arrive
      // plus tard. Ne pas annoncer une publication terminÃ©e trop tÃ´t.
      const queued = result?.status === 'queued'
        || (Array.isArray(result?.jobs) && result.jobs.length > 0);
      if (!queued) {
        this._showToast('PubliÃ© avec succÃ¨s !');
        publisherStore.clear();
        if (this.onBack) this.onBack();
        return;
      }

      this._showToast('Publication envoyÃ©e Â· traitement en cours');
      const jobIds = result?.job_id
        ? [result.job_id]
        : (Array.isArray(result?.jobs) ? result.jobs.map((job) => job.job_id).filter(Boolean) : []);
      this._pendingPublishJobIds = jobIds;
      const finished = await this._pollPublishOutcome(jobIds);
      if (!finished) return;
      publisherStore.clear();
      if (this.onBack) this.onBack();
    } catch (error) {
      this._showError(error.message);
      const btn = button();
      if (btn) {
        btn.disabled = false;
        btn.textContent = 'Publier maintenant';
      }
    }
  }

  /**
   * GÃ©nÃ©ration de lÃ©gende via l'endpoint rÃ©el
   * POST /community-manager/studio/draft/{id}/generate-text
   */
  async _handleAIRequest({ tone, length } = {}) {
    if (!publisherDraftService.currentDraftId) {
      throw new Error('Assistance IA disponible aprÃ¨s crÃ©ation du brouillon depuis le calendrier.');
    }
    const res = await publisherDraftService.generateText({ tone, length });
    if (res && typeof res === 'object') {
      if (typeof res.title === 'string') publisherStore.updateCaption('title', res.title);
      if (typeof res.content === 'string') publisherStore.updateCaption('content', res.content);
      if (typeof res.hashtags === 'string') publisherStore.updateCaption('hashtags', res.hashtags);
    }
    return res;
  }

  _onGarminSelect(activityId) {
    // Charger les photos de l'activitÃ© Garmin
    publisherStore.setGarmin(activityId, {}, []);
    this._showToast('ActivitÃ© Garmin liÃ©e');
  }

  _goBack() {
    this._saveCompose();
    if (this.onBack) {
      this.onBack();
    } else {
      this.router.navigate('/community-manager');
    }
  }

  _showToast(message) {
    const toast = document.createElement('div');
    toast.className = 'publisher-toast';
    toast.textContent = message;
    this.element.appendChild(toast);
    setTimeout(() => toast.remove(), 3000);
  }

  _showError(message) {
    this.error = message;
    this._pendingError = null;
    if (!this.element || this.loadError) return;
    const alert = document.createElement('div');
    alert.className = 'publisher-alert';
    if (typeof alert.setAttribute === 'function') alert.setAttribute('role', 'alert');
    alert.innerHTML = `<span>${this._esc(message)}</span><button data-dismiss aria-label="Fermer">âœ•</button>`;
    const host = this.element.querySelector('[data-alerts]') || this.element.querySelector('[data-main]');
    if (!host) return;
    if (typeof host.appendChild === 'function') host.appendChild(alert);
    else if (typeof host.prepend === 'function') host.prepend(alert);
    alert.querySelector('[data-dismiss]')?.addEventListener('click', () => {
      if (typeof alert.remove === 'function') alert.remove();
      else if (alert.parentNode) alert.parentNode.removeChild(alert);
    });
  }

  _esc(text) {
    return String(text ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  destroy() {
    this._saveCompose();
    if (this._unsubscribeStore) this._unsubscribeStore();
    if (this._garminListener && this.element) this.element.removeEventListener('pmp:garmin-select', this._garminListener);
    if (this.mediaPicker) this.mediaPicker.destroy();
    if (this.captionEditor) this.captionEditor.destroy();
    if (this.preview) this.preview.destroy();
    if (this.formatEditor) this.formatEditor.destroy();
    if (this.adjustEditor) this.adjustEditor.destroy();
    if (this.musicStep) this.musicStep.destroy();
    if (this.element && this.element.parentNode) this.element.parentNode.removeChild(this.element);
  }
}

export function createCommunityPublisherPage(router, options) {
  return new CommunityPublisherPage(router, options);
}
