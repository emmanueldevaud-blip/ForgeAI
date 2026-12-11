import { authStore } from '../stores/auth.js';
import { notifyError } from '../utils/uiError.js';
import {
  renderEmptyState,
  renderErrorState,
  renderLoadingState,
} from '../components/DataState.js';
import { toast } from '../components/Toast.js';
import {
  getAgendaGroups,
  getAgendaSettings,
  updateAgendaSettings,
} from '../services/agendaApi.js?v=2';

const GROUP_SOURCE_LABELS = {
  ad: 'Active Directory',
  local: 'Local',
};

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;',
  }[char]));
}

export class AgendaSettingsPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.groups = [];
    this.groupIds = [];
    this.message = '';
    this.error = null;
    this.loading = true;
  }

  get canManage() {
    return authStore.hasAnyPermission(['agenda.settings', 'agenda.manage']);
  }

  async initialize() {
    if (!this.canManage) {
      this.loading = false;
      this.renderState();
      return;
    }
    this.error = null;
    this.message = '';
    this.loading = true;
    this.renderState();
    try {
      const settings = await getAgendaSettings();
      this.groupIds = settings?.planning_group_ids || [];
    } catch (error) {
      notifyError(error, 'Erreur chargement des paramètres agenda');
      this.error = error;
      this.loading = false;
      this.renderState();
      return;
    }
    try {
      const groupsResponse = await getAgendaGroups();
      if (!groupsResponse || !Array.isArray(groupsResponse.groups)) {
        notifyError(new Error('Réponse inattendue du serveur pour la liste des groupes.'), 'Erreur chargement des groupes agenda');
        this.error = new Error('Réponse inattendue du serveur pour la liste des groupes.');
        this.groups = [];
        this.loading = false;
        this.renderState();
        return;
      }
      this.groups = groupsResponse.groups;
    } catch (error) {
      notifyError(error, 'Erreur chargement des groupes agenda');
      this.error = error;
      this.groups = [];
    } finally {
      this.loading = false;
    }
    this.renderState();
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content agenda-page';
    this.renderState();
    return this.element;
  }

  destroy() {
    if (this.element) this.element.remove();
    this.element = null;
  }

  renderState() {
    if (!this.element) return;
    this.element.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <h1>Paramètres de l’agenda</h1>
          <p class="page-subtitle">Groupes affichés dans le planning par bureau.</p>
        </div>
        <div class="page-header-right">
          <a href="/agenda/import-excel" class="btn btn-primary btn-sm" data-link>Importer Excel</a>
          <button type="button" class="btn btn-secondary btn-sm" data-action="back">← Planning</button>
        </div>
      </div>
      ${this._bodyHtml()}
    `;
    this._bind();
  }

  _bodyHtml() {
    if (!this.canManage) {
      return `
        <div class="card">
          <div class="card-body">
            ${renderErrorState('Accès refusé : la permission « agenda.settings » est requise pour configurer l’agenda.')}
          </div>
        </div>`;
    }

    if (this.loading) {
      return `
        <div class="card">
          <div class="card-body">
            ${renderLoadingState('Chargement des paramètres…')}
          </div>
        </div>`;
    }

    if (this.error) {
      return `
        <div class="card">
          <div class="card-body">
            ${renderErrorState(this.error.message || 'Impossible de charger les paramètres', 'Réessayer')}
          </div>
        </div>`;
    }

    const selected = new Set(this.groupIds.map(Number));
    const rows = this.groups.length
      ? this.groups.map(group => `
          <label class="agenda-check agenda-settings-group">
            <input type="checkbox" name="planning_group" value="${group.id}" ${selected.has(group.id) ? 'checked' : ''}>
            <span>
              <strong>${escapeHtml(group.description || group.name)}</strong>
              <span class="agenda-room-meta">${escapeHtml(GROUP_SOURCE_LABELS[group.source] || group.source)} · ${group.user_count} membre${group.user_count > 1 ? 's' : ''}</span>
            </span>
          </label>`).join('')
      : renderEmptyState('Aucun groupe disponible dans l’annuaire.');

    return `
      <section class="card agenda-section">
        <header class="agenda-section-header">
          <div>
            <h2>Groupes du planning</h2>
            <p class="agenda-section-desc">
              Cochez les groupes dont les membres apparaissent dans le planning par bureau,
              même sans présence renseignée. Les personnes déjà inscrites restent toujours visibles.
            </p>
          </div>
        </header>
        <form data-agenda-settings-form class="card-body agenda-section-body">
          <div class="agenda-settings-groups">${rows}</div>
          <div class="form-actions">
            <button class="btn btn-primary" type="submit">Enregistrer</button>
            <span data-settings-message role="status">${escapeHtml(this.message)}</span>
          </div>
        </form>
      </section>`;
  }

  _bind() {
    this.element.querySelector('[data-action="back"]')?.addEventListener('click', () => {
      this.router.navigate('/agenda');
    });
    this.element.querySelector('[data-action="retry"]')?.addEventListener('click', async () => {
      await this.initialize();
      this.renderState();
    });

    const form = this.element.querySelector('[data-agenda-settings-form]');
    form?.addEventListener('submit', async event => {
      event.preventDefault();
      const groupIds = [...form.querySelectorAll('input[name="planning_group"]:checked')]
        .map(input => Number(input.value));
      const submit = form.querySelector('button[type="submit"]');
      if (submit) submit.disabled = true;
      try {
        const settings = await updateAgendaSettings(groupIds);
        this.groupIds = settings?.planning_group_ids || groupIds;
        this.error = null;
        this.message = 'Paramètres enregistrés.';
        toast.show('Paramètres enregistrés', 'success');
      } catch (error) {
        this.message = '';
        notifyError(error, 'Échec de l’enregistrement des paramètres agenda');
      } finally {
        if (submit) submit.disabled = false;
      }
      this.renderState();
    });
  }
}

export function createAgendaSettingsPage(router) {
  return new AgendaSettingsPage(router);
}
