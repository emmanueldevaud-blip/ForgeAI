/**
 * CommunityPublisherPage — Point d'entrée unique pour la création
 * Publication, Carrousel, Reel, Story — Interface unifiée style Instagram
 *
 * Chrome unifié :
 *   - header (retour + sélecteur de format + sauvegarde) : masqué sur `media`
 *     (le sélecteur de médias possède son propre header)
 *   - barre de progression segmentée : masquée avec le header
 *   - footer unique Précédent/Suivant : masqué sur `media` et sur `publish`
 *     (le CTA y est `publish-final` dans le contenu)
 */

import { publisherStore } from '../stores/publisherStore.js';
import { publisherDraftService } from '../services/publisherDraftService.js?v=11';
import { getMetaSettings } from '../services/adminApi.js';
import { getInstagramConnectionStatus, getSuggestedPhotosForActivity } from '../services/sportApi.js?v=21';
import { createPublisherMediaPicker } from '../components/PublisherMediaPicker.js?v=5';
import { createPublisherCaptionEditor } from '../components/PublisherCaptionEditor.js?v=3';
import { createPublisherPreview } from '../components/PublisherPreview.js?v=7';
import { createPublisherMusicStep } from '../components/PublisherMusicStep.js?v=17';
import { createPublisherPostEditor } from '../editors/PublisherPostEditor.js?v=3';
import { createPublisherMinimalComposer } from '../components/PublisherMinimalComposer.js?v=20';
import { storySlidesReady } from '../services/storyPublishPipeline.js?v=4';

/**
 * Métadonnées des étapes (libellé + icône).
 */
const STEP_META = {
  media: { label: 'Médias', icon: '📷' },
  adjust: { label: 'Ajuster', icon: '✂️' },
  compose: { label: 'Composer', icon: '✨' },
  music: { label: 'Musique', icon: '🎵' },
  caption: { label: 'Légende', icon: '📝' },
  preview: { label: 'Aperçu', icon: '👁️' },
  publish: { label: 'Publier', icon: '🚀' },
};

/**
 * Configuration unique des formats.
 *
 * Copie locale alignée sur `FORMAT_CONFIG` de `stores/publisherStore.js` :
 * les tests frontend suppriment les imports du module, la table doit donc
 * rester déclarée ici. Modifier les deux ensemblages ensemble.
 */
const FORMAT_CONFIG = {
  post: {
    label: 'Publication',
    icon: '📸',
    steps: ['media', 'adjust', 'compose', 'music', 'caption', 'preview', 'publish'],
    maxMedia: 10,
    minMedia: 1,
    allowedTypes: ['photo'],
  },
  carousel: {
    label: 'Carrousel',
    icon: '🖼️',
    steps: ['media', 'adjust', 'music', 'caption', 'preview', 'publish'],
    maxMedia: 10,
    minMedia: 2,
    allowedTypes: ['photo'],
  },
  reel: {
    label: 'Reel',
    icon: '🎬',
    steps: ['media', 'adjust', 'compose', 'music', 'caption', 'preview', 'publish'],
    maxMedia: 20,
    minMedia: 1,
    allowedTypes: ['photo', 'video'],
  },
  story: {
    label: 'Story',
    icon: '📖',
    steps: ['media', 'adjust', 'compose', 'music', 'caption', 'preview', 'publish'],
    maxMedia: 10,
    minMedia: 1,
    allowedTypes: ['photo'],
  },
};

const CAPTION_MAX_LENGTH = 2200;

/** Détail API lisible (FastAPI `detail`, message JS ou erreur réseau). */
function errorDetail(error) {
  const detail = error?.data?.detail ?? error?.detail ?? error?.message
    ?? String(error ?? 'Erreur inconnue');
  if (Array.isArray(detail)) {
    return detail.map(d => `${d?.loc ? `${d.loc.join('.')}: ` : ''}${d?.msg || ''}`.trim()).join(' | ');
  }
  return String(detail);
}

/** Préfixe l'erreur avec son statut HTTP quand il est connu. */
function errorLabel(error) {
  const status = error?.status ?? error?.serverDraftError?.status;
  return `${errorDetail(error)}${status ? ` (${status})` : ''}`;
}

/** Cause explicite d'un échec de création serveur de brouillon (A01). */
function serverDraftErrorLabel(serverError, action) {
  const detail = errorDetail(serverError || 'création serveur indisponible');
  const status = serverError?.status ? ` (${serverError.status})` : '';
  const hint = /stratégie/i.test(detail)
    ? ' Configurez une stratégie éditoriale pour activer la sauvegarde serveur.'
    : '';
  return `${action} : ${detail}${status}. Le contenu reste conservé localement.${hint}`;
}

