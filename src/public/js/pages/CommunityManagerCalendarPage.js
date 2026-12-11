/**
 * Community Manager Calendar Page - Refonte
 * Calendrier éditorial mensuel/hebdomadaire, écran principal du CM.
 */
import { api } from '../services/api.js';
import { authStore } from '../stores/auth.js';
import { confirmModal } from '../components/Modal.js';
import { renderLoadingState, renderErrorState, renderEmptyState } from '../components/DataState.js';
import {
  getMonthCalendar,
  getWeekCalendar,
  generateSuggestions,
  acceptSuggestion,
  refuseSuggestion,
  rescheduleSuggestion,
  updateCommunityManagerCalendarEntry,
  deleteCommunityManagerCalendarEntry,
  regenerateCommunityManagerHashtags,
  createStudioDraftFromCalendar,
  getStudioDraft,
  publishStudioDraft,
  validateStudioDraft,
  scheduleStudioDraft,
  getPublishJobStatus,
  regeneratePublicationContent,
  createStoryDraft,
  getSuggestedPhotosForActivity,
  deleteStudioDraft,
} from '../services/sportApi.js?v=21';
import { createStoryStudioPage } from './StoryStudioPage.js?v=3';
import { createCommunityPublisherPage } from './CommunityPublisherPage.js?v=52';

const MONTHS = [
  'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
  'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre',
];
const WEEK_DAYS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];

const CONTENT_TYPE_COLORS = {
  publication_sportive: '#2563eb', // bleu
  story_souvenir: '#7c3aed', // violet
  story_edito: '#0891b2', // cyan
  manuel: '#6b7280', // gris
};

const STATUS_COLORS = {
  brouillon: '#ef4444', // rouge
  pending: '#f59e0b', // orange
  accepted: '#3b82f6', // bleu
  refused: '#9ca3af', // gris
  'planifié': '#10b981', // vert
  'publié': '#059669', // vert foncé
  draft: '#ef4444',
  ready_to_review: '#f59e0b',
  validated: '#3b82f6',
  scheduled: '#10b981',
  publishing: '#10b981',
  shared: '#059669',
  published: '#059669',
  failed: '#dc2626',
};

const CAL_ENTRY_STATUS_LABELS = {
  pending: '\u00c0 valider',
  'en_attente': '\u00c0 valider',
  accepted: 'Planifi\u00e9',
  'planifi\u00e9': 'Planifi\u00e9',
  'planifie': 'Planifi\u00e9',
  refused: 'Refus\u00e9e',
  published: 'Publi\u00e9',
  'publi\u00e9': 'Publi\u00e9',
  failed: '\u00c9chec',
  'echec': '\u00c9chec',
  publishing: 'Publication en cours',
  shared: 'Publi\u00e9',
};

