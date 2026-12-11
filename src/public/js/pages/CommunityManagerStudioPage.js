/**
 * CommunityManagerStudioPage — Studio d'édition d'une publication existante
 * (Story suggérée ou publication sportive / V1) ouverte depuis le calendrier
 * du Community Manager.
 *
 * Deux vues selon la nature de la publication :
 *  - story suggérée (calendar_entry.source === 'suggestion') : refuser / valider la story
 *  - publication sportive (legacy sans entrée calendrier, ou source Garmin) : éditer + publier
 *
 * Pas de chrome propre : la page parente (CommunityManagerPage) pilote le retour.
 */

import {
  getStudioDraft,
  updateStudioDraft,
  publishStudioDraft,
  refuseSuggestion,
  getSuggestedPhotos,
  publicationPhotoUrl,
} from '../services/sportApi.js?v=21';
import { renderLoadingState, renderErrorState } from '../components/DataState.js';

export class CommunityManagerStudioPage {
  constructor(router, publicationId, options = {}, onBack = null) {
    this.router = router;
    this.publicationId = publicationId;
    this.options = options || {};
    this.onBack = onBack || null;
    this.element = null;
    this.publication = null;
    this.loading = true;
    this.error = null;
    this.success = null;
    this.photoPickerOpen = false;
    this.suggestedPhotos = [];
    this.selectedPhotoIds = new Set();
    this.actionInFlight = null;
  }

  get isSportPublication() {
    const p = this.publication || {};
    return p.source === 'garmin';
  }

  get captionValue() {
    const p = this.publication || {};
    const parts = [];
    if (p.title) parts.push(p.title);
    if (p.hashtags) parts.push(p.hashtags);
    return parts.join('\n\n');
  }

  get captionLength() {
    return this.captionValue.length;
  }

  async initialize() {
    try {
      this.loading = true;
      this.error = null;
      this.success = null;
      const pub = await getStudioDraft(this.publicationId);
      this.publication = pub;
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Chargement impossible.';
    } finally {
      this.loading = false;
    }
  }

  async _retryLoad() {
    this.loading = true;
    this.error = null;
    this.render();
    await this.initialize();
    this.render();
  }

  render() {
    if (!this.element) {
      this.element = document.createElement('div');
      this.element.className = 'cm-studio';
    }

    if (this.loading) {
      this.element.innerHTML = `
        <div class="cm-studio-root">
          <header class="cm-studio-header">
            <button type="button" class="cm-btn cm-btn-back" data-action="back">Retour</button>
            <h1 class="cm-studio-title">Studio publication</h1>
          </header>
          ${renderLoadingState('Chargement de la publication...')}
        </div>
      `;
      this._bindEvents();
      return this.element;
    }

    if (this.error && !this.publication) {
      this.element.innerHTML = `
        <div class="cm-studio-root">
          <header class="cm-studio-header">
            <button type="button" class="cm-btn cm-btn-back" data-action="back">Retour</button>
            <h1 class="cm-studio-title">Studio publication</h1>
          </header>
          ${renderErrorState(this.error, 'R?essayer')}
        </div>
      `;
      this._bindEvents();
      return this.element;
    }

    const p = this.publication || {};
    const story = p.calendar_entry?.source === 'suggestion';
    const legacy = !p.calendar_entry_id;
    this.element.innerHTML = this._renderShell(p, story, legacy);
    this._bindEvents();
    return this.element;
  }