/** Normalise un identifiant d'URL (le segment peut être une chaîne). */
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
    // sont deux identifiants distincts. `entryId` n'est conservé que comme
    // alias historique pour les appelants pré-Lot 0.1.
    // A02/A03 : un segment de route vide (ex. /publisher/post?garmin=1) ne
    // doit pas activer le mode publication et court-circuiter le parcours
    // Story Garmin. Seul un identifiant réellement fourni ou le flag explicite
    // du calendrier ouvre une publication existante.
    const publicationMode = (options.publicationId !== undefined
      && options.publicationId !== null
      && options.publicationId !== '')
      || options.isExistingPublication === true;
    this.publicationId = publicationMode ? (options.publicationId ?? options.entryId ?? null) : null;
    this.calendarEntryId = options.calendarEntryId !== undefined
      ? options.calendarEntryId
      : (publicationMode ? null : (options.entryId ?? null));
    this.entryId = options.entryId ?? null; // compatibilité (tests/anciens callers)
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
    this.formatEditor = null; // Compositeur minimal (texte superposé)
    this.adjustEditor = null; // PublisherPostEditor (recadrage / réorganisation)
    this.musicStep = null; // Étape Musique (Story)
    this.storyPlatforms = ['instagram', 'facebook']; // Destinations Story : Instagram, Facebook ou les deux
    this.publishPlatforms = ['instagram', 'facebook']; // Destinations Publication/Reel : même sélecteur que la Story
    this.currentStep = 'media';
    this.loading = false;
    this.error = null;
    // A02 : un échec de chargement est bloquant — on n'affiche jamais un
    // brouillon vierge à la place d'une publication introuvable.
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
    try {
      // Charger le brouillon existant ou en créer un nouveau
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
        this._notifyServerDraftFallback('Création du brouillon');
      } else {
        await this._restoreOrResetDraft();
        this._notifyServerDraftFallback('Création du brouillon');
      }

      // Appliquer les médias pré-sélectionnés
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
    } catch (error) {
      if (!this.loadError) {
        this._setLoadError(`Ouverture du Publisher impossible : ${errorLabel(error)}.`);
      }
    }
  }

  /** A01 : rend visible l'erreur serveur tout en conservant le repli local. */
  _notifyServerDraftFallback(action = 'Création du brouillon') {
    const serverError = publisherDraftService.serverDraftError;
    if (!serverError) return;
    this._queueError(serverDraftErrorLabel(serverError, action));
  }

  /** Erreur bloquante de chargement : aucune publication vierge affichée. */
  _setLoadError(message) {
    this.error = message;
    this._pendingError = null;
    this.loadError = true;
    if (this.element) this.render();
  }

  /** Erreur non bloquante : rendue dans l'alerte du Publisher. */
  _queueError(message) {
    this.error = message;
    if (this._shellRendered && this.element && !this.loadError) this._showError(message);
    else this._pendingError = message;
  }

  /**
   * Reprend le brouillon local persisté s'il contient des données,
   * sinon en crée un propre pour le format demandé.
   * Ne jamais écraser un brouillon en cours.
   */
  async _restoreOrResetDraft() {
    const draft = publisherStore.draft;
    const caption = draft.caption || {};
    const hasData = (draft.media && draft.media.length > 0)
      || !!(caption.title || caption.content || caption.hashtags)
      || !!(draft.design && Object.keys(draft.design).length > 0);

    if (!hasData) {
      // Nouveau brouillon : créer un brouillon serveur standalone (Lot 0 A01).
      // Le store local est réinitialisé puis le contenu sauvegardé dessus via
      // la création serveur déjà liée au service.
      await publisherDraftService.createBlank(this.format);
    } else if (draft.format !== this.format) {
      // Le store local peut conserver l'ID d'un SportPublication alors que le
      // format demandé est Story (ou inversement) : détacher le brouillon
      // serveur avant de changer le format, sinon musique et publication
      // utiliseraient le mauvais type de brouillon.
      publisherDraftService.prepareFormat(this.format);
      publisherStore.draft.id = null;
      publisherStore.draft.status = 'draft';
      publisherStore.setFormat(this.format);
      // Le format conditionne la sélection : limiter le nombre et les types
      // de médias autorisés pour le nouveau format.
      this._enforceFormatLimits();
    } else {
      // Simule une notification pour resynchroniser la page sur l'état restauré
      publisherStore._notify();
    }
  }

  /**
   * Le format de publication conditionne la sélection : le nombre de médias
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
      // Le service met à jour le store
    } catch (error) {
      this._setLoadError(`Ouverture de l'entrée de calendrier impossible : ${errorLabel(error)}.`);
    }
  }

  async _loadFromGarmin() {
    // A03 : un lien ?garmin=<id> impose Story, même si un brouillon Post existe
    // déjà dans le store local (sans quoi l'UI resterait sur le format post).
    if (publisherStore.draft.format !== 'story') publisherStore.setFormat('story');
    // Pour l'instant, on attend la sélection de photos via le MediaPicker
    // Le MediaPicker émettra un événement pmp:garmin-select
    publisherStore.setGarmin(this.garminActivityId, {}, []);

    // Lot 0 (A03) : charger les photos suggérées pour l'activité Garmin au lieu
    // d'ignorer le résultat — la sélection part des suggestions de l'activité.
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
      // A03 : l'erreur doit être visible, pas seulement dans la console.
      console.warn('[Publisher] Suggestions Garmin indisponibles :', errorDetail(error));
      this._queueError(`Suggestions Garmin indisponibles pour l'activité ${this.garminActivityId} : ${errorLabel(error)}.`);
    }
  }

  _jumpToPublishIfReady() {
    try {
      const draft = publisherStore.getState?.().draft || publisherStore.draft || {};
      const design = draft.design || draft.design_json || {};
      const montage = design.montage || {};
      const cvStatus = draft.companion_video_status || design?.companion_video?.status || montage?.status;
      const hasMontage = !!(cvStatus === 'ready' || montage?.status === 'ready' || (montage?.photos || []).length >= 2 || (montage?.scenes || []).length >= 2);
      if (hasMontage) {
        const steps = this._config().steps;
        const last = steps[steps.length - 1] || 'publish';
        publisherStore.setStep(last);
      }
    } catch (_) {}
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
      // Le service met à jour le store
      // Si un montage/vid?o est d?j? pr?t, ouvrir directement sur la derni?re page
      this._jumpToPublishIfReady();
      // Rafra?chir le media picker si on est sur l'?tape media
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
    // Le wizard vierge ne doit jamais être pris pour la publication demandée.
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

    // Écouter les événements Garmin du MediaPicker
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
          <div class="publisher-header-right"></div>
        </div>
        <div class="publisher-progress" data-progress>
          <div class="publisher-progress-track" data-progress-track></div>
          <div class="publisher-progress-label" data-progress-label></div>
        </div>
      </header>

      <main class="publisher-main" data-main>
        <!-- A01/A02/A03 : les erreurs sont rendues ici, pas seulement en console -->
        <div class="publisher-alerts" data-alerts role="status" aria-live="polite"></div>
        <!-- Contenu dynamique par étape -->
        <div class="publisher-step-content" data-step-content></div>
      </main>

      <footer class="publisher-footer" data-footer>
        <div class="publisher-footer-left">
          <button type="button" class="publisher-btn publisher-btn-ghost" data-action="prev-step" disabled>Précédent</button>
        </div>
        <div class="publisher-footer-center">
          <span class="publisher-save-status" data-save-status aria-live="polite"></span>
        </div>
        <div class="publisher-footer-right">
          <button type="button" class="publisher-btn publisher-btn-primary" data-action="next-step" disabled>Suivant</button>
        </div>
      </footer>

      <!-- Modales -->
      <div class="publisher-modals" data-modals></div>
    `;
  }

  /** Écran d'erreur bloquante : pas de wizard vierge sur un 404. */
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
        <div class="publisher-empty">Aucune publication à afficher.</div>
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
    // L'aperçu musical est un <audio> détaché du DOM : remplacer le contenu
    // de l'étape ne suffit pas à couper le son. Détruire le composant sortant
    // appelle _stopPreview() et désabonne son écoute du store.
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
        return '<div class="publisher-empty">Étape inconnue</div>';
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
      showGarmin: !(publisherStore.draft?.garmin?.activityId || this.garminActivityId),
      onFormatChange: (nextFormat) => this._switchFormat(nextFormat),
      onSelectionChange: (ids) => this._onMediaSelectionChange(ids),
      onComplete: async () => {
        if (this._linkingGarmin) return;
        const state = publisherStore.getState();
        const hasMedia = (state.draft.media?.length || 0) >= (FORMAT_CONFIG.post?.minMedia || 1);
        const garminId = state.draft.garminActivityId;
        if (this.format === 'post' && garminId && hasMedia) {
          this._linkingGarmin = true;
          try {
            await publisherDraftService.linkGarminActivity(garminId, 'post');
          } catch (error) {
            console.error('[Publisher] Link Garmin activity failed:', error);
            this._showError(`Impossible de lier l'activité Garmin : ${errorLabel(error)}`);
            this._linkingGarmin = false;
            return;
          }
          this._linkingGarmin = false;
        }
        if (publisherStore.getState().ui.currentStep === 'media') {
          publisherStore.nextStep();
        }
      },
      onCancel: () => this._goBack(),
    });
    // Réinitialiser le flag de restauration à chaque remontée sur l'étape media
    this._mediaRestored = false;
    try {
      this.mediaPicker.mount(host);
    } catch (e) {
      console.error('[Publisher] Media picker mount failed:', e);
    }
  }

  _mountAdjustEditor() {
    const host = this.element.querySelector('[data-adjust-host]');
    // Recadrage / réorganisation des médias (post, carousel, reel, story)
    if (this.adjustEditor) {
      this.adjustEditor.destroy();
      this.adjustEditor = null;
    }
    // Diagnostique : si le draft est vide alors que le picker a une sélection,
    // on restaure les médias depuis le picker avant de monter l'éditeur.
    // Cela couvre le cas où addMedia n'a pas persisté dans le draft.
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
        // Insertion directe dans le draft + un seul _notify pour éviter la boucle
        // avec _subscribeStore du MediaPicker (qui recrée selectedIds depuis draft.media).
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

    // Story/Reel/Post partagent le compose minimal (overlay/stickers/stats).
    if (this.format !== 'story' && this.format !== 'reel' && this.format !== 'post') {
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
    const studioDraftId = this.format !== 'story'
      && publisherDraftService.currentDraftType === 'studio'
      ? publisherDraftService.currentDraftId
      : null;
    this.musicStep = createPublisherMusicStep({
      // Un ID présent dans le store peut venir d'un SportPublication : ne jamais
      // l'envoyer à l'endpoint audio-proposals Story. Seul l'ID du service,
      // explicitement en mode Story/Studio, est utilisable ici.
      publicationId: storyDraftId || studioDraftId,
      draftType: storyDraftId ? 'story' : (studioDraftId ? 'studio' : null),
    });
    this.musicStep.mount(host);
  }

  /**
   * Déclenchement post-sélection : quand l'étape Musique est déjà montée (retour
   * sur les médias puis nouvelle sélection), la présélection IA repart sur les
   * photos retenues. Au premier montage, c'est `_suggestInitialMusic()` qui s'en
   * charge à partir des médias du brouillon : aucun second appel n'est émis.
   * Les protections (choix explicite, retrait, résultat tardif, limite IA) restent
   * portées par le MusicStep.
   */
  _onMediaSelectionChange(ids) {
    const selectedIds = Array.isArray(ids) ? ids.map((id) => String(id)) : [];
    if (!['story', 'reel', 'post', 'carousel'].includes(this.format) || selectedIds.length === 0) return;
    if (this.musicStep) {
      this.musicStep.suggestForPhotoIds(selectedIds).catch(() => {});
    }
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
      return { canPublish: false, label: 'Aucune slide — revenez à « Composer ».' };
    }
    if (storySlidesReady(design)) {
      return { canPublish: true, label: `${slideCount} slide(s) exportée(s), prête(s).` };
    }
    // Le pipeline final exporte les slides non préparées avant publication.
    return { canPublish: true, label: `${slideCount} slide(s) à exporter à la publication.` };
  }

  _mountPublish() {
    const host = this.element.querySelector('[data-publish-host]');
    const storyStatus = this.format === 'story' ? this._storyPublishStatus() : null;
    // Lot 3.3 (A/C/D) : destination (Instagram/Facebook) partagée pour tous les
    // formats publiables, Story comprise — même machine Story/Publication.
    const publishPlatforms = this._selectedPublishPlatforms();
    const draft = publisherStore.draft;
    const caption = draft.caption || {};
    const shortCaption = (value) => value
      ? `${this._esc(String(value).substring(0, 50))}${String(value).length > 50 ? '…' : ''}`
      : '—';
    host.innerHTML = `
      <div class="publisher-publish">
        <h2>Prêt à publier</h2>
        <div class="publisher-publish-summary">
          ${storyStatus ? `
          <div class="publisher-publish-item">
            <label>Rendu Story</label>
            <span>${this._esc(storyStatus.label)}</span>
          </div>` : ''}
          <div class="publisher-publish-item">
            <label>Destination</label>
            <span class="publisher-platforms" data-story-platforms>
              <label><input type="checkbox" value="instagram" ${publishPlatforms.includes('instagram') ? 'checked' : ''}> Instagram</label>
              <label><input type="checkbox" value="facebook" ${publishPlatforms.includes('facebook') ? 'checked' : ''}> Facebook</label>
            </span>
          </div>
          <div class="publisher-publish-item">
            <label>Compte Instagram</label>
            <span>${this._esc(caption.accountUsername || 'Compte configuré')}</span>
          </div>
          <div class="publisher-publish-item">
            <label>Format</label>
            <span>${this._config().icon} ${this._config().label}</span>
          </div>
          <div class="publisher-publish-item">
            <label>Médias</label>
            <span>${draft.media.length} média${draft.media.length > 1 ? 's' : ''}</span>
          </div>
          <div class="publisher-publish-item">
            <label>Légende</label>
            <span>${shortCaption(caption.title)}</span>
          </div>
          <div class="publisher-publish-item">
            <label>Hashtags</label>
            <span>${shortCaption(caption.hashtags)}</span>
          </div>
          ${draft.garmin.activityId ? `
            <div class="publisher-publish-item">
              <label>Activité Garmin</label>
              <span>#${this._esc(draft.garmin.activityId)}</span>
            </div>
          ` : ''}
        </div>
        <div class="publisher-publish-actions" style="gap:8px;flex-wrap:wrap;">
          <button type="button" class="publisher-btn publisher-btn-secondary" data-action="edit-content">Modifier</button>
          <button type="button" class="publisher-btn publisher-btn-success" data-action="publish-final" ${(storyStatus && !storyStatus.canPublish) ? 'disabled' : ''}>Valider et publier</button>
        </div>
        <div id="publisher-montage-panel" class="publisher-montage-panel" style="display:block;margin-top:12px;padding:12px;border:1px solid #ddd;border-radius:8px;">
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:space-between;">
            <div>
              <strong>Montage vidéo</strong>
              <div style="font-size:12px;color:#666;">Photos → vidéo 9:16, 3 s/photo, stats auto, fondu. La vidéo se régénère automatiquement si vous changez les photos ou le texte.</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
              <a id="montage-preview-link" class="publisher-btn publisher-btn-secondary" href="#" target="_blank" rel="noopener" style="display:none;">Aperçu vidéo</a>
              <button type="button" id="montage-regenerate-btn" class="publisher-btn publisher-btn-secondary">Régénérer la vidéo</button>
            </div>
          </div>
          <div id="montage-status" style="margin-top:8px;font-size:12px;color:#555;">Préparation automatique…</div>
          <div style="margin-top:6px;font-size:11px;color:#777;">Pour modifier : changez les médias ou la légende puis revenez ici (régénération auto), ou cliquez sur « Régénérer la vidéo ».</div>
          <div id="montage-scenes" style="margin-top:8px;display:none;gap:8px;flex-wrap:wrap;"></div>
          <pre id="montage-plan" style="margin-top:8px;max-height:220px;overflow:auto;font-size:11px;background:#f7f7f7;padding:8px;display:none;"></pre>
        </div>
      </div>
    `;
    host.querySelector('[data-action="edit-content"]').addEventListener('click', () => publisherStore.setStep('media'));
    host.querySelector('[data-action="publish-final"]').addEventListener('click', () => this._publish());
    const regenBtn = host.querySelector('#montage-regenerate-btn');
    if (regenBtn) regenBtn.addEventListener('click', async () => {
      const status = this.element?.querySelector('#montage-status');
      if (status) status.textContent = 'Régénération demandée…';
      this._montageAutoKey = null;
      await this._montageRender(true);
    });
    // Auto-montage: declenche automatiquement (pas d'action manuelle)
    this._autoMontageMaybe();
    host.querySelectorAll('[data-story-platforms] input').forEach((input) => {
      input.addEventListener('change', () => {
        this.storyPlatforms = [...host.querySelectorAll('[data-story-platforms] input:checked')]
          .map((element) => element.value);
      });
    });
  }

  _bindEvents() {
    // Header
    this.element.querySelector('[data-action="back"]').addEventListener('click', () => this._goBack());

    // Sélecteur de format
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
    this.element.querySelector('[data-action="next-step"]').addEventListener('click', () => {
      const nextBtn = this.element.querySelector('[data-action="next-step"]');
      this._navLock(async () => {
        this._saveCompose();
        // Garde-fou: le backend refuse une publication Studio sans contenu.
        if (this.currentStep === 'caption') {
          const caption = publisherStore.draft?.caption || {};
          const content = String(caption.content || '').trim();
          if (!content) {
            this._showError('Ajoutez du contenu avant de continuer (la publication ne peut pas \u00eatre vide).');
            return;
          }
        }
        // Sauvegarder le design du Studio avant de quitter l'\u00e9tape compose (best effort, ne bloque pas la navigation)
        if (this.currentStep === 'compose' && this.formatEditor?.save) {
          try {
            nextBtn.disabled = true;
            nextBtn.textContent = 'Enregistrement\u2026';
            await this.formatEditor.save();
          } catch (error) {
            console.warn('[Publisher] Compose save failed:', error);
            const msg = String(error?.message || error?.detail || error || '');
            this._setSaveStatus('Sauvegard\u00e9 localement', 'warn');
            this._showToast(msg.includes('429')
              ? 'Sauvegarde momentan\u00e9ment limit\u00e9e (429). Contenu conserv\u00e9 localement, tu peux continuer.'
              : `Sauvegarde compose locale : ${msg.slice(0, 120)}`);
          } finally {
            nextBtn.textContent = 'Suivant';
            nextBtn.disabled = false;
          }
        }
        // Sauvegarde automatique du brouillon à chaque clic sur Suivant (best effort, ne bloque pas la navigation)
        try {
          nextBtn.disabled = true;
          nextBtn.textContent = 'Enregistrement…';
          await this._persistDraft({ silent: true, throwOnError: false });
          const srvErr = publisherDraftService.serverDraftError;
          const noServerId = !publisherDraftService.currentDraftId && publisherDraftService.currentDraftType !== 'story';
          if (srvErr || noServerId) {
            const detail = (srvErr && (srvErr.detail || srvErr.message)) ? String(srvErr.detail || srvErr.message).slice(0, 140) : '';
            this._setSaveStatus('Sauvegardé localement', 'warn');
            this._showToast(detail
              ? `Brouillon local uniquement : ${detail}`
              : 'Brouillon conservé localement (sauvegarde serveur en attente)');
          }
        } catch (error) {
          console.warn('[Publisher] Autosave on next failed:', error);
          const detail = String(error?.message || error || '').slice(0, 140);
          this._setSaveStatus('Sauvegardé localement', 'warn');
          this._showToast(detail ? `Brouillon local uniquement : ${detail}` : 'Brouillon conservé localement (sauvegarde serveur indisponible)');
        } finally {
          nextBtn.textContent = 'Suivant';
          nextBtn.disabled = false;
        }
        publisherStore.nextStep();
      }).catch((err) => {
        console.error('[Publisher] Next step failed:', err);
        this._showError(err?.message || "Impossible de passer \u00e0 l'\u00e9tape suivante.");
      });
    });

    // Fermer le menu de format si on clique ailleurs
    this.element.addEventListener('click', () => this._toggleFormatMenu(false));
  }

  /** Sauvegarde le compose quel que soit le chemin de sortie de l'étape. */
  _saveCompose() {
    if (this.currentStep !== 'compose' || !this.formatEditor?.save) return;
    try {
      this.formatEditor.save();
    } catch (error) {
      console.error('[Publisher] sauvegarde du compose impossible', error);
    }
  }

  /**
   * Verrou anti double-transition : un second clic rapproché pendant que
   * l'étape change est ignoré. Si l'étape n'a pas bougé (rien à faire),
   * le verrou est relâché immédiatement. Supporte les fonctions async.
   */
  _navLock(fn) {
    // Toujours renvoyer une promesse : les appelants enchaînent `.catch()`.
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
      // Publisher embarqué (ex : calendrier) : changer de format sur place,
      // sans quitter le contexte courant. Le brouillon serveur courant porte le
      // format précédent : le détacher ET poser la nouvelle intention (Story ou
      // Studio) pour que la sauvegarde/publish créent le bon type de brouillon.
      publisherDraftService.prepareFormat(format);
      // L'ID du SportPublication resté dans le store serait sinon envoyé à
      // l'endpoint audio-proposals Story (404) puis réutilisé comme ID Story.
      publisherStore.draft.id = null;
      publisherStore.draft.status = 'draft';
      this._renderedStep = null; // force le remontage avec les nouvelles règles
      publisherStore.setFormat(format);
      this.format = format;
      this._enforceFormatLimits();
      this._updateFormatSelector();
      return;
    }
    this.router.navigate(`/publisher/${format}`);
  }

  /** Met à jour le libellé et l'état actif du sélecteur de format (header). */
  _autoSuggestFormatFromMedia() {
    if (this.format === 'story') return;
    const draft = publisherStore.getState().draft;
    const media = draft?.media || [];
    const count = media.length;
    const hasVideo = media.some(m => (m?.media_type || m?.type || '').toLowerCase().includes('video'));
    const design = draft?.design || {};
    const montage = design?.montage || {};
    const cvStatus = draft?.companion_video_status || draft?.companion_video?.status || montage?.status;
    const montageReady = cvStatus === 'ready'
      || (this.element?.querySelector('#montage-status')?.textContent || '').includes('Vidéo prête');
    let next = null;
    if (montageReady && this.format !== 'reel') next = 'reel';
    else if (hasVideo && count === 1 && this.format === 'post') next = 'reel';
    else if (count > 1 && this.format === 'post') next = 'carousel';
    else if (count === 1 && this.format === 'carousel' && !hasVideo) next = 'post';
    if (!next || next === this.format) return;
    if (this.onBack) { this._switchFormat(next); return; }
    // Mode standalone: mise à jour locale sans navigation.
    this._saveCompose();
    publisherDraftService.prepareFormat(next);
    publisherStore.draft.id = null;
    publisherStore.draft.status = 'draft';
    this._renderedStep = null;
    publisherStore.setFormat(next);
    this.format = next;
    this._enforceFormatLimits();
    this._updateFormatSelector();
  }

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
      label.textContent = `${idx + 1}/${config.steps.length} · ${meta.label}`;
    }
  }

  /** Masque le header/le footer selon l'étape (chrome unifié). */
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

  _setSaveStatus(text, kind = 'info') {
    const el = this.element?.querySelector('[data-save-status]');
    if (!el) return;
    el.textContent = text || '';
    el.dataset.kind = kind;
  }

  async _persistDraft({ silent = false, throwOnError = false } = {}) {
    this._saveCompose();
    this._setSaveStatus('Enregistrement…', 'pending');
    const draft = publisherStore.draft;
    if (!publisherDraftService.currentDraftId && publisherDraftService.currentDraftType === 'story') {
      // Brouillon local : Story standalone pas encore creee cote serveur.
      this._setSaveStatus('Sauvegard\u00e9 localement', 'warn');
      if (!silent) this._showToast('Brouillon sauvegard\u00e9 localement');
      return publisherStore.getState().draft;
    }
    await publisherDraftService.save({
      caption: draft.caption,
      media: draft.media,
      design: draft.design,
      music: draft.music,
    });
    if (publisherDraftService.serverDraftError) {
      const msg = serverDraftErrorLabel(
        publisherDraftService.serverDraftError,
        'Sauvegarde serveur indisponible',
      );
      this._queueError(msg);
      this._setSaveStatus('Sauvegard\u00e9 localement', 'warn');
      if (!silent) this._showToast(`Brouillon conserv\u00e9 localement : ${msg}`);
      if (throwOnError) {
        // Ne pas bloquer si c'est seulement un fallback local (contenu conserve localement).
        // On bloque uniquement quand il n'y a aucun brouillon serveur exploitable.
        if (!publisherDraftService.currentDraftId) throw new Error(msg);
      }
      return publisherStore.getState().draft;
    }
    this._setSaveStatus('Sauvegard\u00e9', 'ok');
    if (!silent) this._showToast('Brouillon sauvegard\u00e9');
    return publisherStore.getState().draft;
  }

  async _saveDraft() {
    try {
      await this._persistDraft({ silent: false, throwOnError: false });
    } catch (error) {
      this._showError(error.message);
    }
  }

  /**
   * Suite d'un POST « queued » : vérifie le vrai résultat Meta avant de
   * considérer la publication terminée. Retourne true seulement si le
   * brouillon local peut être effacé.
   */
  async _pollPublishOutcome(jobIds) {
    const button = () => this.element?.querySelector?.('[data-action="publish-final"]');
    if (!jobIds?.length || typeof publisherDraftService.waitForPublishJobs !== 'function') return true;
    const btn = button();
    if (btn) btn.textContent = 'Vérification…';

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
      // redevient « Vérifier le statut » : aucun nouvel enfilement possible.
      this._pendingPublishJobIds = jobIds;
      const waitingBtn = button();
      if (waitingBtn) {
        waitingBtn.disabled = false;
        waitingBtn.textContent = 'Vérifier le statut';
      }
      this._showToast('Traitement en cours · vérifiez le statut dans un instant');
      return false;
    }
    this._pendingPublishJobIds = null;
    const labels = { instagram: 'Instagram', facebook: 'Facebook' };
    const platforms = this._selectedPublishPlatforms();
    const targets = (platforms.length ? platforms : ['instagram']).map((key) => labels[key] || key);
    this._showToast(`Publié sur ${targets.join(' + ')} !`);
    return true;
  }

  /**
   * Persiste les job IDs en attente puis quitte l'étape pour laisser le
   * Community Manager suivre la publication en arrière-plan (bannière de
   * statut côté calendrier).
   */
  _queuePublishForCommunityManager(jobIds) {
    try {
      sessionStorage.setItem('forgeai.publishJobs', JSON.stringify({ jobIds: jobIds || [], at: Date.now() }));
    } catch { /* stockage indisponible : le suivi CM ne pourra pas relancer */ }
  }

  _selectedStoryPlatforms() {
    const inputs = [...(this.element?.querySelectorAll?.('[data-story-platforms] input[type="checkbox"]') || [])];
    const checked = inputs
      .filter((input) => input.checked)
      .map((input) => input.value)
      .filter((value) => value === 'instagram' || value === 'facebook');
    if (checked.length) return checked;
    if (inputs.length === 0) return (this.storyPlatforms || ['instagram', 'facebook']);
    return [];
  }

  /**
   * Lot 3 (adaptation Publication/Reel via le parcours Story validé) : même
   * sélecteur de destination (Instagram/Facebook) que la Story, lues au clic
   * « Publier ». Publication et Reel réutilisent donc la même logique de cible
   * que la Story validée.
   */
  _selectedPublishPlatforms() {
    const inputs = [...(this.element?.querySelectorAll?.('[data-story-platforms] input[type="checkbox"]') || [])];
    const checked = inputs
      .filter((input) => input.checked)
      .map((input) => input.value)
      .filter((value) => value === 'instagram' || value === 'facebook');
    if (checked.length) return checked;
    if (inputs.length === 0) {
      const fallback = this.storyPlatforms || this.publishPlatforms;
      return Array.isArray(fallback) && fallback.length ? fallback : ['instagram', 'facebook'];
    }
    return [];
  }

  _montageCollectSelectedPhotoIds() {
    const ids = [];
    const push = (v) => { const n = Number(v); if (Number.isFinite(n) && n > 0 && !ids.includes(n)) ids.push(n); };
    const draft = (typeof publisherStore !== 'undefined' && publisherStore?.getState) ? publisherStore.getState()?.draft : null;
    // brouillon/store
    const media = draft?.media || draft?.mediaItems || draft?.selectedMedia || [];
    for (const m of media) push(m?.photo_id ?? m?.photoId ?? m?.id);
    const slides = draft?.slides || [];
    for (const s of slides) push(s?.photo_id ?? s?.photoId ?? s?.id);
    // sélection DOM (fallback)
    this.element?.querySelectorAll?.('[data-photo-id].selected, [data-media-id].selected, input[type="checkbox"][data-photo-id]:checked')?.forEach((el) => {
      push(el.dataset.photoId || el.dataset.mediaId || el.value);
    });
    // photo principale
    push(draft?.photo_id ?? draft?.photoId ?? this.photoId);
    return ids;
  }

  _montageGetConfigFromUI() {
    const style = this.element?.querySelector('#montage-style')?.value || 'cinematique';
    const format = this.element?.querySelector('#montage-format')?.value || 'reel_9_16';
    const duration = Number(this.element?.querySelector('#montage-duration')?.value || 30);
    const bpmRaw = this.element?.querySelector('#montage-bpm')?.value;
    const bpm = bpmRaw ? Number(bpmRaw) : null;
    return { style, format, duration, bpm };
  }

  _montageRenderScenes(scenes) {
    const host = this.element?.querySelector('#montage-scenes');
    if (!host) return;
    host.innerHTML = '';
    (scenes || []).forEach((sc, idx) => {
      const el = document.createElement('div');
      el.className = 'montage-scene-item';
      el.draggable = true;
      el.dataset.index = String(idx);
      el.dataset.photoId = String(sc.photo_id);
      el.style.cssText = 'padding:6px 8px;border:1px solid #ccc;border-radius:6px;background:#fff;cursor:grab;font-size:12px;min-width:90px;';
      el.innerHTML = `<div><strong>#${idx + 1}</strong> photo ${sc.photo_id}</div><div style="color:#666">${sc.role || ''} ? ${sc.motion || ''}</div>`;
      el.addEventListener('dragstart', (e) => { e.dataTransfer?.setData('text/plain', String(idx)); el.style.opacity='0.4'; });
      el.addEventListener('dragend', () => { el.style.opacity='1'; });
      el.addEventListener('dragover', (e) => { e.preventDefault(); });
      el.addEventListener('drop', (e) => {
        e.preventDefault();
        const from = Number(e.dataTransfer?.getData('text/plain'));
        const to = Number(el.dataset.index);
        if (!Number.isFinite(from) || !Number.isFinite(to) || from === to) return;
        const arr = [...(this._montageScenes || [])];
        const [moved] = arr.splice(from, 1);
        arr.splice(to, 0, moved);
        this._montageScenes = arr.map((s, i) => ({...s, order: i}));
        this._montageRenderScenes(this._montageScenes);
        this._montageSaveOrder();
      });
      host.appendChild(el);
    });
  }

  async _montageSaveOrder() {
    const pubId = this.publicationId;
    if (!pubId || !this._montageScenes?.length) return;
    const photos = this._montageScenes.map(s => Number(s.photo_id)).filter(Boolean);
    const { style, format, duration, bpm } = this._montageGetConfigFromUI();
    await fetch(`/community-manager/studio/draft/${pubId}/montage`, {method:'PUT', headers:{'Content-Type':'application/json','Accept':'application/json'}, credentials:'include', body: JSON.stringify({photos, order_locked: true, style_preset: style, format, duration_target_s: duration, bpm: bpm || undefined, scenes: this._montageScenes})}).catch(() => {});
    const status = this.element?.querySelector('#montage-status');
    if (status) status.textContent = 'Ordre des scènes enregistré.';
  }

  async _montageEnsurePublicationId() {
    if (this.publicationId) return this.publicationId;
    const status = this.element?.querySelector('#montage-status');
    try {
      const photos = this._montageCollectSelectedPhotoIds();
      const body = {
        title: this.draft?.caption?.title || this.draft?.title || 'Montage cinématique',
        content: this.draft?.caption?.description || this.draft?.content || '',
        photo_id: photos[0] || null,
        visual_type: 'photo',
        styles: []
      };
      if (status) status.textContent = 'Création du brouillon studio…';
      const res = await fetch('/community-manager/studio/draft', {
        method: 'POST',
        headers: {'Content-Type':'application/json','Accept':'application/json'},
        credentials: 'include',
        body: JSON.stringify(body)
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || 'Création du brouillon impossible');
      const id = data?.id || data?.publication_id || data?.draft?.id;
      if (!id) throw new Error('ID brouillon manquant');
      this.publicationId = id;
      return id;
    } catch (e) {
      if (status) status.textContent = `Erreur: ${e.message || e}`;
      return null;
    }
  }

  async _montageUseSelection() {
    const pubId = await this._montageEnsurePublicationId();
    const status = this.element?.querySelector('#montage-status');
    if (!pubId) { if (status) status.textContent = 'Aucune publication (brouillon) associée.'; return; }
    const photos = this._montageCollectSelectedPhotoIds();
    if (!photos.length) { if (status) status.textContent = 'Aucune photo sélectionnée dans le brouillon.'; return; }
    const { style, format, duration, bpm } = this._montageGetConfigFromUI();
    await fetch(`/community-manager/studio/draft/${pubId}/montage`, {method:'PUT', headers:{'Content-Type':'application/json','Accept':'application/json'}, credentials:'include', body: JSON.stringify({photos, style_preset: style, format, duration_target_s: duration, bpm: bpm || undefined, status:'draft'})});
    if (status) status.textContent = `${photos.length} photo(s) synchronisées depuis la sélection.`;
  }

  async _montageAnalyze() {
    const pubId = await this._montageEnsurePublicationId();
    const status = this.element?.querySelector('#montage-status');
    const plan = this.element?.querySelector('#montage-plan');
    if (!pubId) { if (status) status.textContent = 'Aucune publication (brouillon) associée.'; return; }
    const { style, format, duration, bpm } = this._montageGetConfigFromUI();
    try {
      if (status) status.textContent = 'Analyse en cours?';
      const photos = this._montageCollectSelectedPhotoIds();
      await fetch(`/community-manager/studio/draft/${pubId}/montage`, {method:'PUT', headers:{'Content-Type':'application/json','Accept':'application/json'}, credentials:'include', body: JSON.stringify({style_preset: style, format, duration_target_s: duration, bpm: bpm || undefined, status:'draft', ...(photos.length ? {photos} : {})})});
      const res = await fetch(`/community-manager/studio/draft/${pubId}/montage/analyze`, {method:'POST', headers:{'Accept':'application/json'}, credentials:'include'});
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || 'Analyse impossible');
      this._montageScenes = data.montage?.scenes || [];
      this._montageRenderScenes(this._montageScenes);
      if (status) status.textContent = `Plan proposé (${this._montageScenes.length} scènes). Glisse-dépose pour réordonner.`;
      if (plan) { plan.style.display='block'; plan.textContent = JSON.stringify(data.montage, null, 2); }
    } catch (e) { if (status) status.textContent = `Erreur: ${e.message || e}`; }
  }

  async _montageSaveDraftForRender() {
    if (publisherDraftService.currentDraftType === 'story') return;
    const draft = publisherStore.draft || {};
    // Persist caption/media/design/music so the render uses the latest user changes.
    await publisherDraftService.save({
      caption: draft.caption,
      media: draft.media,
      design: draft.design,
      music: draft.music,
    });
    // Keep local publicationId in sync if save created/loaded one.
    if (publisherDraftService.currentDraftId && !this.publicationId) {
      this.publicationId = publisherDraftService.currentDraftId;
    }
  }

  async _montageRender() {
    const pubId = await this._montageEnsurePublicationId();
    const status = this.element?.querySelector('#montage-status');
    if (!pubId) { if (status) status.textContent = 'Aucune publication (brouillon) associée.'; return; }
    const { style, format, duration, bpm } = this._montageGetConfigFromUI();
    try {
      if (status) status.textContent = 'Sauvegarde des modifications…';
      await this._montageSaveDraftForRender();
      const resolvedPubId = publisherDraftService.currentDraftId || pubId || this.publicationId;
      if (status) status.textContent = 'Sauvegarde du plan…';
      const photos = (this._montageScenes?.length ? this._montageScenes.map(s => Number(s.photo_id)).filter(Boolean) : this._montageCollectSelectedPhotoIds());
      await fetch(`/community-manager/studio/draft/${resolvedPubId}/montage`, {method:'PUT', headers:{'Content-Type':'application/json','Accept':'application/json'}, credentials:'include', body: JSON.stringify({style_preset: style, format, duration_target_s: duration, bpm: bpm || undefined, status:'rendering', ...(photos.length ? {photos, order_locked: !!this._montageScenes?.length} : {}), ...(this._montageScenes?.length ? {scenes: this._montageScenes} : {})})});
      if (status) status.textContent = 'Rendu lancé…';
      const res = await fetch(`/community-manager/studio/draft/${resolvedPubId}/montage/render?force=true`, {method:'POST', headers:{'Accept':'application/json'}, credentials:'include'});
      const data = await res.json();
      if (!res.ok) throw new Error(data?.detail || 'Rendu impossible');
      if (status) status.textContent = `Rendu en cours (job ${data.job_id || ''})…`;
      this._pollMontageStatus(resolvedPubId);
    } catch (e) { if (status) status.textContent = `Erreur: ${e.message || e}`; }
  }

  async _ensureMontageReadyBeforePublish() {
    const draft = publisherStore.getState().draft || {};
    const media = draft.media || [];
    const photos = media.filter(m => (m?.media_type || m?.type || '').toLowerCase() !== 'video');
    const hasVideo = media.some(m => (m?.media_type || m?.type || '').toLowerCase().includes('video'));
    if (photos.length < 2 && !hasVideo) return; // image simple

    const btn = this.element?.querySelector?.('[data-action="publish-final"]');
    const status = this.element?.querySelector('#montage-status');
    const set = (msg) => { if (status) status.textContent = msg; if (btn) btn.textContent = msg; };

    const pubId = await this._montageEnsurePublicationId();
    if (!pubId) throw new Error('Impossible de préparer la publication automatiquement.');

    // D?clencher rendu si nécessaire
    let data = null;
    try {
      const res = await fetch(`/community-manager/studio/draft/${pubId}/montage`, {headers:{'Accept':'application/json'}, credentials:'include'});
      data = await res.json();
    } catch (_) {}
    let s = data?.companion_video_status || data?.montage?.status;
    if (s === 'failed' || s === 'error' || !s || s === 'none' || s === 'draft') {
      set('Préparation de la vidéo…');
      await this._montageRender(true);
      s = 'rendering';
    }

    // Attendre pr?t
    const deadline = Date.now() + 180000; // 3 min
    while (Date.now() < deadline) {
      try {
        const res = await fetch(`/community-manager/studio/draft/${pubId}/montage`, {headers:{'Accept':'application/json'}, credentials:'include'});
        const data2 = await res.json();
        const st = data2?.companion_video_status || data2?.montage?.status;
        if (st === 'ready') {
          const preview = this.element?.querySelector('#montage-preview-link');
          if (preview) { preview.style.display = 'inline-flex'; preview.href = `/community-manager/studio/draft/${pubId}/companion-video`; }
          if (status) status.textContent = 'Vidéo prête ?';
          if (btn) btn.textContent = 'Valider et publier';
          return;
        }
        if (st === 'failed' || st === 'error') {
          throw new Error(data2?.companion_video_error || 'Le montage vidéo a échoué.');
        }
        set('Montage en cours…');
      } catch (e) {
        if (String(e?.message || '').includes('montage vidéo a échoué')) throw e;
      }
      await new Promise(r => setTimeout(r, 3000));
    }
    throw new Error('Le montage prend trop de temps. Réessaie dans un instant.');
  }

  async _autoMontageMaybe() {
    const panel = this.element?.querySelector('#publisher-montage-panel');
    const status = this.element?.querySelector('#montage-status');
    const preview = this.element?.querySelector('#montage-preview-link');
    const draft = publisherStore.getState().draft || {};
    const media = draft.media || [];
    const photos = media.filter(m => (m?.media_type || m?.type || '').toLowerCase() !== 'video');
    const hasVideo = media.some(m => (m?.media_type || m?.type || '').toLowerCase().includes('video'));

    // Pas de montage si une seule photo/image et pas de vidéo
    if (photos.length < 2 && !hasVideo) {
      if (status) status.textContent = 'Aucun montage nécessaire (1 média).';
      if (preview) preview.style.display = 'none';
      return;
    }
    if (hasVideo && photos.length < 1) {
      if (status) status.textContent = 'Vidéo sélectionnée (montage auto non requis).';
      return;
    }

    const pubId = await this._montageEnsurePublicationId();
    if (!pubId) { if (status) status.textContent = 'Impossible de pr?parer le brouillon automatiquement.'; return; }

    const photoKey = this._montageCollectSelectedPhotoIds().join(',') || photos.map(p=>p.id||p.photo_id).join(',');
    const titleKey = (draft?.caption?.title || draft?.title || '').trim();
    const bodyKey = (draft?.caption?.content || draft?.content || '').trim().slice(0, 120);
    const music = draft?.music || {};
    const musicKey = [
      music.trackId || music.track_id || music.audio_id || '',
      music.url || music.download_url || music.preview_url || '',
      music.source || music.provider || '',
      music.mode || '',
      music.title || music.track_name || ''
    ].join('|');
    const montageKey = pubId + ':' + photoKey + ':' + titleKey + ':' + bodyKey + ':' + musicKey;

    try {
      const res = await fetch(`/community-manager/studio/draft/${pubId}/montage`, {headers:{'Accept':'application/json'}, credentials:'include'});
      const data = await res.json();
      const s = data?.companion_video_status || data?.montage?.status;
      const sameKey = this._montageAutoKey === montageKey;
      const firstOpen = typeof this._montageAutoKey === 'undefined';

      if (s === 'ready' && (sameKey || firstOpen)) {
        this._montageAutoKey = montageKey;
        if (preview) { preview.style.display = 'inline-flex'; preview.href = `/community-manager/studio/draft/${pubId}/companion-video`; }
        if (status) status.textContent = 'Vidéo prête';
        return;
      }
      if ((s === 'pending' || s === 'running' || s === 'rendering') && (sameKey || firstOpen)) {
        this._montageAutoKey = montageKey;
        if (status) status.textContent = `Montage en cours (${s})?`;
        this._pollMontageStatus(pubId);
        return;
      }
      // Images/textes modifi?s ou pas encore rendu -> r?g?n?rer automatiquement
      this._montageAutoKey = montageKey;
      await this._montageRender(true);
    } catch (e) {
      this._montageAutoKey = montageKey;
      await this._montageRender(true);
    }
  }

  async _pollMontageStatus(pubId) {
    if (this._montagePollPubId === pubId) return;
    this._montagePollPubId = pubId;
    const status = this.element?.querySelector('#montage-status');
    const preview = this.element?.querySelector('#montage-preview-link');
    const setPreview = (ready) => {
      if (!preview) return;
      preview.style.display = ready ? 'inline-flex' : 'none';
      preview.href = ready ? `/community-manager/studio/draft/${pubId}/companion-video` : '#';
    };
    const tick = async () => {
      try {
        const res = await fetch(`/community-manager/studio/draft/${pubId}/montage`, {headers:{'Accept':'application/json'}, credentials:'include'});
        const data = await res.json();
        const s = data?.companion_video_status || data?.montage?.status;
        if (status) status.textContent = `Statut montage: ${s || 'inconnu'}`;
        if (s === 'ready') { this._montagePollPubId = null; if (status) status.textContent = 'Vidéo prête ?'; setPreview(true); return; }
        if (s === 'failed' || s === 'error') { this._montagePollPubId = null; setPreview(false); if (status) status.textContent = `Échec: ${data?.companion_video_error || 'erreur'}`; return; }
        setPreview(false);
        setTimeout(tick, 4000);
      } catch (e) { if (status) status.textContent = `Erreur statut: ${e.message || e}`; }
    };
    setTimeout(tick, 3000);
  }

  async _publish() {
    const button = () => this.element?.querySelector?.('[data-action="publish-final"]');
    try {
      // Auto: s'assurer que le montage est prêt avant publication (si plusieurs photos)
      await this._ensureMontageReadyBeforePublish();
      // Des jobs déjà enfilement peuvent encore être en cours : reprendre le
      // polling au lieu de publier une deuxième fois.
      if (this._pendingPublishJobIds?.length) {
        const resumed = await this._pollPublishOutcome(this._pendingPublishJobIds);
        if (!resumed) return;
        publisherStore.clear();
        if (this.onBack) this.onBack();
        return;
      }

      // Garde-fou : une Story composée doit rester sur le pipeline Story. Sans
      // ce contrôle, un ancien ID Studio pouvait être republié en tant que
      // publication vide (`ValueError: Le contenu de la publication est vide`).
      if (this.format === 'story' && publisherDraftService.currentDraftType !== 'story') {
        throw new Error('Ce brouillon n’est pas une Story. Réouvrez le compose Story avant de publier.');
      }

      const btn = button();
      if (btn) {
        btn.disabled = true;
        btn.textContent = 'Publication…';
      }

      const platforms = this.format === 'story'
        ? this._selectedStoryPlatforms()
        : this._selectedPublishPlatforms();
      if (!platforms.length) {
        throw new Error('Sélectionnez au moins une destination (Instagram ou Facebook).');
      }
      this.storyPlatforms = platforms;

      // Préflight Meta : sans compte connecté, aucun job ne peut aboutir. On
      // laisse passer un échec de permissions sur l'endpoint de statut, mais on
      // bloque une absence de connexion avérée avec un message actionnable.
      if (platforms.includes('instagram')) {
        try {
          const connection = await getInstagramConnectionStatus();
          if (connection && connection.connected === false) {
            throw new Error("Instagram n'est pas connecté · connectez Meta dans Paramètres > Meta");
          }
        } catch (error) {
          if (/pas connecté|Paramètres > Meta/i.test(error?.message || '')) throw error;
        }
      }
      if (platforms.includes('facebook')) {
        try {
          const settings = await getMetaSettings();
          if (!settings?.facebook_page_id) {
            throw new Error("Page Facebook non configurée · renseignez le Facebook Page ID dans Paramètres > Meta");
          }
        } catch (error) {
          if (/Page Facebook non configurée/i.test(error?.message || '')) throw error;
        }
      }

      // Le sélecteur met à jour le store local. Persister les changements avant
      // l'appel de publication, qui travaille sur le brouillon côté serveur.
      const draft = publisherStore.draft;
      if (publisherDraftService.currentDraftType !== 'story') {
        // Lot 0 (A01) : save() crée le brouillon standalone serveur si besoin,
        // puis persiste le contenu (caption/médias/design) avant publication.
        await publisherDraftService.save({
          caption: draft.caption,
          media: draft.media,
          design: draft.design,
          music: draft.music,
        });
      }
      // A01 : ne pas annoncer une publication qui n'a jamais été envoyée
      // au serveur lorsque la création du brouillon a échoué (422).
      // Une Story standalone n'a pas encore d'ID : publish() crée son
      // StoryDraft serveur à partir des slides du Composer.
      if (publisherDraftService.serverDraftError
        || (publisherDraftService.currentDraftType !== 'story' && !publisherDraftService.currentDraftId)) {
        throw new Error(serverDraftErrorLabel(
          publisherDraftService.serverDraftError || { detail: 'aucun brouillon serveur' },
          'Publication impossible',
        ));
      }

      const result = await publisherDraftService.publish({ platforms });

      // Le backend met en file le job de publication : le résultat Meta arrive
      // plus tard. Ne pas annoncer une publication terminée trop tôt.
      const queued = result?.status === 'queued'
        || (Array.isArray(result?.jobs) && result.jobs.length > 0);
      if (!queued) {
        this._showToast('Publié avec succès !');
        publisherStore.clear();
        if (this.onBack) this.onBack();
        return;
      }

      this._showToast('Publication envoyée · traitement en cours');
      const jobIds = result?.job_id
        ? [result.job_id]
        : (Array.isArray(result?.jobs) ? result.jobs.map((job) => job.job_id).filter(Boolean) : []);
      this._pendingPublishJobIds = jobIds;
      const finished = await this._pollPublishOutcome(jobIds);
      const waiting = (this._pendingPublishJobIds?.length > 0);
      if (waiting) {
        // Publication en arrière-plan : persister les jobs puis quitter
        // immédiatement l'étape pour laisser le Community Manager suivre le
        // traitement (redirection vers le calendrier + bannière de statut).
        this._queuePublishForCommunityManager(jobIds);
        publisherStore.clear();
        if (this.onBack) this.onBack();
        else if (this.router?.navigate) this.router.navigate('/community-manager');
        return;
      }
      if (!finished) return;
      publisherStore.clear();
      if (this.onBack) this.onBack();
    } catch (error) {
      this._showError(error.message);
      const btn = button();
      if (btn) {
        btn.disabled = false;
        btn.textContent = 'Valider et publier';
      }
    }
  }

  /**
   * Génération de légende via l'endpoint réel
   * POST /community-manager/studio/draft/{id}/generate-text
   */
  async _handleAIRequest({ tone, length } = {}) {
    if (!publisherDraftService.currentDraftId) {
      throw new Error('Assistance IA disponible après création du brouillon depuis le calendrier.');
    }
    const res = await publisherDraftService.generateText({ tone, length });
    if (res && typeof res === 'object') {
      if (typeof res.title === 'string') publisherStore.updateCaption('title', res.title);
      if (typeof res.content === 'string') publisherStore.updateCaption('content', res.content);
      if (typeof res.hashtags === 'string') publisherStore.updateCaption('hashtags', res.hashtags);
    }
    return res;
  }

  async _onGarminSelect(activityId) {
    publisherStore.setGarmin(activityId, {}, []);
    this._showToast('Activité Garmin liée');
    if (this.format !== 'post') return;
    const hasMedia = (publisherStore.draft.media?.length || 0) >= (FORMAT_CONFIG.post?.minMedia || 1);
    if (!hasMedia) return;
    this._linkingGarmin = true;
    try {
      await publisherDraftService.linkGarminActivity(activityId, 'post');
      if (publisherStore.getState().ui.currentStep === 'media') {
        publisherStore.nextStep();
      }
    } catch (error) {
      console.error('[Publisher] Link Garmin activity failed:', error);
      this._showError(`Impossible de lier l'activité Garmin : ${errorLabel(error)}`);
    } finally {
      this._linkingGarmin = false;
    }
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
    alert.innerHTML = `<span>${this._esc(message)}</span><button data-dismiss aria-label="Fermer">✕</button>`;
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
