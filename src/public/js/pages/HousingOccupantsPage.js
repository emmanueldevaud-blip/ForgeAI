import { Table } from '../components/Table.js';
import { authStore } from '../stores/auth.js';
import { toast as sharedToast } from '../components/Toast.js';
import { confirmModal } from '../components/Modal.js';
import {
  listOccupants,
  getOccupant,
  createOccupant,
  updateOccupant,
  deleteOccupant,
} from '../services/housingApi.js';

export class HousingOccupantsPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.items = [];
    this.total = 0;
    this.page = 1;
    this.pageSize = 20;
    this.totalPages = 1;
    this.sortBy = 'last_name';
    this.sortOrder = 'asc';
    this.search = '';
    this.table = null;
    this._authUnsubscribe = null;
  }

  async initialize() {
    this.table = new Table({
      columns: [
        { key: 'last_name', label: 'Nom', sortable: true },
        { key: 'first_name', label: 'Pr?nom', sortable: true },
        { key: 'email', label: 'Email', sortable: true },
        { key: 'phone', label: 'T?l?phone', sortable: false },
      ],
      actions: [
        {
          key: 'edit',
          label: 'Modifier',
          icon: 'edit',
          disabled: (item) => !authStore.hasPermission('housing.manage_occupants'),
        },
        {
          key: 'delete',
          label: 'Supprimer',
          icon: 'trash',
          variant: 'danger',
          disabled: (item) => !authStore.hasPermission('housing.manage_occupants'),
        },
      ],
      onAction: (action, item) => this._handleAction(action, item),
      emptyMessage: 'Aucun occupant trouv?',
    });
    this._authUnsubscribe = authStore.subscribe(() => {
      if (this.element) this.renderTableState();
    });
  }

  async loadData() {
    this.loading = true;
    this.error = null;
    this.renderTableState();
    try {
      const params = {
        page: this.page,
        page_size: this.pageSize,
        sort_by: this.sortBy,
        sort_order: this.sortOrder,
      };
      if (this.search) params.search = this.search;

      const response = await listOccupants(params);
      this.items = response.items || [];
      this.total = response.total || 0;
      this.totalPages = response.total_pages || 1;
      this.error = null;
    } catch (error) {
      this.error = error?.message || 'Erreur lors du chargement des occupants';
      this.toast('Erreur lors du chargement des occupants', 'error');
    } finally {
      this.loading = false;
      this.renderTableState();
    }
  }

  renderTableState() {
    if (!this.element) return;

    const countEl = this.element.querySelector('[data-count]');
    if (countEl) countEl.textContent = `${this.total} occupant${this.total > 1 ? 's' : ''}`;

    const tableContainer = this.element.querySelector('[data-table]');
    if (tableContainer) {
      if (this.loading) {
        tableContainer.innerHTML = '<div class="data-state data-state--loading"><div class="spinner"></div><p>Chargement des occupants...</p></div>';
      } else if (this.error) {
        tableContainer.innerHTML = `<div class="data-state data-state--error"><p>${this.error}</p><button class="btn btn-secondary" data-retry-occupants>Réessayer</button></div>`;
        tableContainer.querySelector('[data-retry-occupants]')?.addEventListener('click', () => this.loadData());
      } else {
        this.table.setData({
          items: this.items,
          total: this.total,
          page: this.page,
          pageSize: this.pageSize,
          totalPages: this.totalPages,
          sortBy: this.sortBy,
          sortOrder: this.sortOrder,
        });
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
    this.element.className = 'page-content housing-page';
    this.element.innerHTML = `
      <div class="page-filters" style="display:flex;align-items:center;justify-content:space-between;gap:var(--spacing-3);">
        <input type="text" class="form-input" style="width:min(100%, 320px);" placeholder="Rechercher..." data-filter="search" value="${this.search}">
        ${authStore.hasPermission('housing.manage_occupants') ? '<button class="btn btn-primary" data-action="create">+ Nouvel occupant</button>' : ''}
      </div>
      <div class="page-info"><span data-count>${this.total} occupant${this.total > 1 ? 's' : ''}</span></div>
      <div data-table></div>
      <div class="pagination">
        <button class="btn btn-secondary" data-page="prev" ${this.page <= 1 ? 'disabled' : ''}>Pr?c?dent</button>
        <span data-page-info>Page ${this.page} / ${this.totalPages}</span>
        <button class="btn btn-secondary" data-page="next" ${this.page >= this.totalPages ? 'disabled' : ''}>Suivant</button>
      </div>
    `;

    this._setupEventListeners();
    this.renderTableState();
    return this.element;
  }

  _setupEventListeners() {
    const searchInput = this.element.querySelector('[data-filter="search"]');
    if (searchInput) {
      searchInput.addEventListener('input', (e) => {
        clearTimeout(this._searchTimeout);
        this._searchTimeout = setTimeout(() => {
          this.search = e.target.value;
          this.page = 1;
          this.loadData();
        }, 300);
      });
    }

    this.element.querySelector('[data-action="create"]')?.addEventListener('click', () => this._showCreateModal());

    this.element.querySelector('[data-page="prev"]')?.addEventListener('click', () => {
      if (this.page > 1) { this.page--; this.loadData(); }
    });
    this.element.querySelector('[data-page="next"]')?.addEventListener('click', () => {
      if (this.page < this.totalPages) { this.page++; this.loadData(); }
    });
  }

  async _handleAction(action, item) {
    if (action === 'edit') {
      await this._showEditModal(item);
    } else if (action === 'delete') {
      await this._deleteOccupant(item);
    }
  }

  async _showCreateModal() {
    await this._showOccupantModal(null);
  }

  async _showEditModal(item) {
    try {
      const full = await getOccupant(item.id);
      await this._showOccupantModal(full);
    } catch (e) {
      this._showToast(e.message || 'Erreur lors du chargement', 'error');
    }
  }

  async _showOccupantModal(occupant) {
    const isEdit = !!occupant;
    const title = isEdit ? `Modifier: ${occupant.first_name} ${occupant.last_name}` : 'Nouvel occupant';

    const modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.innerHTML = `
      <div class="modal">
        <div class="modal-content">
          <div class="modal-header">
            <h2>${title}</h2>
            <button class="modal-close" data-action="close" aria-label="Fermer">&times;</button>
          </div>
          <div class="modal-body">
            <form data-form>
              <div class="form-row">
                <label><span>Pr?nom *</span><input name="first_name" value="${isEdit ? (occupant.first_name || '') : ''}" required maxlength="100"></label>
                <label><span>Nom *</span><input name="last_name" value="${isEdit ? (occupant.last_name || '') : ''}" required maxlength="100" style="text-transform:uppercase"></label>
              </div>
              <div class="form-row">
                <label><span>Email *</span><input type="email" name="email" value="${isEdit ? (occupant.email || '') : ''}" required maxlength="200"></label>
                <label><span>T?l?phone *</span><input name="phone" value="${isEdit ? (occupant.phone || '') : ''}" required maxlength="50"></label>
              </div>
            </form>
          </div>
          <div class="modal-footer">
            <button class="btn btn-secondary" data-action="close">Annuler</button>
            <button class="btn btn-primary" data-action="save">${isEdit ? 'Enregistrer' : 'Créer'}</button>
          </div>
        </div>
      </div>
    `;

    document.body.appendChild(modal);
    modal.querySelectorAll('[data-action="close"]').forEach((btn) => {
      btn.addEventListener('click', () => modal.remove());
    });
    modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });

    modal.querySelector('[data-action="save"]')?.addEventListener('click', async () => {
      const form = modal.querySelector('[data-form]');
      const fd = new FormData(form);
      const data = {};
      for (const [k, v] of fd.entries()) {
        if (v === '') continue;
        data[k] = v;
      }
      if (!data.first_name || !data.last_name || !data.email || !data.phone) {
        this._showToast('Les champs Nom, Prénom, Téléphone et Email sont obligatoires', 'error');
        return;
      }
      try {
        if (isEdit) {
          await updateOccupant(occupant.id, data);
        } else {
          await createOccupant(data);
        }
        modal.remove();
        this.loadData();
        this._showToast(isEdit ? 'Occupant modifié' : 'Occupant créé');
      } catch (e) {
        this._showToast(e.message || 'Erreur lors de la sauvegarde', 'error');
      }
    });
  }

  async _deleteOccupant(occupant) {
    const ok = await confirmModal({
      title: "Supprimer l'occupant",
      message: `Supprimer l'occupant ${occupant.first_name} ${occupant.last_name} ?`,
      confirmLabel: 'Supprimer',
      cancelLabel: 'Annuler',
      danger: true,
    });
    if (!ok) return;
    try {
      await deleteOccupant(occupant.id);
      await this.loadData();
      this._showToast('Occupant supprimé');
    } catch (e) {
      this._showToast(e.message || 'Erreur lors de la suppression', 'error');
    }
  }

  _showToast(message, type = 'success') {
    sharedToast.show(message, type, 3000);
  }

  destroy() {
    clearTimeout(this._searchTimeout);
    this._searchTimeout = null;
    this._authUnsubscribe?.();
    if (this.element) this.element.remove();
    this.element = null;
  }
}

export function createHousingOccupantsPage(router) {
  return new HousingOccupantsPage(router);
}