  _renderShell(p, story, legacy) {
    const caption = this.captionValue;
    const photoUrl = (id) => (publicationPhotoUrl ? publicationPhotoUrl(id) : `/photos/${id}/file?size=medium`);
    const media = p.photo_id ? `<img src="${this._esc(photoUrl(p.photo_id))}" alt="Aperçu de la publication">` : '<div class="cm-ig-empty">Choisissez une photo pour voir l’aperçu</div>';

    const storyView = story ? `
      <header class="cm-studio-header">
        <button type="button" class="cm-btn cm-btn-back" data-action="back">Annuler</button>
        <h1 class="cm-studio-title">Story suggérée</h1>
      </header>
      <form data-form="studio-edit">
        <div class="cm-studio-field">
          <label>Légende</label>
          <textarea name="content" class="cm-studio-caption">${this._esc(caption)}</textarea>
        </div>
      </form>
      <div class="cm-studio-actions cm-studio-actions--story">
        <button type="button" class="cm-btn cm-btn-danger" data-action="refuse">Refuser</button>
        <button type="button" class="cm-btn cm-btn-primary" data-action="validate-story">Valider la story</button>
      </div>
    ` : `
      <header class="cm-ig-topbar"><button type="button" class="cm-ig-back" data-action="back">Annuler</button><strong>Nouvelle publication</strong><span>Instagram</span></header>
      <div class="cm-ig-workspace">
        <section class="cm-ig-phone" aria-label="Aperçu Instagram">
          <div class="cm-ig-post-head"><span class="cm-ig-avatar">${this._esc((p.title || 'F').slice(0, 1).toUpperCase())}</span><strong>${this._esc(p.instagram_username || 'votre_compte')}</strong><span>•••</span></div>
          <div class="cm-ig-media">${media}</div>
          <div class="cm-ig-post-actions"><span>♡</span><span>♧</span><span>➤</span><span class="cm-ig-save">♧</span></div>
          <div class="cm-ig-caption"><strong>${this._esc(p.instagram_username || 'votre_compte')}</strong> ${this._esc([p.title, p.hashtags].filter(Boolean).join('\n\n') || 'Votre légende Instagram apparaîtra ici.')}</div>
          <div class="cm-ig-time">À L’INSTANT</div>
        </section>
        <section class="cm-ig-editor">
          <div class="cm-ig-editor-heading"><div><span class="cm-ig-kicker">CRÉATION</span><h1>${legacy ? 'Publication sportive' : 'Préparer la publication'}</h1></div><span class="cm-ig-network">◎ Instagram</span></div>
          <form data-form="studio-edit" class="cm-ig-form">
            <label>Titre<input name="title" maxlength="200" value="${this._esc(p.title || '')}" placeholder="Le titre de votre publication"></label>
            <label>Texte sur le visuel<textarea name="content" rows="4" class="cm-studio-caption" placeholder="Texte affiché sur l’image">${this._esc(p.content || '')}</textarea></label>
            <label>Légende et hashtags<textarea name="hashtags" rows="5" placeholder="Écrivez la légende de votre publication">${this._esc(p.hashtags || '')}</textarea></label>
            <div class="cm-ig-form-footer"><span>${this.captionLength} caractères</span><button type="button" class="btn btn-secondary" data-action="photos">${p.photo_id ? 'Changer la photo' : 'Choisir une photo'}</button><button type="button" class="btn btn-primary" data-action="save-form">Enregistrer</button></div>
          </form>
          <div class="cm-ig-publish-row"><span>Vérifiez l’aperçu avant publication.</span><button type="button" class="btn btn-primary" data-action="publish">Publier</button></div>
        </section>
      </div>
    `;

    const picker = this.photoPickerOpen ? `
      <section class="cm-studio-photo-panel cm-studio-photo-picker">
        <div class="cm-ig-picker-heading"><strong>Choisir une photo</strong><button type="button" class="btn btn-secondary" data-action="apply-photos">Utiliser la sélection</button></div>
        <div class="cm-studio-photo-grid">
          ${(this.suggestedPhotos || []).map((photo, idx) => {
            const id = String(photo.id);
            const selected = this.selectedPhotoIds.has(id);
            const badgeClass = photo.badge_class ? `cm-photo-badge--${photo.badge_class}` : '';
            return `
              <button type="button" class="cm-studio-photo-thumb ${selected ? 'cm-studio-photo-thumb--selected' : ''}" data-photo-id="${id}">
                <img src="${photo.thumbnail_url || photoUrl(photo.id)}" alt="${this._esc(photo.title || '')}" loading="lazy">
                ${badgeClass ? `<span class="cm-photo-badge ${badgeClass}">${this._esc(photo.badge_class)}</span>` : ''}
                ${(this.selectedPhotoIds.size > 0) ? `<span class="cm-studio-photo-order">${idx + 1}</span>` : ''}
              </button>
            `;
          }).join('')}
        </div>
      </section>
    ` : '';

    return `
      <div class="cm-studio-root ${story ? '' : 'cm-ig-studio'}">
        ${story ? storyView : `
          <div class="cm-ig-main">${storyView}</div>
        `}
        ${picker}
        ${this.error ? `<div class="cm-studio-alert cm-studio-alert--error">${this._esc(this.error)}</div>` : ''}
        ${this.success ? `<div class="cm-studio-alert cm-studio-alert--success">${this._esc(this.success)}</div>` : ''}
      </div>
    `;
  }

