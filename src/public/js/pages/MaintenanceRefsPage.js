import { authStore } from '../stores/auth.js';
import { listEquipmentTypes } from '../services/equipmentApi.js';
import { notifyError } from '../utils/uiError.js';
import { renderLoadingState, renderErrorState, renderEmptyState } from '../components/DataState.js';

function escapeHtml(s) { return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }

export class MaintenanceRefsPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.equipmentTypes = [];
    this.loading = false;
    this.error = null;
    this._hasLoaded = false;
    this._loadSeq = 0;
  }

  async initialize() {
    // Chargement fait via loadData() par le conteneur.
  }

  async _loadEquipmentTypes() {
    try {
      const r = await listEquipmentTypes({ page_size: 1000, is_active: true });
      this.equipmentTypes = r.items || [];
      this.error = null;
    } catch (e) {
      this.equipmentTypes = [];
      this.error = e?.message || 'Erreur lors du chargement des types d\'équipement';
      notifyError(e, "Erreur lors du chargement des référentiels maintenance");
    }
  }

  async loadData() {
    const seq = ++this._loadSeq;
    this.loading = true;
    this.error = null;
    this._renderTypes();
    try {
      await this._loadEquipmentTypes();
    } finally {
      // Ne jamais laisser loading=true bloqué en cas d'exception inattendue.
      if (seq === this._loadSeq) {
        this.loading = false;
        this._hasLoaded = true;
        this._renderTypes();
      }
    }
  }

  _renderTypes() {
    if (!this.element) return;
    const container = this.element.querySelector('[data-types-list]');
    if (!container) return;
    if (this.loading || !this._hasLoaded) {
      container.innerHTML = renderLoadingState('Chargement des référentiels…');
      return;
    }
    if (this.error) {
      container.innerHTML = renderErrorState(this.error, 'Réessayer');
      container.querySelector('[data-action="retry"]')?.addEventListener('click', () => { void this.loadData(); });
      return;
    }
    if (this.equipmentTypes.length === 0) {
      container.innerHTML = renderEmptyState('Aucun type d\'équipement');
      return;
    }
    container.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>Code</th>
            <th>Nom</th>
            <th>Description</th>
            <th>Statut</th>
          </tr>
        </thead>
        <tbody>
          ${this.equipmentTypes.map(t => `
            <tr>
              <td><code>${escapeHtml(t.code || '-')}</code></td>
              <td>${escapeHtml(t.name || '-')}</td>
              <td>${escapeHtml(t.description || '-')}</td>
              <td><span class="status-badge status-${t.is_active ? 'active' : 'inactive'}">${t.is_active ? 'Actif' : 'Inactif'}</span></td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content maintenance-page';
    const canManage = authStore.hasPermission('maintenance.manage_referentials');
    this.element.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <h1>Référentiels Maintenance</h1>
          <p class="page-subtitle">Types d’équipements et données de référence</p>
        </div>
      </div>

      <div class="refs-section">
        <h3>Types d’équipements</h3>
        <p class="section-desc">Les types d’équipements sont gérés dans le module Équipements. ${canManage ? '<a href="/equipment/refs">Gérer les types</a>' : ''}</p>
        <div data-types-list></div>
      </div>
    `;
    // État initial immédiat (chargement puis données) pour éviter une zone blanche au retour.
    this._renderTypes();
    return this.element;
  }

  destroy() {
    if (this.element) this.element.remove();
    this.element = null;
  }
}

export function createMaintenanceRefsPage(router) { return new MaintenanceRefsPage(router); }