export class CommunityManagerCalendarPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.user = null;
    this.view = (typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(max-width: 767px)').matches) ? 'week' : 'month'; // 'month' | 'week'
    this.currentDate = new Date();
    this.selectedEntry = null;
    this.publisherPage = null;
    this.storyStudioPage = null;
    this.showPublisher = false;
    this.showStoryStudio = false;
    this.loading = false;
    this.error = null;
    this.calendarData = {};
    this.weekData = {};
    this.drafts = [];
    this.canGenerate = false;
    this.canManage = false;
    this.pendingPublishJobs = [];
    this.publishJobStatus = null;
  }

  async initialize() {
    try {
      await authStore.loadCurrentUser();
    } catch (error) {
      console.error('Erreur chargement utilisateur:', error);
    }
    this.user = authStore.currentUser;
    this.canGenerate = !!authStore?.authenticated && authStore.hasPermission('community_manager.calendar_generate');
    if (this.view === 'week') await this._loadWeek();
    else await this._loadMonth();
    await this._drainPendingPublishJobs();
  }

  /**
   * Reprise des publications en arrière-plan lancées depuis le Publisher :
   * les job IDs sont persistés par `CommunityPublisherPage` puis relus ici.
   */
  _readPendingPublishJobs() {
    try {
      const raw = sessionStorage.getItem('forgeai.publishJobs');
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      const ids = Array.isArray(parsed?.jobIds) ? parsed.jobIds.filter(Boolean) : [];
      try { sessionStorage.removeItem('forgeai.publishJobs'); } catch { /* ignore */ }
      return ids;
    } catch {
      return [];
    }
  }

  async _drainPendingPublishJobs() {
    const ids = this._readPendingPublishJobs();
    if (!ids.length) return;
    this.pendingPublishJobs = ids;
    this.publishJobStatus = { ids, status: 'queued', jobs: [] };
    await this._pollPendingPublishJobs();
  }

  async _pollPendingPublishJobs(attempts = 15, delayMs = 2000) {
    const ids = this.pendingPublishJobs;
    if (!ids?.length) return;
    const jobs = await Promise.all(ids.map(async (jobId) => {
      try {
        return await getPublishJobStatus(jobId);
      } catch {
        return { job_id: jobId, status: 'error', error_message: 'Statut indisponible' };
      }
    }));
    const failed = jobs.find((job) => ['failed', 'cancelled', 'error'].includes(job?.status));
    const done = jobs.length > 0 && jobs.every((job) => job?.status === 'done');
    this.publishJobStatus = { ids, status: failed ? 'failed' : (done ? 'done' : 'queued'), jobs, error: failed?.error_message || null };
    if (failed) {
      this.render();
      return;
    }
    if (!done && attempts > 0) {
      await new Promise((resolve) => setTimeout(resolve, delayMs));
      await this._pollPendingPublishJobs(attempts - 1, delayMs);
      return;
    }
    if (done) {
      this.pendingPublishJobs = [];
      if (this.view === 'month') await this._loadMonth();
      else await this._loadWeek();
    }
  }


  _today() {
    const now = new Date();
    return new Date(now.getFullYear(), now.getMonth(), now.getDate());
  }

  _dateKey(d) {
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return `${d.getFullYear()}-${m}-${day}`;
  }

  _parseDate(str) {
    const [y, m, d] = str.split('-').map(Number);
    return new Date(y, m - 1, d);
  }

  async _loadMonth() {
    const d = this.currentDate;
    this.loading = true;
    this.error = null;
    try {
      this.calendarData = await getMonthCalendar(d.getFullYear(), d.getMonth() + 1);
      this.drafts = this.calendarData.drafts || [];
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Erreur chargement calendrier';
      this.calendarData = {};
      this.drafts = [];
    } finally {
      this.loading = false;
    }
    this.render();
  }

  async _loadWeek() {
    const d = this.currentDate;
    // Calculer le lundi de la semaine courante
    const monday = new Date(d);
    monday.setDate(d.getDate() - d.getDay() + (d.getDay() === 0 ? -6 : 1));
    this.loading = true;
    this.error = null;
    try {
      this.weekData = await getWeekCalendar(this._dateKey(monday));
      this.drafts = this.weekData.drafts || [];
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Erreur chargement semaine';
      this.weekData = {};
      this.drafts = [];
    } finally {
      this.loading = false;
    }
    this.render();
  }

  _prevMonth() {
    this.currentDate = new Date(this.currentDate.getFullYear(), this.currentDate.getMonth() - 1, 1);
    this._loadMonth();
  }

  _nextMonth() {
    this.currentDate = new Date(this.currentDate.getFullYear(), this.currentDate.getMonth() + 1, 1);
    this._loadMonth();
  }

  _prevWeek() {
    this.currentDate = new Date(this.currentDate.getFullYear(), this.currentDate.getMonth(), this.currentDate.getDate() - 7);
    this._loadWeek();
  }

  _nextWeek() {
    this.currentDate = new Date(this.currentDate.getFullYear(), this.currentDate.getMonth(), this.currentDate.getDate() + 7);
    this._loadWeek();
  }

  _todayBtn() {
    this.currentDate = this._today();
    if (this.view === 'month') this._loadMonth();
    else this._loadWeek();
  }

  async _generateSuggestions() {
    if (!this.canGenerate) return;
    this.error = null;
    this.success = null;
    try {
      await generateSuggestions();
      this.success = 'Suggestions g\u00e9n\u00e9r\u00e9es.';
      if (this.view === 'month') await this._loadMonth();
      else await this._loadWeek();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Erreur g\u00e9n\u00e9ration suggestions';
      this.render();
    }
  }

  async _refuseSuggestion(entryId) {
    this.error = null;
    this.success = null;
    try {
      await refuseSuggestion(entryId);
      this.selectedEntry = null;
      this.success = 'Suggestion refus\u00e9e.';
      if (this.view === 'month') this._loadMonth();
      else this._loadWeek();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Erreur refus';
      this.render();
    }
  }

  async _rescheduleSuggestion(entryId, newDateStr) {
    this.error = null;
    this.success = null;
    try {
      await rescheduleSuggestion(entryId, newDateStr);
      this.success = 'Suggestion report\u00e9e.';
      if (this.view === 'month') this._loadMonth();
      else this._loadWeek();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Erreur report';
      this.render();
    }
  }

  async _deleteEntry(entryId) {
    const ok = await confirmModal({
      title: "Supprimer l'\u00e9l\u00e9ment",
      message: "Supprimer cet \u00e9l\u00e9ment du calendrier ?",
      confirmLabel: 'Supprimer',
      cancelLabel: 'Annuler',
      danger: true,
    });
    if (!ok) return;
    this.error = null;
    this.success = null;
    try {
      await deleteCommunityManagerCalendarEntry(entryId);
      this.selectedEntry = null;
      this.success = '\u00c9l\u00e9ment supprim\u00e9.';
      if (this.view === 'month') this._loadMonth();
      else this._loadWeek();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Erreur suppression';
      this.render();
    }
  }

  async _validateDraft(draftId) {
    try {
      await validateStudioDraft(draftId, { channels: ['instagram', 'facebook'] });
      this.success = `Brouillon #${draftId} validé.`;
      await this._loadMonth();
      if (this.view === 'week') await this._loadWeek();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Erreur validation du brouillon';
      this.render();
    }
  }

  _openScheduleModal(draftId) {
    const existing = this.element?.querySelector('.cal-schedule-modal');
    if (existing) existing.remove();

    const now = new Date();
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
    const min = now.toISOString().slice(0, 16);
    const d = new Date(Date.now() + 3600_000);
    d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
    const def = d.toISOString().slice(0, 16);

    const modal = document.createElement('div');
    modal.className = 'cal-schedule-modal';
    modal.innerHTML = `
      <div class="cal-schedule-modal__backdrop" data-schedule-cancel="1"></div>
      <div class="cal-schedule-modal__card" role="dialog" aria-modal="true" aria-label="Planifier la publication">
        <div class="cal-schedule-modal__title">Planifier la publication</div>
        <p class="cal-schedule-modal__hint">Choisis la date et l'heure de publication (heure locale).</p>
        <label class="cal-schedule-modal__label" for="cal-schedule-dt">Date et heure</label>
        <input id="cal-schedule-dt" class="cal-schedule-modal__input" type="datetime-local" min="${min}" value="${def}" />
        <div class="cal-schedule-modal__actions">
          <button type="button" class="cal-entry-btn" data-schedule-cancel="1">Annuler</button>
          <button type="button" class="cal-entry-btn cal-entry-btn--validate" data-schedule-confirm="1">Planifier</button>
        </div>
        <div class="cal-schedule-modal__error" aria-live="polite"></div>
      </div>
    `;
    (this.element || document.body).appendChild(modal);

    const onKey = (e) => { if (e.key === 'Escape') close(); };
    const close = () => { document.removeEventListener('keydown', onKey); modal.remove(); };
    document.addEventListener('keydown', onKey);
    modal.querySelectorAll('[data-schedule-cancel]').forEach((el) => el.addEventListener('click', close));
    modal.addEventListener('click', (e) => {
      if (e.target?.dataset?.scheduleCancel) close();
    });
    const input = modal.querySelector('#cal-schedule-dt');
    if (input) { input.focus(); input.showPicker?.(); }

    modal.querySelector('[data-schedule-confirm]')?.addEventListener('click', async () => {
      const err = modal.querySelector('.cal-schedule-modal__error');
      const raw = input?.value;
      if (!raw) {
        if (err) err.textContent = 'Choisis une date et une heure.';
        return;
      }
      const when = new Date(raw);
      if (Number.isNaN(when.getTime())) {
        if (err) err.textContent = 'Date invalide.';
        return;
      }
      if (when.getTime() < Date.now() - 60_000) {
        if (err) err.textContent = "La date doit \u00eatre dans le futur.";
        return;
      }
      const btn = modal.querySelector('[data-schedule-confirm]');
      if (btn) { btn.disabled = true; btn.textContent = 'Planification\u2026'; }
      try {
        await this._scheduleDraft(draftId, when.toISOString());
        close();
      } catch (error) {
        if (btn) { btn.disabled = false; btn.textContent = 'Planifier'; }
        if (err) err.textContent = error?.data?.detail || error?.message || 'Erreur planification';
      }
    });
  }

  async _scheduleDraft(draftId, scheduledAtIso = null) {
    if (!scheduledAtIso) {
      this._openScheduleModal(draftId);
      return;
    }
    const iso = new Date(scheduledAtIso).toISOString();
    await scheduleStudioDraft(draftId, iso);
    this.success = `Brouillon #${draftId} planifi\u00e9 (${iso.slice(0, 16).replace('T', ' ')} UTC).`;
    await this._loadMonth();
    if (this.view === 'week') await this._loadWeek();
  }

  async _deleteDraft(draftId) {
    const ok = await confirmModal({
      title: 'Supprimer le brouillon',
      message: `Supprimer le brouillon #${draftId} ?`,
      confirmLabel: 'Supprimer',
      cancelLabel: 'Annuler',
      danger: true,
    });
    if (!ok) return;
    this.error = null;
    this.success = null;
    try {
      await deleteStudioDraft(draftId);
      this.drafts = (this.drafts || []).filter((d) => d.id !== draftId);
      this.success = `Brouillon #${draftId} supprim\u00e9.`;
      if (this.view === 'month') await this._loadMonth();
      else await this._loadWeek();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Erreur suppression du brouillon';
      this.render();
    }
  }

  async _regenerateHashtags(entryId) {
    this.error = null;
    this.success = null;
    try {
      await regenerateCommunityManagerHashtags(entryId);
      this.success = 'Hashtags r\u00e9g\u00e9n\u00e9r\u00e9s.';
      if (this.view === 'month') this._loadMonth();
      else this._loadWeek();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Erreur r\u00e9g\u00e9n\u00e9ration hashtags';
      this.render();
    }
  }

  _openPublisher({ entryId = null, draftId = null, pubId = null, format = 'post', garminActivityId = null, freshDraft = false } = {}) {
    if (draftId) {
      // Ouvre un brouillon Story existant
      this.showStoryStudio = true;
      this.storyStudioPage = createStoryStudioPage(this.router, draftId, () => {
        this.showStoryStudio = false;
        this.storyStudioPage?.destroy();
        this.storyStudioPage = null;
        this.selectedEntry = null;
        this._loadMonth();
      });
      this.storyStudioPage.initialize().catch((error) => {
        console.error('[CommunityCalendar] story studio initialize failed:', error);
        this.error = error?.data?.detail || error?.message || "Impossible d'ouvrir le Story Studio.";
        this.showStoryStudio = false;
        this.storyStudioPage?.destroy?.();
        this.storyStudioPage = null;
        this.render();
      });
      this.render();
      return;
    }

    if (pubId) {
      // Charge une publication existante (SportPublication)
      this.showPublisher = true;
      this.publisherPage = createCommunityPublisherPage(this.router, {
        publicationId: pubId, // A02 : identifiant de publication, pas entrée de calendrier
        format,
        isExistingPublication: true,
        onBack: () => {
          this.showPublisher = false;
          this.publisherPage?.destroy();
          this.publisherPage = null;
          this.selectedEntry = null;
          this._loadMonth();
        },
      });
      // Charger la publication existante après l'initialisation
      // (initialize() → _loadExistingPublication(publicationId) charge le
      // brouillon via publication_id — A02 : plus de confusion avec
      // calendar_entry_id).
      this.publisherPage.initialize().catch((error) => {
        console.error('[CommunityCalendar] publisher initialize failed:', error);
        this.error = error?.data?.detail || error?.message || "Impossible d'ouvrir le Publisher.";
        this.showPublisher = false;
        this.publisherPage?.destroy?.();
        this.publisherPage = null;
        this.render();
      });
      this.render();
      return;
    }

    // Ouvre le nouveau Publisher unifié pour créer un nouveau brouillon
    this.showPublisher = true;
    this.publisherPage = createCommunityPublisherPage(this.router, {
      calendarEntryId: entryId, // A02 : identifiant d'entrée de calendrier, jamais publication_id
      format,
      garminActivityId,
      freshDraft,
      onBack: () => {
        this.showPublisher = false;
        this.publisherPage?.destroy();
        this.publisherPage = null;
        this.selectedEntry = null;
        this._loadMonth();
      },
    });
    this.publisherPage.initialize().catch((error) => {
      console.error('[CommunityCalendar] publisher initialize failed:', error);
      this.error = error?.data?.detail || error?.message || "Impossible d'ouvrir le Publisher.";
      this.showPublisher = false;
      this.publisherPage?.destroy?.();
      this.publisherPage = null;
      this.render();
    });
    this.render();
  }

  _notifyError(message) {
    this.error = message;
    this.render();
    const alert = this.element?.querySelector?.('.alert');
    if (alert && typeof alert.scrollIntoView === 'function') {
      alert.scrollIntoView({ block: 'nearest' });
    }
  }

  // Ouvre l'événement dans le Studio : publication existante, sinon création du brouillon.
  async _openEntry(entryEl) {
    if (this.loading) return;
    const entryId = parseInt(entryEl.dataset.entryId, 10);
    const pubId = entryEl.dataset.entryPubId ? parseInt(entryEl.dataset.entryPubId, 10) : null;
    const storyDraftId = entryEl.dataset.entryStoryDraftId ? parseInt(entryEl.dataset.entryStoryDraftId, 10) : null;
    const sourceActivityId = entryEl.dataset.entrySourceActivityId ? parseInt(entryEl.dataset.entrySourceActivityId, 10) : null;
    const status = entryEl.dataset.entryStatus || '';
    const source = entryEl.dataset.entrySource || '';

    // Si un brouillon Story existe, l'ouvrir directement
    if (storyDraftId) {
      this._openPublisher({ draftId: storyDraftId });
      return;
    }

    if (pubId) {
      // Publication existante : ouvrir avec le format r\u00e9el.
      const contentType = (entryEl.dataset.entryContentType || '').toLowerCase();
      let format = 'post';
      if (contentType.includes('carousel')) format = 'carousel';
      else if (contentType.includes('reel') || contentType.includes('video')) format = 'reel';
      else if (contentType.includes('story')) format = 'story';
      this._openPublisher({ pubId, format });
      return;
    }
    if (source === 'suggestion' && status === 'refused') {
      this._notifyError('Cette suggestion a été refusée.');
      return;
    }

    this.loading = true;
    this.error = null;
    this.render();
    try {
      let effectiveStatus = status;
      if (source === 'suggestion' && status === 'pending') {
        await acceptSuggestion(entryId);
        effectiveStatus = 'accepted';
      }
      if (effectiveStatus !== 'planifié' && effectiveStatus !== 'accepted') {
        await updateCommunityManagerCalendarEntry(entryId, { status: 'planifié' });
        effectiveStatus = 'planifié';
      }

      // Garmin : ouvrir le parcours Publication (post) validé, pré-rempli.
      if (source === 'garmin') {
        if (!sourceActivityId) {
          throw new Error('Activité Garmin non liée à cette entrée de calendrier');
        }
        const res = await createStudioDraftFromCalendar({
          calendar_entry_id: entryId,
          styles: ['stats'],
          visual_type: 'photo',
        });
        if (!res?.publication_id) {
          throw new Error(res?.detail || 'Création du brouillon impossible.');
        }
        this.loading = false;
        this._openPublisher({ pubId: res.publication_id, format: 'post', garminActivityId: sourceActivityId });
      } else {
        const res = await createStudioDraftFromCalendar({
          calendar_entry_id: entryId,
          styles: ['stats'],
          visual_type: 'photo',
        });
        if (!res?.publication_id) {
          throw new Error(res?.detail || 'Création du brouillon impossible.');
        }
        this.loading = false;
        this._openPublisher({ pubId: res.publication_id, format: 'post' });
      }
      this._loadMonth();
    } catch (error) {
      this.loading = false;
      this._notifyError(error?.data?.detail || error?.message || "Impossible d'ouvrir l'événement.");
    }
  }

  render() {
    if (!this.element) {
      this.element = document.createElement('div');
      this.element.className = 'page-content';
    }
    // Publisher embarqué : hauteur pleine sinon la chaîne height:100% casse
    this.element.classList.toggle('page-content--publisher', this.showPublisher && !!this.publisherPage);

    if (this.showStoryStudio && this.storyStudioPage) {
      this.element.replaceChildren(this.storyStudioPage.render());
      return this.element;
    }
    if (this.showPublisher && this.publisherPage) {
      this.element.replaceChildren(this.publisherPage.render());
      return this.element;
    }

    const now = this._today();
    const isCurrentMonth =
      this.currentDate.getFullYear() === now.getFullYear() &&
      this.currentDate.getMonth() === now.getMonth();

    const viewBtn = (label, value, active) => `
      <button class="view-btn ${active ? 'view-btn--active' : ''}" data-view="${value}">${label}</button>
    `;

    this.element.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <h1>Calendrier éditorial</h1>
          <p class="page-subtitle">Publications sportives et suggestions de stories</p>
        </div>
        <div class="page-header-right">
          <button class="btn btn-primary" data-action="create-publication">＋ Créer une publication</button>
          ${this.canGenerate ? `<button class="btn btn-secondary" data-action="generate-suggestions">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
            Générer suggestions
          </button>` : ''}
          <div class="view-toggle">
            ${viewBtn('Mois', 'month', this.view === 'month')}
            ${viewBtn('Semaine', 'week', this.view === 'week')}
          </div>
        </div>
      </div>

      ${this.error ? `<div class="alert alert-error">${this._escape(this.error)}</div>` : ''}
      ${this.success ? `<div class="alert alert-success">${this._escape(this.success)}</div>` : ''}
      ${!this.canGenerate ? '<p class="text-muted" style="margin:0 0 8px 0;">Mode lecture : permission de g\u00e9n\u00e9ration/modification manquante.</p>' : ''}

      ${this.pendingPublishJobs?.length ? `
        <div class="alert alert-warning">Publication en cours · suivi du job côté Community Manager${this.publishJobStatus?.status === 'failed' ? ' · échec du job' : ''}.</div>
      ` : ''}

      <div class="calendar-nav">
        <button class="btn btn-secondary" data-action="prev"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="15 18 9 12 15 6"/></svg></button>
        <div class="calendar-title">
          ${this.view === 'month'
            ? `${MONTHS[this.currentDate.getMonth()]} ${this.currentDate.getFullYear()}`
            : `Semaine du ${this.weekData.monday || ''} au ${this.weekData.sunday || ''}`}
        </div>
        <button class="btn btn-secondary" data-action="next"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 18 15 12 9 6"/></svg></button>
        <button class="btn btn-secondary" data-action="today">Aujourd'hui</button>
      </div>

      <div class="calendar-container">
        ${this.view === 'month' ? this._renderMonthGrid() : this._renderWeekGrid()}
      </div>

      ${!this.loading ? this._renderEmptyPeriodState() : ''}

      ${this._renderDrafts()}

      ${this.loading ? renderLoadingState('Chargement du calendrier...') : ''}
    `;

    this._bindEvents();
    return this.element;
  }

  _renderEmptyPeriodState() {
    if (this.error) return '';
    const drafts = Array.isArray(this.drafts) ? this.drafts : [];
    const days = this.view === 'month' ? (this.calendarData?.days || {}) : (this.weekData?.days || {});
    const hasEntries = Object.values(days).some((items) => Array.isArray(items) && items.length > 0);
    if (hasEntries || drafts.length > 0) return '';
    return renderEmptyState('Aucune entr?e pour cette p?riode.');
  }

  _renderDrafts() {
    const drafts = Array.isArray(this.drafts) ? this.drafts : [];
    if (!drafts.length) return '';
    const statusLabel = (d) => {
      if (d.status === 'shared' || d.status === 'published') return 'Publi\u00e9';
      if (d.status === 'failed') return '\u00c9chec';
      if ((d.status === 'validated' || d.status === 'scheduled') && d.scheduled_at) return 'Planifi\u00e9';
      if (d.status === 'publishing') return 'Publication en cours';
      return '\u00c0 valider';
    };
    const formatFromDraft = (d) => {
      const raw = String(d.visual_type || d.content_type || d.format || '').toLowerCase();
      if (raw.includes('carousel')) return 'carousel';
      if (raw.includes('reel') || raw.includes('video')) return 'reel';
      if (raw.includes('story')) return 'story';
      return 'post';
    };
    const rows = drafts.map((d) => {
      const title = this._escape(d.title || '(sans titre)');
      const status = this._escape(statusLabel(d));
      const type = this._escape(d.visual_type || d.content_type || '');
      const updated = d.updated_at ? this._escape(String(d.updated_at).replace('T', ' ').slice(0, 16)) : '';
      const draftFormat = formatFromDraft(d);
      return `
        <div class="cal-draft-item" data-draft-id="${d.id}" data-draft-visual-type="${this._escape(d.visual_type || 'photo')}" data-draft-format="${this._escape(draftFormat)}">
          <button type="button" class="cal-draft-open" data-action="open-draft">
            <span class="cal-draft-id">#${d.id}</span>
            <span class="cal-draft-title">${title}</span>
            <span class="cal-draft-meta">${status}${type ? ` \u00b7 ${type}` : ''}${updated ? ` \u00b7 ${updated}` : ''}</span>
          </button>
          <button type="button" class="cal-entry-btn cal-entry-btn--delete" data-action="delete-draft" data-draft-id="${d.id}" title="Supprimer ce brouillon">Suppr.</button>
        </div>
      `;
    }).join('');
    return `
      <div class="cal-drafts">
        <div class="cal-drafts-header">
          <h2>Publications</h2>
          <span class="cal-drafts-count">${drafts.length}</span>
        </div>
        <div class="cal-drafts-list">${rows}</div>
      </div>
    `;
  }

  _renderMonthGrid() {
    const year = this.currentDate.getFullYear();
    const month = this.currentDate.getMonth();
    const firstDay = new Date(year, month, 1);
    const lastDay = new Date(year, month + 1, 0);
    const start = new Date(firstDay);
    start.setDate(firstDay.getDate() - firstDay.getDay() + (firstDay.getDay() === 0 ? -6 : 1));

    const days = [];
    let current = new Date(start);
    while (current <= lastDay || current.getDay() !== 1) {
      days.push(new Date(current));
      current = new Date(current.getFullYear(), current.getMonth(), current.getDate() + 1);
      if (current.getDay() === 1 && current > lastDay) break;
    }

    let html = '<table class="cal-month"><thead><tr>';
    for (const wd of WEEK_DAYS) html += `<th>${wd}</th>`;
    html += '</tr></thead><tbody>';

    for (let i = 0; i < days.length; i += 7) {
      const week = days.slice(i, i + 7);
      html += '<tr>';
      for (const day of week) {
        const isToday = day.toDateString() === this._today().toDateString();
        const isOtherMonth = day.getMonth() !== month;
        const dayKey = this._dateKey(day);
        const entries = (this.calendarData.days?.[dayKey] || []).slice(0, 3);
        const totalEntries = (this.calendarData.days?.[dayKey] || []).length;
        const entriesHtml = entries.map(e => this._renderMonthEntry(e)).join('');
        html += `
          <td class="cal-day ${isToday ? 'cal-day--today' : ''} ${isOtherMonth ? 'cal-day--other' : ''}" data-day="${dayKey}">
            <div class="cal-day-number">${day.getDate()}</div>
            <div class="cal-day-entries">${entriesHtml}</div>
            ${totalEntries > 3 ? `<div class="cal-day-more">+${totalEntries - 3}</div>` : ''}
          </td>
        `;
      }
      html += '</tr>';
    }
    html += '</tbody></table>';
    return html;
  }

  _renderMonthEntry(entry) {
    const color = CONTENT_TYPE_COLORS[entry.content_type] || '#6b7280';
    const statusColor = STATUS_COLORS[entry.status] || '#6b7280';
    const isSuggestion = entry.source === 'suggestion';
    const baseTitle = entry.pub_title || entry.topic || '';
    const topic = this._escape(entry.pub_id ? `#${entry.pub_id} ${baseTitle}`.trim() : baseTitle);
    const isShared = entry.pub_status === 'shared' || entry.pub_status === 'published' || entry.status === 'publié' || entry.status === 'published';
    const publishedClass = isShared ? ' cal-entry--published' : '';
    const storyDraftId = entry.story_draft_id || entry.pub_story_draft_id || null;
    const sourceActivityId = entry.source_activity_id || null;
    const deleteBtn = !isShared ? `
      <button class="cal-entry-btn cal-entry-btn--delete" data-action="delete-entry" data-entry-id="${entry.entry_id}" title="Supprimer">🗑</button>
    ` : '';
    return `
      <div class="cal-entry${publishedClass}" data-entry-id="${entry.entry_id}" data-entry-pub-id="${entry.pub_id || ''}"
           data-entry-story-draft-id="${storyDraftId || ''}"
           data-entry-source-activity-id="${sourceActivityId || ''}"
           data-entry-status="${this._escape(entry.status || '')}" data-entry-source="${this._escape(entry.source || 'manuel')}"
           data-entry-pub-status="${this._escape(entry.pub_status || '')}"
           data-entry-content-type="${this._escape(entry.content_type || '')}"
           title="${topic}"
           style="--color: ${color}; --status-color: ${statusColor};">
        <div class="cal-entry-head">
          <span class="cal-entry-dot"></span>
          <div class="cal-entry-title">${topic}</div>
        </div>
        <div class="cal-entry-foot">
          <span class="cal-entry-status">${CAL_ENTRY_STATUS_LABELS[entry.status] || entry.status}</span>
          ${isSuggestion ? `
            <div class="cal-entry-actions">
              <button class="cal-entry-btn cal-entry-btn--accept" data-action="accept-suggestion" data-entry-id="${entry.entry_id}" title="Accepter">✓</button>
              <button class="cal-entry-btn cal-entry-btn--refuse" data-action="refuse-suggestion" data-entry-id="${entry.entry_id}" title="Refuser">✗</button>
            </div>` : ''}
          ${deleteBtn ? `<div class="cal-entry-actions">${deleteBtn}</div>` : ''}
        </div>
      </div>
    `;
  }

  _renderWeekGrid() {
    const days = [];
    const monday = this.weekData.monday ? this._parseDate(this.weekData.monday) : this.currentDate;
    for (let i = 0; i < 7; i++) {
      days.push(new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + i));
    }

    const isMobile = (typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(max-width: 767px)').matches);

    if (isMobile) {
      let html = '<div class="cal-week-mobile">';
      for (const day of days) {
        const isToday = day.toDateString() === this._today().toDateString();
        const dayKey = this._dateKey(day);
        const entries = this.weekData.days?.[dayKey] || [];
        const entriesHtml = entries.map(e => this._renderMonthEntry(e)).join('');
        html += `<div class="cal-week-day-card ${isToday ? 'cal-week-day--today' : ''}">
          <div class="cal-week-day-header">${WEEK_DAYS[(day.getDay() + 6) % 7]} ${day.getDate()}</div>
          <div class="cal-week-day-body">${entriesHtml || '<span class="cal-empty">—</span>'}</div>
        </div>`;
      }
      html += '</div>';
      return html;
    }

    let html = '<table class="cal-week"><thead><tr>';
    for (const day of days) {
      const isToday = day.toDateString() === this._today().toDateString();
      html += `<th class="${isToday ? 'cal-week-day--today' : ''}">${WEEK_DAYS[(day.getDay() + 6) % 7]}<br>${day.getDate()}</th>`;
    }
    html += '</tr></thead><tbody><tr>';
    for (const day of days) {
      const dayKey = this._dateKey(day);
      const entries = this.weekData.days?.[dayKey] || [];
      const entriesHtml = entries.map(e => this._renderMonthEntry(e)).join('');
      html += `<td class="cal-week-day">${entriesHtml}</td>`;
    }
    html += '</tr></tbody></table>';
    return html;
  }

  _escape(text) {
    return text.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  _bindEvents() {
    // Navigation
    this.element.querySelectorAll('[data-action]').forEach(btn => {
      btn.addEventListener('click', () => {
        const action = btn.dataset.action;
        if (action === 'prev') { this.view === 'month' ? this._prevMonth() : this._prevWeek(); }
        else if (action === 'next') { this.view === 'month' ? this._nextMonth() : this._nextWeek(); }
        else if (action === 'today') { this._todayBtn(); }
        else if (action === 'generate-suggestions') { this._generateSuggestions(); }
        else if (action === 'create-publication') { this._openPublisher({ format: 'post', freshDraft: true }); }
      });
    });

    // Vue
    this.element.querySelectorAll('[data-view]').forEach(btn => {
      btn.addEventListener('click', () => {
        this.view = btn.dataset.view;
        if (this.view === 'month') this._loadMonth();
        else this._loadWeek();
      });
    });

    // Brouillons
    this.element.querySelectorAll('.cal-draft-item [data-action="open-draft"]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const item = btn.closest('.cal-draft-item');
        const draftId = parseInt(item?.dataset?.draftId, 10);
        if (!draftId) return;
        const format = item?.dataset?.draftFormat || 'post';
        this._openPublisher({ pubId: draftId, format });
      });
    });
    this.element.querySelectorAll('.cal-draft-item [data-action="delete-draft"]').forEach((btn) => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const draftId = parseInt(btn.dataset.draftId, 10);
        if (!draftId) return;
        await this._deleteDraft(draftId);
      });
    });

    this.element.querySelectorAll('.cal-draft-item [data-action="validate-draft"]').forEach((btn) => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const draftId = parseInt(btn.dataset.draftId, 10);
        if (!draftId) return;
        await this._validateDraft(draftId);
      });
    });

    this.element.querySelectorAll('.cal-draft-item [data-action="schedule-draft"]').forEach((btn) => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const draftId = parseInt(btn.dataset.draftId, 10);
        if (!draftId) return;
        await this._scheduleDraft(draftId);
      });
    });

    // Entrées calendrier
    this.element.querySelectorAll('.cal-entry').forEach(entryEl => {
      entryEl.addEventListener('click', (e) => {
        // Ignorer si clic sur un bouton d'action rapide
        if (e.target.closest('.cal-entry-btn')) return;
        this._openEntry(entryEl);
      });

      // Boutons accept/refuse rapides
      const acceptBtn = entryEl.querySelector('[data-action="accept-suggestion"]');
      if (acceptBtn) {
        acceptBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          this._openEntry(entryEl);
        });
      }
      const refuseBtn = entryEl.querySelector('[data-action="refuse-suggestion"]');
      if (refuseBtn) {
        refuseBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          this._refuseSuggestion(parseInt(refuseBtn.dataset.entryId, 10));
        });
      }

      // Bouton suppression rapide
      const deleteBtn = entryEl.querySelector('[data-action="delete-entry"]');
      if (deleteBtn) {
        deleteBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          this._deleteEntry(parseInt(deleteBtn.dataset.entryId, 10));
        });
      }

      const regenerateBtn = entryEl.querySelector('[data-action="regenerate-hashtags"]');
      if (regenerateBtn) {
        regenerateBtn.addEventListener('click', (e) => {
          e.stopPropagation();
          this._regenerateHashtags(parseInt(regenerateBtn.dataset.entryId, 10));
        });
      }
    });
  }
}

export function createCommunityManagerCalendarPage(router) {
  return new CommunityManagerCalendarPage(router);
}