  _bindEvents() {
    const el = this.element;
    if (!el) return;

    const backBtns = el.querySelectorAll?.('[data-action="back"]') || [];
    backBtns.forEach((btn) => {
      btn.addEventListener('click', () => this.onBack?.());
    });

    const retryBtn = el.querySelector?.('[data-retry], [data-action="retry"]');
    if (retryBtn) retryBtn.addEventListener('click', () => this._retryLoad());

    const refuseBtn = el.querySelector?.('[data-action="refuse"]');
    if (refuseBtn) refuseBtn.addEventListener('click', () => this._refuseSuggestion());

    const validateBtn = el.querySelector?.('[data-action="validate-story"]');
    if (validateBtn) validateBtn.addEventListener('click', () => this._validateStory());

    const publishBtn = el.querySelector?.('[data-action="publish"]');
    if (publishBtn) publishBtn.addEventListener('click', () => this._publish());

    const photoBtn = el.querySelector?.('[data-action="photos"]');
    if (photoBtn) photoBtn.addEventListener('click', () => { void this._togglePhotoPicker(); });
    const applyPhotosBtn = el.querySelector?.('[data-action="apply-photos"]');
    if (applyPhotosBtn) applyPhotosBtn.addEventListener('click', () => { void this._applyPhotoSelection(); });

    const saveBtn = el.querySelector?.('[data-action="save-form"]');
    if (saveBtn) saveBtn.addEventListener('click', async () => { await this._saveForm(); this.render(); });

    el.querySelectorAll?.('[data-photo-id]').forEach((btn) => {
      btn.addEventListener('click', () => { this._togglePhotoSelection(btn.dataset.photoId); this.render(); });
    });

    const form = el.querySelector?.('[data-form="studio-edit"]');
    form?.addEventListener('input', () => {
      const title = form.elements.title?.value || '';
      const hashtags = form.elements.hashtags?.value || '';
      const caption = el.querySelector('.cm-ig-caption');
      if (caption) caption.innerHTML = `<strong>${this._esc(this.publication?.instagram_username || 'votre_compte')}</strong> ${this._esc([title, hashtags].filter(Boolean).join('\n\n') || 'Votre légende Instagram apparaîtra ici.')}`;
      const counter = el.querySelector('.cm-ig-form-footer > span');
      if (counter) counter.textContent = `${[title, hashtags].filter(Boolean).join('\n\n').length} caractères`;
    });
  }

  _setActionButtonState(selector, disabled, label) {
    const btn = this.element?.querySelector?.(selector);
    if (!btn) return;
    btn.disabled = !!disabled;
    if (label != null) {
      if (!btn.dataset.originalLabel) btn.dataset.originalLabel = btn.textContent;
      btn.textContent = label;
    } else if (btn.dataset.originalLabel) {
      btn.textContent = btn.dataset.originalLabel;
      delete btn.dataset.originalLabel;
    }
  }

  _renderInlineFeedback() {
    const root = this.element?.querySelector('.cm-studio-root');
    if (!root) return;
    root.querySelectorAll('.cm-studio-alert').forEach((n) => n.remove());
    if (this.error) {
      const div = document.createElement('div');
      div.className = 'cm-studio-alert cm-studio-alert--error';
      div.textContent = this.error;
      root.appendChild(div);
    }
    if (this.success) {
      const div = document.createElement('div');
      div.className = 'cm-studio-alert cm-studio-alert--success';
      div.textContent = this.success;
      root.appendChild(div);
    }
  }

  async _refuseSuggestion() {
    if (this.actionInFlight) return;
    const entry = this.publication?.calendar_entry;
    const entryId = entry?.id ?? this.publication?.calendar_entry_id;
    if (!entryId) {
      this.error = 'Aucune entr?e de calendrier li?e ? ce brouillon.';
      this.success = null;
      this.render();
      return;
    }
    this.error = null;
    this.success = null;
    this.actionInFlight = 'refuse';
    this._setActionButtonState('[data-action="refuse"]', true, 'Refus...');
    try {
      await refuseSuggestion(entryId);
      this.success = 'Suggestion refus?e.';
      const pub = await getStudioDraft(this.publicationId);
      this.publication = pub;
      this.render();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Refus impossible.';
      this.success = null;
      this.render();
    } finally {
      this.actionInFlight = null;
    }
  }

  async _validateStory() {
    if (this.actionInFlight) return;
    const entry = this.publication?.calendar_entry;
    const entryId = entry?.id ?? this.publication?.calendar_entry_id;
    if (!entryId) {
      this.error = 'Aucune entr?e de calendrier li?e ? ce brouillon.';
      this.success = null;
      this.render();
      return;
    }
    this.error = null;
    this.success = null;
    this.actionInFlight = 'validate';
    this._setActionButtonState('[data-action="validate-story"]', true, 'Validation...');
    try {
      await updateStudioDraft(this.publicationId, { status: 'awaiting_validation' });
      this.success = 'Story valid?e.';
      this.render();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Validation impossible.';
      this.render();
    } finally {
      this.actionInFlight = null;
    }
  }

  async _publish() {
    if (this.actionInFlight) return;
    this.error = null;
    this.success = null;
    this.actionInFlight = 'publish';
    this._setActionButtonState('[data-action="publish"]', true, 'Publication...');
    try {
      await publishStudioDraft?.(this.publicationId, { confirm: true });
      this.success = 'Publi? avec succ?s.';
      this.render();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Publication impossible.';
      this.render();
    } finally {
      this.actionInFlight = null;
    }
  }

