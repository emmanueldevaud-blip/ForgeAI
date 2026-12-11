import { Table } from '../components/Table.js';
import { authStore } from '../stores/auth.js';
import { listProviders, getProvider, createProvider, updateProvider } from '../services/maintenanceApi.js';
import { toast } from '../components/Toast.js';
import { notifyError } from '../utils/uiError.js';
import { renderLoadingState, renderErrorState } from '../components/DataState.js';

function escapeHtml(s) { return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }

export class MaintenanceProvidersPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.items = [];
    this.total = 0;
    this.page = 1;
    this.pageSize = 20;
    this.totalPages = 1;
    this.sortBy = 'name';
    this.sortOrder = 'asc';
    this.search = '';
    this.filters = { is_active: '' };
    this.table = null;
    this._authUnsubscribe = null;
    this.loading = false;
    this.error = null;
    this._loadSeq = 0;
  }

  async initialize() {
    this.table = new Table({
      columns: [
        { key: 'name', label: 'Nom', sortable: true },
        { key: 'contact_name', label: 'Contact', sortable: false, render: (item) => escapeHtml(item.contact_name || '-') },
        { key: 'email', label: 'Email', sortable: false, render: (item) => escapeHtml(item.email || '-') },
        { key: 'phone', label: 'Téléphone', sortable: false, render: (item) => escapeHtml(item.phone || '-') },
        { key: 'contract_reference', label: 'Réf. contrat', sortable: false, render: (item) => escapeHtml(item.contract_reference || '-') },
        { key: 'is_active', label: 'Statut', sortable: true, render: (item) => `<span class="status-badge status-${item.is_active ? 'active' : 'inactive'}">${item.is_active ? 'Actif' : 'Inactif'}</span>` },
      ],
      actions: [
        { key: 'view', label: 'Voir', icon: 'eye' },
        { key: 'edit', label: 'Modifier', icon: 'edit', disabled: () => !authStore.hasPermission('maintenance.manage_providers') },
      ],
      onAction: (action, item) => this._handleAction(action, item),
      onSort: (column, order) => {
        this.sortBy = column;
        this.sortOrder = order;
        this.page = 1;
        void this.loadData();
      },
      // TODO(Table.js, Vague 3): emptyMessage est mémorisé mais non affiché par _renderEmptyState().
      emptyMessage: 'Aucun prestataire trouvé',
    });
    this._authUnsubscribe = authStore.subscribe(() => { if (this.element) this.renderTableState(); });
  }

  async loadData() {
    const seq = ++this._loadSeq;
    this.loading = true;
    this.error = null;
    this.renderTableState();
    try {
      const params = { page: this.page, page_size: this.pageSize, sort_by: this.sortBy, sort_order: this.sortOrder };
      if (this.search) params.search = this.search;
      if (this.filters.is_active !== '') params.is_active = this.filters.is_active;
      const r = await listProviders(params);
      if (seq !== this._loadSeq) return; // réponse obsolète
      this.items = r.items || [];
      this.total = r.total || 0;
      this.totalPages = r.total_pages || 1;
    } catch (e) {
      if (seq !== this._loadSeq) return;
      this.error = e?.message || 'Erreur lors du chargement des prestataires';
      notifyError(e, 'Erreur chargement des prestataires');
    } finally {
      if (seq === this._loadSeq) {
        this.loading = false;
        this.renderTableState();
      }
    }
  }

  renderTableState() {
    if (!this.element) return;
    const countEl = this.element.querySelector('[data-count]');
    if (countEl) countEl.textContent = `${this.total} prestataire${this.total > 1 ? 's' : ''}`;
    const tableContainer = this.element.querySelector('[data-table]');
    if (tableContainer) {
      if (this.loading) {
        tableContainer.innerHTML = renderLoadingState('Chargement des prestataires…');
      } else if (this.error) {
        tableContainer.innerHTML = renderErrorState(this.error, 'Réessayer');
        tableContainer.querySelector('[data-action="retry"]')?.addEventListener('click', () => { void this.loadData(); });
      } else {
        this.table.setData({ items: this.items, total: this.total, page: this.page, pageSize: this.pageSize, totalPages: this.totalPages, sortBy: this.sortBy, sortOrder: this.sortOrder });
        tableContainer.innerHTML = '';
        tableContainer.appendChild(this.table.render());
      }
    }
    const pageInfo = this.element.querySelector('[data-page-info]');
    if (pageInfo) pageInfo.textContent = `Page ${this.page} / ${this.totalPages}`;
    const prevBtn = this.element.querySelector('[data-page="prev"]');
    const nextBtn = this.element.querySelector('[data-page="next"]');
    if (prevBtn) prevBtn.disabled = this.page <= 1;
    if (nextBtn) nextBtn.disabled = this.page >= this.totalPages;
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content maintenance-page';
    this.element.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <h1>Prestataires</h1>
          <p class="page-subtitle">Gestion des prestataires de maintenance</p>
        </div>
        <div class="page-header-right">
          <button class="btn btn-secondary" data-action="goto-maintenance-dashboard">Tableau de bord</button>
          ${authStore.hasPermission('maintenance.manage_providers') ? '<button class="btn btn-primary" data-action="create">+ Nouveau prestataire</button>' : ''}
        </div>
      </div>
      <div class="page-filters">
        <label class="sr-only" for="providers-search">Rechercher un prestataire</label>
        <input id="providers-search" type="text" class="form-input" placeholder="Rechercher..." data-filter="search" value="${escapeHtml(this.search)}">
        <select class="form-select" data-filter="is_active">
          <option value="">Tous</option>
          <option value="true" ${this.filters.is_active === 'true' ? 'selected' : ''}>Actifs</option>
          <option value="false" ${this.filters.is_active === 'false' ? 'selected' : ''}>Inactifs</option>
        </select>
      </div>
      <div data-table></div>`;

    this.element.querySelector('[data-action="create"]')?.addEventListener('click', () => this._showFormModal(null));
    this.element.querySelector('[data-action="goto-maintenance-dashboard"]')?.addEventListener('click', () => this.router?.navigate('/maintenance/dashboard'));
    const searchInput = this.element.querySelector('[data-filter="search"]');
    let debounce = null;
    searchInput?.addEventListener('input', (e) => { clearTimeout(debounce); debounce = setTimeout(() => { this.search = e.target.value; this.page = 1; void this.loadData(); }, 300); });
    this.element.querySelector('[data-filter="is_active"]')?.addEventListener('change', (e) => { this.filters.is_active = e.target.value; this.page = 1; void this.loadData(); });
    this.renderTableState();
    return this.element;
  }

  async _handleAction(action, item) {
    if (action === 'view' || action === 'edit') {
      try {
        const full = await getProvider(item.id);
        await this._showFormModal(full, action === 'view');
      } catch (e) {
        notifyError(e, 'Erreur chargement du prestataire');
      }
    }
  }

  async _showFormModal(provider, readOnly = false) {
    const isEdit = !!provider;
    const canSave = !readOnly && authStore.hasPermission('maintenance.manage_providers');
    const ro = readOnly ? 'disabled' : '';
    const p = provider || {};
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay';
    overlay.innerHTML = `
      <div class="modal">
        <div class="modal-content">
          <div class="modal-header">
            <h2>${readOnly ? 'Détail du prestataire' : (isEdit ? 'Modifier le prestataire' : 'Nouveau prestataire')}</h2>
            <button class="modal-close" data-action="close" aria-label="Fermer">&times;</button>
          </div>
          <div class="modal-body">
            <form data-form>
              <div class="form-row">
                <label><span>Nom *</span><input name="name" value="${escapeHtml(p.name || '')}" required maxlength="200" ${ro}></label>
                <label><span>Nom du contact</span><input name="contact_name" value="${escapeHtml(p.contact_name || '')}" maxlength="200" ${ro}></label>
              </div>
              <div class="form-row">
                <label><span>Email</span><input type="email" name="email" value="${escapeHtml(p.email || '')}" maxlength="200" ${ro}></label>
                <label><span>Téléphone</span><input name="phone" value="${escapeHtml(p.phone || '')}" maxlength="50" ${ro}></label>
              </div>
              <div class="form-row">
                <label><span>Référence contrat</span><input name="contract_reference" value="${escapeHtml(p.contract_reference || '')}" maxlength="100" ${ro}></label>
                <label class="checkbox-inline"><span>Actif</span><input type="checkbox" name="is_active" ${p.is_active !== false ? 'checked' : ''} ${ro}></label>
              </div>
              <div class="form-row">
                <label class="form-row-full"><span>Adresse</span><textarea name="address" rows="2" ${ro}>${escapeHtml(p.address || '')}</textarea></label>
              </div>
              <div class="form-row">
                <label class="form-row-full"><span>Notes</span><textarea name="notes" rows="3" ${ro}>${escapeHtml(p.notes || '')}</textarea></label>
              </div>
            </form>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" data-action="close">${readOnly ? 'Fermer' : 'Annuler'}</button>
            ${canSave ? '<button type="button" class="btn btn-primary" data-action="submit-form">Enregistrer</button>' : ''}
          </div>
        </div>
      </div>`;
    const close = () => overlay.remove();
    overlay.querySelectorAll('[data-action="close"]').forEach(btn => btn.addEventListener('click', close));
    overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });

    const submit = async () => {
      const form = overlay.querySelector('[data-form]');
      if (!form?.reportValidity()) return;
      const fd = new FormData(form);
      const data = {};
      for (const [k, v] of fd.entries()) { if (v !== '') data[k] = v; }
      data.is_active = form.querySelector('[name="is_active"]')?.checked ?? true;
      try {
        if (isEdit) { await updateProvider(provider.id, data); toast.success('Prestataire mis à jour'); }
        else { await createProvider(data); toast.success('Prestataire créé'); }
        close();
        void this.loadData();
      } catch (e) {
        notifyError(e, 'Erreur lors de la sauvegarde');
      }
    };
    overlay.querySelector('[data-action="submit-form"]')?.addEventListener('click', submit);
    overlay.querySelector('[data-form]')?.addEventListener('submit', (e) => { e.preventDefault(); submit(); });
    document.body.appendChild(overlay);
  }

  destroy() {
    this._authUnsubscribe?.();
    if (this.element) this.element.remove();
    this.element = null;
  }
}

export function createMaintenanceProvidersPage(router) { return new MaintenanceProvidersPage(router); }
