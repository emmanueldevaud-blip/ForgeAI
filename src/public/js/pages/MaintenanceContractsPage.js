import { Table } from '../components/Table.js';
import { authStore } from '../stores/auth.js';
import { listContracts, getContract, createContract, updateContract, listProviders, listContractAttachments, uploadContractAttachment, deleteContractAttachment } from '../services/maintenanceApi.js?v=2';
import { confirmModal } from '../components/Modal.js';
import { toast } from '../components/Toast.js';
import { notifyError } from '../utils/uiError.js';
import { renderLoadingState, renderErrorState } from '../components/DataState.js';

function formatDate(d) { return d ? new Date(d).toLocaleDateString('fr-FR') : '-'; }
function escapeHtml(s) { return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
function formatBytes(n) { if (n == null) return ''; if (n < 1024) return `${n} o`; if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} Ko`; return `${(n / (1024 * 1024)).toFixed(1)} Mo`; }

export class MaintenanceContractsPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.items = [];
    this.total = 0;
    this.page = 1;
    this.pageSize = 20;
    this.totalPages = 1;
    this.sortBy = 'subject';
    this.sortOrder = 'asc';
    this.search = '';
    this.filters = { provider_id: '', is_active: '' };
    this.table = null;
    this.providers = [];
    this._authUnsubscribe = null;
    this.loading = false;
    this.error = null;
    this._loadSeq = 0;
  }

  async initialize() {
    this.table = new Table({
      columns: [
        { key: 'reference', label: 'Référence', sortable: true },
        { key: 'subject', label: 'Objet', sortable: true },
        { key: 'provider', label: 'Prestataire', sortable: false, render: (item) => escapeHtml(item.provider?.name || '-') },
        { key: 'start_date', label: 'Début', sortable: true, render: (item) => formatDate(item.start_date) },
        { key: 'end_date', label: 'Fin', sortable: true, render: (item) => formatDate(item.end_date) },
        { key: 'cost', label: 'Coût', sortable: false, render: (item) => (item.cost != null && item.cost !== '') ? `${Number(item.cost).toFixed(2)} €` : '-' },
        { key: 'is_active', label: 'Statut', sortable: true, render: (item) => `<span class="status-badge status-${item.is_active ? 'active' : 'inactive'}">${item.is_active ? 'Actif' : 'Inactif'}</span>` },
      ],
      actions: [
        { key: 'view', label: 'Voir', icon: 'eye' },
        { key: 'edit', label: 'Modifier', icon: 'edit', disabled: () => !authStore.hasPermission('maintenance.manage_contracts') },
      ],
      onAction: (action, item) => this._handleAction(action, item),
      onSort: (column, order) => {
        this.sortBy = column;
        this.sortOrder = order;
        this.page = 1;
        void this.loadData();
      },
      // TODO(Table.js, Vague 3): emptyMessage est mémorisé mais non affiché par _renderEmptyState().
      emptyMessage: 'Aucun contrat trouvé',
    });
    this._authUnsubscribe = authStore.subscribe(() => { if (this.element) this.renderTableState(); });
    await this._loadProviders();
  }

  async _loadProviders() {
    try {
      const r = await listProviders({ page_size: 1000, is_active: true });
      this.providers = r.items || [];
    } catch (e) {
      this.providers = [];
      // Ne pas échouer silencieusement: le filtre prestataire serait vide sans explication.
      notifyError(e, 'Impossible de charger les prestataires pour le filtre');
    }
  }

  async loadData() {
    const seq = ++this._loadSeq;
    this.loading = true;
    this.error = null;
    this.renderTableState();
    try {
      const params = { page: this.page, page_size: this.pageSize, sort_by: this.sortBy, sort_order: this.sortOrder };
      if (this.search) params.search = this.search;
      if (this.filters.provider_id) params.provider_id = this.filters.provider_id;
      if (this.filters.is_active !== '') params.is_active = this.filters.is_active;
      const r = await listContracts(params);
      if (seq !== this._loadSeq) return; // réponse obsolète
      this.items = r.items || [];
      this.total = r.total || 0;
      this.totalPages = r.total_pages || 1;
    } catch (e) {
      if (seq !== this._loadSeq) return;
      this.error = e?.message || 'Erreur lors du chargement des contrats';
      notifyError(e, 'Erreur chargement des contrats');
    } finally {
      if (seq === this._loadSeq) {
        this.loading = false;
        this.renderTableState();
      }
    }
  }

  renderTableState() {
    if (!this.element) return;
    const tableContainer = this.element.querySelector('[data-table]');
    if (tableContainer) {
      if (this.loading) {
        tableContainer.innerHTML = renderLoadingState('Chargement des contrats…');
      } else if (this.error) {
        tableContainer.innerHTML = renderErrorState(this.error, 'Réessayer');
        tableContainer.querySelector('[data-action="retry"]')?.addEventListener('click', () => { void this.loadData(); });
      } else {
        this.table.setData({ items: this.items, total: this.total, page: this.page, pageSize: this.pageSize, totalPages: this.totalPages, sortBy: this.sortBy, sortOrder: this.sortOrder });
        tableContainer.innerHTML = '';
        tableContainer.appendChild(this.table.render());
      }
    }
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content maintenance-page';
    this.element.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <h1>Contrats de maintenance</h1>
          <p class="page-subtitle">Suivi des contrats prestataires</p>
        </div>
        <div class="page-header-right">
          <button class="btn btn-secondary" data-action="goto-maintenance-dashboard">Tableau de bord</button>
          ${authStore.hasPermission('maintenance.manage_contracts') ? '<button class="btn btn-primary" data-action="create">+ Nouveau contrat</button>' : ''}
        </div>
      </div>
      <div class="page-filters">
        <label class="sr-only" for="contracts-search">Rechercher un contrat</label>
        <input id="contracts-search" type="text" class="form-input" placeholder="Rechercher..." data-filter="search" value="${escapeHtml(this.search)}">
        <label class="sr-only" for="contracts-provider-filter">Filtrer par prestataire</label>
        <select id="contracts-provider-filter" class="form-select" data-filter="provider">
          <option value="">Tous les prestataires</option>
          ${this.providers.map(p => `<option value="${p.id}" ${this.filters.provider_id == p.id ? 'selected' : ''}>${escapeHtml(p.name)}</option>`).join('')}
        </select>
        <label class="sr-only" for="contracts-status-filter">Filtrer par statut</label>
        <select id="contracts-status-filter" class="form-select" data-filter="is_active">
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
    searchInput?.addEventListener('input', (e) => {
      clearTimeout(debounce);
      debounce = setTimeout(() => { this.search = e.target.value; this.page = 1; void this.loadData(); }, 300);
    });
    this.element.querySelector('[data-filter="provider"]')?.addEventListener('change', (e) => { this.filters.provider_id = e.target.value; this.page = 1; void this.loadData(); });
    this.element.querySelector('[data-filter="is_active"]')?.addEventListener('change', (e) => { this.filters.is_active = e.target.value; this.page = 1; void this.loadData(); });
    this.renderTableState();
    return this.element;
  }

  async _handleAction(action, item) {
    if (action === 'view' || action === 'edit') {
      try {
        const full = await getContract(item.id);
        this._showFormModal(full, action === 'view');
      } catch (e) {
        notifyError(e, 'Erreur chargement du contrat');
      }
    }
  }

  _buildFormFields(contract, readOnly) {
    const c = contract || {};
    const ro = readOnly ? 'disabled' : '';
    return `
      <div class="form-row">
        <label><span>Objet *</span><input name="subject" value="${escapeHtml(c.subject || '')}" required maxlength="300" ${ro}></label>
        <label><span>Référence *</span><input name="reference" value="${escapeHtml(c.reference || '')}" required maxlength="100" ${ro}></label>
      </div>
      <div class="form-row">
        <label><span>Prestataire *</span><select name="provider_id" required ${ro}>
          <option value="">-- Sélectionner --</option>
          ${this.providers.map(p => `<option value="${p.id}" ${c.provider_id == p.id ? 'selected' : ''}>${escapeHtml(p.name)}</option>`).join('')}
        </select></label>
        <label><span>Périodicité</span><input name="periodicity" value="${escapeHtml(c.periodicity || '')}" maxlength="50" placeholder="ex: annuelle, mensuelle" ${ro}></label>
      </div>
      <div class="form-row">
        <label><span>Date début *</span><input type="date" name="start_date" value="${c.start_date || ''}" required ${ro}></label>
        <label><span>Date fin</span><input type="date" name="end_date" value="${c.end_date || ''}" ${ro}></label>
      </div>
      <div class="form-row">
        <label><span>Date renouvellement</span><input type="date" name="renewal_date" value="${c.renewal_date || ''}" ${ro}></label>
        <label><span>Coût</span><input type="number" name="cost" step="0.01" min="0" value="${c.cost ?? ''}" ${ro}></label>
      </div>
      <div class="form-row">
        <label class="form-row-full"><span>Notes</span><textarea name="notes" rows="3" ${ro}>${escapeHtml(c.notes || '')}</textarea></label>
      </div>
      <div class="form-row">
        <label class="checkbox-inline"><span>Actif</span><input type="checkbox" name="is_active" ${c.is_active !== false ? 'checked' : ''} ${ro}></label>
      </div>`;
  }

  _showFormModal(contract, readOnly = false) {
    const isEdit = !!contract;
    const canSave = !readOnly && (!isEdit || authStore.hasPermission('maintenance.manage_contracts')) && (isEdit || authStore.hasPermission('maintenance.manage_contracts'));
    const overlay = document.createElement('div');
    overlay.className = 'modal-overlay';

    const tabButtons = isEdit ? `
      <div class="buildings-tabs" role="tablist">
        <button type="button" role="tab" class="tab-button tab-button--active" data-tab="infos" aria-selected="true" aria-controls="panel-infos">Informations</button>
        <button type="button" role="tab" class="tab-button" data-tab="attachments" aria-selected="false" aria-controls="panel-attachments">Pièces jointes <span data-attachments-count>(0)</span></button>
      </div>` : '';

    overlay.innerHTML = `
      <div class="modal">
        <div class="modal-content">
          <div class="modal-header">
            <h2>${readOnly ? 'Détail du contrat' : (isEdit ? 'Modifier le contrat' : 'Nouveau contrat')}</h2>
            <button class="modal-close" data-action="close" aria-label="Fermer">&times;</button>
          </div>
          <div class="modal-body">
            ${tabButtons}
            <div data-tab-panel="infos" role="tabpanel" id="panel-infos">
              <form data-form>
                ${this._buildFormFields(contract, readOnly)}
              </form>
            </div>
            ${isEdit ? `
            <div data-tab-panel="attachments" role="tabpanel" id="panel-attachments" hidden>
              <div class="attachments-layout">
                <div class="attachments-list-col">
                  <div data-attachments-list><em>Chargement...</em></div>
                  ${!readOnly ? '<input type="file" data-attachments-input multiple>' : ''}
                  <div data-attachment-preview style="margin-top:12px;border:1px solid var(--color-border-light);border-radius:var(--radius-sm);min-height:200px;display:flex;align-items:center;justify-content:center;background:var(--color-bg-secondary);overflow:auto;"><em style="color:var(--color-text-secondary);">Sélectionnez un fichier</em></div>
                </div>
              </div>
            </div>` : ''}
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

    // Tabs
    overlay.querySelectorAll('[data-tab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        overlay.querySelectorAll('[data-tab]').forEach(b => { b.classList.remove('tab-button--active'); b.setAttribute('aria-selected', 'false'); });
        btn.classList.add('tab-button--active');
        btn.setAttribute('aria-selected', 'true');
        const tab = btn.dataset.tab;
        overlay.querySelectorAll('[data-tab-panel]').forEach(p => { p.hidden = p.dataset.tabPanel !== tab; });
      });
    });

    // Attachments
    if (isEdit) {
      this._loadAttachments(contract.id, overlay, readOnly);
      const uploadInput = overlay.querySelector('[data-attachments-input]');
      uploadInput?.addEventListener('change', async (e) => {
        const files = Array.from(e.target.files || []);
        for (const file of files) {
          try { await uploadContractAttachment(contract.id, file); toast.success(`Fichier "${file.name}" ajouté`); }
          catch (err) { notifyError(err, `Erreur upload ${file.name}`); }
        }
        e.target.value = '';
        this._loadAttachments(contract.id, overlay, readOnly);
      });
    }

    const submitForm = async () => {
      const form = overlay.querySelector('[data-form]');
      if (!form) return;
      if (!form.reportValidity()) return;
      const fd = new FormData(form);
      const data = {};
      for (const [k, v] of fd.entries()) { if (v !== '') data[k] = v; }
      data.is_active = form.querySelector('[name="is_active"]')?.checked ?? true;
      // Normalize types
      if (data.provider_id) data.provider_id = parseInt(data.provider_id, 10);
      if (data.cost !== undefined) data.cost = data.cost === '' ? null : Number(data.cost);
      // Do not send unsupported legacy fields
      delete data.contract_type;
      delete data.auto_renew;
      delete data.annual_cost;
      delete data.description;
      try {
        if (isEdit) {
          await updateContract(contract.id, data);
          toast.success('Contrat mis à jour');
        } else {
          await createContract(data);
          toast.success('Contrat créé');
        }
        close();
        this.loadData();
      } catch (e) {
        notifyError(e, 'Erreur lors de la sauvegarde');
      }
    };

    overlay.querySelector('[data-action="submit-form"]')?.addEventListener('click', submitForm);
    overlay.querySelector('[data-form]')?.addEventListener('submit', (e) => { e.preventDefault(); submitForm(); });

    document.body.appendChild(overlay);
  }

  async _loadAttachments(contractId, overlay, readOnly = false) {
    const listEl = overlay.querySelector('[data-attachments-list]');
    if (!listEl) return;
    try {
      const attachments = await listContractAttachments(contractId);
      const countEl = overlay.querySelector('[data-attachments-count]');
      if (countEl) countEl.textContent = `(${attachments.length})`;
      if (!attachments.length) {
        listEl.innerHTML = '<p class="empty-message">Aucune pièce jointe</p>';
        return;
      }
      listEl.innerHTML = `
        <table class="data-table">
          <thead><tr><th>Nom</th><th>Taille</th><th>Date</th><th>Actions</th></tr></thead>
          <tbody>
            ${attachments.map(a => `
              <tr>
                <td>${escapeHtml(a.filename)}</td>
                <td>${formatBytes(a.file_size)}</td>
                <td>${formatDate(a.created_at)}</td>
                <td>
                  <button class="btn btn-sm btn-secondary" data-action="preview-attachment" data-id="${a.id}" data-filename="${escapeHtml(a.filename)}" data-mime="${escapeHtml(a.mime_type || '')}">Voir</button>
                  ${!readOnly ? `<button class="btn btn-sm btn-danger" data-action="delete-attachment" data-id="${a.id}" data-filename="${escapeHtml(a.filename)}">Supprimer</button>` : ''}
                </td>
              </tr>`).join('')}
          </tbody>
        </table>`;

      listEl.querySelectorAll('[data-action="preview-attachment"]').forEach(btn => {
        btn.addEventListener('click', () => {
          const preview = overlay.querySelector('[data-attachment-preview]');
          if (!preview) return;
          const id = btn.dataset.id;
          const filename = btn.dataset.filename || 'fichier';
          const mime = btn.dataset.mime || '';
          const url = `/api/v1/maintenance/contract-attachments/${id}/download`;
          if (mime.startsWith('image/')) {
            preview.innerHTML = `<img src="${url}" alt="${escapeHtml(filename)}" style="max-width:100%;max-height:420px;object-fit:contain;">`;
          } else if (mime === 'application/pdf') {
            preview.innerHTML = `<iframe src="${url}" title="${escapeHtml(filename)}" style="width:100%;height:420px;border:0;"></iframe>`;
          } else {
            preview.innerHTML = `<p><a href="${url}" target="_blank" rel="noopener">Ouvrir ${escapeHtml(filename)}</a></p>`;
          }
        });
      });

      listEl.querySelectorAll('[data-action="delete-attachment"]').forEach(btn => {
        btn.addEventListener('click', async () => {
          const ok = await confirmModal({ title: 'Supprimer la pièce jointe', message: `Supprimer "${btn.dataset.filename}" ?`, confirmLabel: 'Supprimer', danger: true });
          if (!ok) return;
          try {
            await deleteContractAttachment(btn.dataset.id);
            toast.success('Pièce jointe supprimée');
            this._loadAttachments(contractId, overlay, readOnly);
          } catch (e) {
            notifyError(e, 'Erreur suppression pièce jointe');
          }
        });
      });
    } catch (e) {
      listEl.innerHTML = '<p class="error-message">Erreur chargement des pièces jointes</p>';
    }
  }

  destroy() {
    this._authUnsubscribe?.();
    if (this.element) this.element.remove();
    this.element = null;
  }
}

export function createMaintenanceContractsPage(router) { return new MaintenanceContractsPage(router); }