  async _saveForm() {
    if (this.actionInFlight) return;
    const form = this.element?.querySelector?.('[data-form="studio-edit"]');
    const values = { title: '', content: '', hashtags: '' };
    if (form && form.elements) {
      values.title = form.elements.title?.value ?? '';
      values.content = form.elements.content?.value ?? '';
      values.hashtags = form.elements.hashtags?.value ?? '';
    }
    this.error = null;
    this.success = null;
    this.actionInFlight = 'save';
    this._setActionButtonState('[data-action="save-form"]', true, 'Enregistrement...');
    try {
      await updateStudioDraft(this.publicationId, values);
      this.publication = { ...this.publication, ...values };
      this.success = 'Modifications enregistr?es.';
      this.render();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Enregistrement impossible.';
      this.success = null;
      this._setActionButtonState('[data-action="save-form"]', false, 'Enregistrer');
      this._renderInlineFeedback();
    } finally {
      this.actionInFlight = null;
    }
  }

  async _togglePhotoPicker() {
    if (this.actionInFlight) return;
    this.actionInFlight = 'photos';
    this.error = null;
    this._setActionButtonState('[data-action="photos"]', true, 'Chargement...');
    try {
      const res = await getSuggestedPhotos(this.publicationId, 20);
      this.suggestedPhotos = Array.isArray(res) ? res : (res?.items || []);
      this.photoPickerOpen = true;
      this.render();
    } catch (error) {
      this.suggestedPhotos = [];
      this.photoPickerOpen = false;
      this.error = error?.data?.detail || error?.message || 'Photos indisponibles.';
      this.render();
    } finally {
      this.actionInFlight = null;
    }
  }

  _togglePhotoSelection(photoId) {
    const id = String(photoId);
    if (this.selectedPhotoIds.has(id)) this.selectedPhotoIds.delete(id);
    else this.selectedPhotoIds.add(id);
  }

  async _applyPhotoSelection() {
    if (this.actionInFlight) return;
    const p = this.publication || {};
    const ids = [];
    if (p.photo_id != null) ids.push(Number(p.photo_id));
    for (const id of this.selectedPhotoIds) {
      const n = Number(id);
      if (!ids.includes(n)) ids.push(n);
    }
    if (ids.length === 0) {
      this.error = 'S\u00e9lectionnez au moins une photo.';
      this.success = null;
      this.render();
      return;
    }
    this.actionInFlight = 'apply-photos';
    this.error = null;
    this.success = null;
    this._setActionButtonState('[data-action="apply-photos"]', true, 'Application...');
    try {
      await updateStudioDraft(this.publicationId, { photo_ids: ids });
      this.publication = { ...(this.publication || {}), photo_id: ids[0] ?? null };
      this.photoPickerOpen = false;
      this.selectedPhotoIds = new Set();
      this.success = 'S\u00e9lection appliqu\u00e9e.';
      this.render();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || "Impossible d'appliquer la s\u00e9lection.";
      this.render();
    } finally {
      this.actionInFlight = null;
    }
  }

  async _removePhoto() {
    if (this.actionInFlight) return;
    this.actionInFlight = 'remove-photo';
    this.error = null;
    this.success = null;
    try {
      await updateStudioDraft(this.publicationId, { photo_id: null });
      this.publication = { ...(this.publication || {}), photo_id: null };
      this.success = 'Photo retir\u00e9e.';
      this.render();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Impossible de retirer la photo.';
      this.render();
    } finally {
      this.actionInFlight = null;
    }
  }

  async _selectPhoto(photoId) {
    if (this.actionInFlight) return;
    this.actionInFlight = 'select-photo';
    this.error = null;
    this.success = null;
    try {
      this.selectedPhotoIds = new Set([String(photoId)]);
      await updateStudioDraft(this.publicationId, { photo_id: Number(photoId) });
      this.publication = { ...(this.publication || {}), photo_id: Number(photoId) };
      this.photoPickerOpen = false;
      this.selectedPhotoIds = new Set();
      this.success = 'Photo s\u00e9lectionn\u00e9e.';
      this.render();
    } catch (error) {
      this.error = error?.data?.detail || error?.message || 'Impossible de s\u00e9lectionner la photo.';
      this.render();
    } finally {
      this.actionInFlight = null;
    }
  }

  _esc(text) {
    return String(text ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  destroy() {
    if (this.element && this.element.parentNode) this.element.parentNode.removeChild(this.element);
    this.element = null;
  }
}

export function createCommunityManagerStudioPage(router, publicationId, options, onBack) {
  return new CommunityManagerStudioPage(router, publicationId, options, onBack);
}
