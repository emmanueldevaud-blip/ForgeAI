import { Table } from '../components/Table.js';
import { ConfirmDialog } from '../components/ConfirmDialog.js';
import { notifyError } from '../utils/uiError.js';
import { toast } from '../components/Toast.js';
import { renderLoadingState, renderErrorState, renderEmptyState } from '../components/DataState.js';
import { listExpenses, updateExpense, deleteExpense, listSites, listAccountCodes, listAliases, listCategories, createCategory, updateCategory, updateUncategorizedCategory, deleteCategory, assignSites, analyzeImport, validateImport, reassignReferences, exportMissingSites, createAccountCode, updateAccountCode, deleteAccountCode, createAlias, updateAlias, deleteAlias, createSite, updateSite, updateSiteRooms, deleteSite } from '../services/intendanceApi.js';
import { listRooms, listBuildings } from '../services/buildingsApi.js';
import { getAgendaUsers } from '../services/agendaApi.js';
import { listUsers } from '../services/adminApi.js';
import { authStore } from '../stores/auth.js';
import { createIntendanceDashboardPage } from './IntendanceDashboardPage.js?v=7';

export class IntendanceExpensesPage {
  constructor() {
    this.element = null; this.items = []; this.sites = []; this.rooms = []; this.buildings = []; this.accountCodes = []; this.aliases = []; this.categories = []; this.siteUsers = []; this.search = ''; this.missing = ''; this.activeTab = 'dashboard'; this.importState = null; this.referenceSortColumn = ''; this.referenceSortOrder = 'asc';
    this.page = 1; this.sortBy = 'expense_date'; this.sortOrder = 'desc';
    this.periodMode = 'month'; this.periodOffset = 0;
    // États explicites liste / référentiels
    this.loading = false; this.loadError = null;
    this.referencesLoading = false; this.referencesError = null;
    // Garde de concurrence : seules les réponses les plus récentes sont rendues
    this._loadSeq = 0; this._refSeq = 0;
    this.dashboardPage = null;
    this.table = new Table({
      columns: [
        { key: 'expense_date', label: 'Date', sortable: true }, { key: 'req_number', label: 'Demande', sortable: true },
        { key: 'item_description', label: 'Dépense', sortable: true }, { key: 'amount', label: 'Montant', sortable: true, render: item => `${item.amount} €` },
        { key: 'account_code', label: 'Code comptable', sortable: true, render: item => item.account_code || '<span class="status-badge inactive">Non résolu</span>' },
        { key: 'category', label: 'Catégorie', sortable: true, render: item => item.category || '<span class="status-badge inactive">À affecter</span>' },
        { key: 'user_name', label: 'Utilisateur', sortable: true, render: item => item.user_name || '<span class="status-badge inactive">À identifier</span>' },
        { key: 'site.name', label: 'Site', sortable: true, render: item => this.activeTab === 'missing-sites' ? this._renderSiteSelect(item) : item.site?.name || '<span class="status-badge inactive">À affecter</span>' },
      ], actions: [{ key: 'edit', label: 'Modifier', icon: 'edit' }, { key: 'delete', label: 'Supprimer', icon: 'trash' }], emptyMessage: 'Aucune dépense importée',
      onAction: (action, item) => action === 'edit' ? this._editExpense(item) : this._deleteExpense(item),
    });
    this.expenseColumns = this.table.columns.slice(); this.expenseActions = this.table.actions.slice();
    this.table.onSort = (column, order) => {
      this.sortBy = column; this.sortOrder = order; this.page = 1; this.load();
    };
  }
  // Permissions UI : masquer/désactiver les actions pour éviter les 403 tardifs.
  // Le backend reste la source d'autorité (require_permission).
  _canEdit() { return authStore.hasPermission('intendance.expenses.edit'); }
  _canImport() { return authStore.hasPermission('intendance.expenses.import'); }
  _canManageRefs() { return authStore.hasPermission('intendance.expenses.manage_refs'); }
  async load() {
    const requestId = ++this._loadSeq;
    this.loading = true; this.loadError = null;
    this._renderTable();   // état de chargement visible
    try {
      const { from, to } = this._getPeriodDates();
      const isMissingSites = this.activeTab === 'missing-sites';
      const params = { page: this.page, page_size: 20, search: this.search, missing: this.missing, sort_by: this.sortBy, sort_order: this.sortOrder };
      if (!isMissingSites) { params.expense_date_from = from; params.expense_date_to = to; }
      const [data, sites, categories] = await Promise.all([
        listExpenses(params),
        listSites(), listCategories()
      ]);
      if (requestId !== this._loadSeq) return;   // réponse obsolète : ne pas rendre
      this.items = data?.items || []; this.sites = sites?.items || []; this.categories = categories || [];
      this.table.setData({ items: this.items, total: data?.total || 0, page: data?.page || 1, pageSize: data?.page_size || 20, totalPages: data?.total_pages || 1, sortBy: this.sortBy, sortOrder: this.sortOrder });
      this.loadError = null;
    } catch (error) {
      if (requestId !== this._loadSeq) return;   // erreur obsolète : ignorer
      // Erreur de chargement ≠ table vide : état d'erreur visible + retry
      this.loadError = notifyError(error, 'Erreur lors du chargement des dépenses');
      this.items = [];
      this.table.setData({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 1, sortBy: this.sortBy, sortOrder: this.sortOrder });
    } finally {
      if (requestId !== this._loadSeq) return;   // une requête plus récente gère déjà le rendu
      this.loading = false;
      this._renderTable();
    }
  }

  _getPeriodDates() {
    const now = new Date();
    let from, to;
    if (this.periodMode === 'custom' && this._customFrom && this._customTo) {
      from = this._customFrom;
      to = this._customTo;
    } else if (this.periodMode === 'month') {
      const d = new Date(now.getFullYear(), now.getMonth() + this.periodOffset, 1);
      from = d.toISOString().split('T')[0];
      to = new Date(d.getFullYear(), d.getMonth() + 1, 0).toISOString().split('T')[0];
    } else if (this.periodMode === 'quarter') {
      const quarter = Math.floor(now.getMonth() / 3) + this.periodOffset;
      const year = now.getFullYear() + Math.floor(quarter / 4);
      const q = ((quarter % 4) + 4) % 4;
      from = new Date(year, q * 3, 1).toISOString().split('T')[0];
      to = new Date(year, q * 3 + 3, 0).toISOString().split('T')[0];
    } else {
      const year = now.getFullYear() + this.periodOffset;
      from = `${year}-01-01`;
      to = `${year}-12-31`;
    }
    return { from, to };
  }
  async loadReferences() {
    const requestId = ++this._refSeq;
    this.referencesLoading = true; this.referencesError = null;
    this._renderTabContent();   // état de chargement visible
    try {
      const referencesPromise = this.activeTab === 'sites' && authStore.hasPermission('building.view') ? Promise.all([listRooms({ page_size: 1000, is_active: true }), listBuildings({ page_size: 1000, is_active: true })]) : Promise.resolve([{ items: [] }, { items: [] }]);
      // Fallback listUsers si l'agenda échoue ; un échec des deux sources remonte au catch global.
      const usersPromise = this.activeTab === 'users' ? getAgendaUsers().catch(async () => { return (await listUsers({ page: 1, page_size: 1000, is_active: true })).items || []; }) : Promise.resolve([]);
      const [codes, aliases, sites, categories, [rooms, buildings], users] = await Promise.all([listAccountCodes(), listAliases(), listSites(), listCategories(), referencesPromise, usersPromise]);
      if (requestId !== this._refSeq) return;   // réponse obsolète : ne pas rendre
      this.accountCodes = codes?.items || []; this.aliases = aliases?.items || []; this.sites = sites?.items || []; this.categories = categories || []; this.rooms = rooms?.items || []; this.buildings = buildings?.items || []; this.siteUsers = users || []; this.referencesError = null;
      return true;
    } catch (error) {
      if (requestId !== this._refSeq) return false;   // erreur obsolète : ignorer
      // Erreur visible dans l'onglet + retry ; pas d'onglet cassé silencieux
      this.referencesError = notifyError(error, 'Erreur lors du chargement des référentiels');
      return false;
    } finally {
      if (requestId !== this._refSeq) return;   // une requête plus récente gère déjà le rendu
      this.referencesLoading = false;
      this._renderTabContent();
    }
  }
  render() {
    if (!this.element) this.element = document.createElement('div'); this.element.className = 'page-content intendance-expenses-page';
    this._stopDashboard();   // ne pas laisser un intervalle de refresh d'un rendu précédent
    const tabLabels = { dashboard: 'Tableau de bord', 'missing-sites': 'Rapprochement', references: 'Codes', users: 'Utilisateurs', sites: 'Sites', settings: 'Catégories' };
    this.element.innerHTML = `<div class="page-header"><div class="page-header-left"><h1>${tabLabels[this.activeTab] || 'Tableau de bord'}</h1><div class="import-progress" data-progress role="status" aria-live="polite" hidden></div></div><div class="page-header-right">${this.activeTab === 'missing-sites' ? `${this._canImport() ? '<label class="btn btn-primary"><input data-import type="file" accept=".xlsx" hidden>Importer Excel</label>' : '<button type="button" class="btn btn-secondary" disabled title="Permission « Importer les dépenses » requise">Importer Excel</button>'}<button type="button" class="btn btn-secondary" data-export>Exporter Excel</button><button type="button" class="btn btn-secondary" data-reassign ${this._canImport() ? '' : 'disabled title="Permission « Importer les dépenses » requise"'}>Actualiser</button>` : ''}</div></div><div class="admin-tabs" role="tablist" aria-label="Navigation du suivi des dépenses">${[['dashboard','Tableau de bord'],['missing-sites','Rapprochement'],['references','Codes'],['users','Utilisateurs'],['sites','Sites'],['settings','Catégories']].map(([key,label]) => `<button role="tab" class="admin-tab" data-tab="${key}" aria-selected="${this.activeTab === key}" aria-controls="panel-${key}" type="button">${label}</button>`).join('')}</div><div id="panel-${this.activeTab}" class="admin-tab-panel admin-tab-panel--active" role="tabpanel" data-tab-content></div>`;
    this._bind(); this._renderTabContent(); return this.element;
  }
  _bind() {
    this.element.querySelectorAll('[data-tab]').forEach(button => button.onclick = async () => {
      try {
        this.activeTab = button.dataset.tab; this.page = 1; this.missing = this.activeTab === 'missing-sites' ? 'site' : ''; this.render();
        if (this.activeTab === 'dashboard') { /* render() a déjà initialisé le dashboard */ }
        else if (this.activeTab === 'details' || this.activeTab === 'missing-sites') await this.load();
        else await this.loadReferences();
      } catch (error) { notifyError(error, 'Erreur lors du changement d’onglet'); }
    });
    this.element.querySelector('[data-import]')?.addEventListener('change', e => this._runImport(e.target.files[0]));
    this.element.querySelector('[data-reassign]')?.addEventListener('click', () => this._reassignReferences());
    this.element.querySelector('[data-export]')?.addEventListener('click', () => this._exportMissing());
  }
  async _exportMissing() {
    const button = this.element.querySelector('[data-export]');
    if (button) { button.disabled = true; button.textContent = 'Export…'; }
    try {
      const response = await exportMissingSites();
      if (!response.ok) throw new Error('Échec de l\'export');
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = 'rapprochement_sites.xlsx';
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
      toast.success('Export Excel généré');
    } catch (error) {
      notifyError(error, "Échec de l'export Excel");
    } finally {
      if (button) { button.disabled = false; button.textContent = 'Exporter Excel'; }
    }
  }
  async _reassignReferences() { const button = this.element.querySelector('[data-reassign]'); if (button) { button.disabled = true; button.textContent = 'Actualisation…' }; this.importState = { step: 3, status: 'Réaffectation des catégories et utilisateurs…' }; this._renderProgress(); try { const result = await reassignReferences(); this.importState = { step: 5, status: 'Affectation automatique terminée', result: { created_count: 0, categories_updated: result.categories_updated, users_updated: result.users_updated } }; this._renderProgress(); if (this.activeTab === 'dashboard') this._renderDashboard(); else await this.load(); this._hideProgressSoon(); } catch (error) { this.importState = { step: 0, status: error.message || 'Échec de l’affectation automatique', error: true }; this._renderProgress(); } finally { if (button) { button.disabled = false; button.textContent = 'Actualiser'; } } }
  async _runImport(file) {
    if (!file) return; this.importState = { step: 1, status: 'Téléversement du fichier…' }; this._renderProgress();
    try { this.importState = { step: 2, status: 'Analyse du classeur et recherche des doublons…' }; this._renderProgress(); const batch = await analyzeImport(file); this.importState = { step: 3, status: 'Prévisualisation terminée', batch }; this.importState = { ...this.importState, step: 4, status: 'Validation et enregistrement…' }; this._renderProgress(); const result = await validateImport(batch.id); this.importState = { step: 5, status: 'Import terminé', result, batch }; if (this.activeTab === 'dashboard') this._renderDashboard(); else await this.load(); this._hideProgressSoon(); } catch (error) { this.importState = { step: 0, status: error.message || 'Échec de l’import', error: true }; this._renderProgress(); }
  }
  _showModal(title, body, onSave) {
    const modal = document.createElement('div'); modal.className = 'modal-overlay';
    modal.innerHTML = `<div class="modal"><div class="modal-content"><div class="modal-header"><h2>${title}</h2><button type="button" class="modal-close" data-close aria-label="Fermer">&times;</button></div><div class="modal-body">${body}</div><div class="modal-footer"><button type="button" class="btn btn-secondary" data-close>Annuler</button><button type="button" class="btn btn-primary" data-save>Enregistrer</button></div></div></div>`;
    document.body.appendChild(modal);
    const close = () => modal.remove();
    modal.querySelectorAll('[data-close]').forEach(button => button.onclick = close);
    modal.onclick = event => { if (event.target === modal) close(); };
    const saveButton = modal.querySelector('[data-save]');
    let saving = false;
    saveButton.onclick = async () => {
      if (saving) return;   // anti double-submit
      saving = true; saveButton.disabled = true;
      try {
        const result = await onSave(modal);
        if (result !== false) close();   // la modale reste ouverte en cas d'erreur
      } catch (error) {
        // Filet de sécurité : aucune rejection non gérée ni perte silencieuse
        notifyError(error, 'Erreur lors de l’enregistrement');   // (les actions métier notifient déjà leur erreur précise)
      } finally {
        saving = false;
        if (modal.isConnected && saveButton) saveButton.disabled = false;
      }
    };
    return modal;
  }
  async _editExpense(item) { const categories = this.categories.filter(category => !category.system); const categoryNames = [...new Set(categories.map(category => category.name).filter(Boolean))]; if (item.category && !categoryNames.includes(item.category)) categoryNames.push(item.category); this._showModal('Modifier la dépense', `<form data-form><label>Catégorie<select name="category"><option value="">Non résolue</option>${categoryNames.map(name => `<option value="${name}" ${name === item.category ? 'selected' : ''}>${name}</option>`).join('')}</select></label><label>Utilisateur<input name="user_name" value="${item.user_name || ''}"></label><label>Site<select name="site_id"><option value="">À affecter</option>${this.sites.map(site => `<option value="${site.id}" ${site.id === item.site_id ? 'selected' : ''}>${site.name}</option>`).join('')}</select></label></form>`, async modal => { try { const form = new FormData(modal.querySelector('[data-form]')); await updateExpense(item.id, { category: form.get('category') || null, user_name: form.get('user_name') || null, site_id: form.get('site_id') ? Number(form.get('site_id')) : null }); toast.success('Dépense mise à jour'); await this.load(); return true; } catch (error) { notifyError(error, 'Erreur lors de la modification de la dépense'); return false; } }); }
  async _deleteExpense(item) {
    new ConfirmDialog({
      onConfirm: async () => {
        try {
          await deleteExpense(item.id);
          toast.success('Dépense supprimée');
          await this.load();
        } catch (error) {
          notifyError(error, 'Erreur lors de la suppression de la dépense');
          // Recharger pour rétablir un état cohérent ; load() rend son erreur si rechargement impossible
          await this.load();
        }
      },
    }).open({ title: 'Supprimer la dépense', message: `Supprimer la dépense « ${item.item_description || item.id} » ?`, confirmText: 'Supprimer', variant: 'danger' });
  }
  _renderSiteSelect(item) {
    if (!this._canEdit()) return `<span class="text-muted" title="Permission « Modifier les dépenses » requise">${item.site?.name || 'À affecter'}</span>`;
    const options = ['<option value="">À affecter</option>', ...this.sites.map(site => `<option value="${site.id}" ${site.id === item.site_id ? 'selected' : ''}>${site.name}</option>`)];
    return `<select class="form-select" data-site-edit="${item.id}" aria-label="Affecter le site">${options.join('')}</select>`;
  }
  _renderProgress() { const target = this.element?.querySelector('[data-progress]'); if (!target || !this.importState) return; target.hidden = false; const s = this.importState; const bilan = s.batch?.bilan; const result = s.result ? (s.result.categories_updated !== undefined ? `<p>${s.result.categories_updated} catégorie(s) et ${s.result.users_updated} utilisateur(s) réaffecté(s).</p>` : `<p>${s.result.created_count} dépense(s) enregistrée(s).</p>`) : ''; target.innerHTML = `<strong>${s.status}</strong><div class="import-progress-bar"><span style="width:${Math.max(5, s.step * 20)}%"></span></div>${bilan ? `<div class="import-summary"><span>${bilan.rows_total} lignes analysées</span><span>${bilan.rows_new} nouvelles</span><span>${bilan.rows_duplicate_existing + bilan.rows_duplicate_in_file} doublons</span><span>${bilan.rows_invalid} invalides</span></div>` : ''}${result}`; }
  _hideProgressSoon() { window.setTimeout(() => { const target = this.element?.querySelector('[data-progress]'); if (target) target.hidden = true; }, 1800); }
  _renderTabContent() {
    if (!this.element) return; const target = this.element.querySelector('[data-tab-content]'); if (!target) return;
    if (this.activeTab === 'dashboard') { this._renderDashboard(); return; }
    // Chargement / erreur sur les zones référentiels, avec retry
    if (this.activeTab !== 'details' && this.activeTab !== 'missing-sites') {
      if (this.referencesLoading) { target.innerHTML = renderLoadingState('Chargement des référentiels…'); return; }
      if (this.referencesError) {
        target.innerHTML = renderErrorState(this.referencesError, 'Réessayer');
        target.querySelector('[data-retry], [data-action="retry"]')?.addEventListener('click', () => {
          Promise.resolve(this.loadReferences()).catch(error => notifyError(error, 'Erreur lors du chargement des référentiels'));
        });
        return;
      }
    }
    if (this.activeTab === 'settings') { this._renderCategorySettings(target); this._enhanceCategoryTable(target); return; }
    if (this.activeTab === 'details' || this.activeTab === 'missing-sites') {
      const { from, to } = this._getPeriodDates();
      const modeLabels = { month: 'Mois', quarter: 'Trimestre', year: 'Année' };
      target.innerHTML = `<div class="page-filters">
        ${this.activeTab !== 'missing-sites' ? `<div class="filter-group period-filter">
          <div class="period-nav">
            <button type="button" class="btn btn-sm btn-secondary" data-period-prev aria-label="Période précédente">‹</button>
            <span class="period-label" data-period-label>${modeLabels[this.periodMode]} ${this.periodOffset === 0 ? '(actuel)' : this.periodOffset > 0 ? `(+${this.periodOffset})` : `(${this.periodOffset})`}</span>
            <button type="button" class="btn btn-sm btn-secondary" data-period-next aria-label="Période suivante">›</button>
          </div>
          <div class="period-modes">
            <button type="button" class="btn btn-sm ${this.periodMode === 'month' ? 'btn-primary' : 'btn-secondary'}" data-period-mode="month">Mois</button>
            <button type="button" class="btn btn-sm ${this.periodMode === 'quarter' ? 'btn-primary' : 'btn-secondary'}" data-period-mode="quarter">Trimestre</button>
            <button type="button" class="btn btn-sm ${this.periodMode === 'year' ? 'btn-primary' : 'btn-secondary'}" data-period-mode="year">Année</button>
          </div>
          <div class="period-dates">
            <label>Du<input type="date" class="form-input" data-period-from value="${from}"></label>
            <label>Au<input type="date" class="form-input" data-period-to value="${to}"></label>
          </div>
        </div>` : ''}
        <div class="filter-group"><input class="form-input" data-search placeholder="Rechercher une dépense…" value="${this.search}"></div>
        ${this.activeTab === 'missing-sites' ? `<select class="form-select" data-site ${this._canEdit() ? '' : 'disabled'}><option value="">Affecter le site sélectionné…</option></select><button class="btn btn-secondary" data-bulk ${this._canEdit() ? '' : 'disabled title="Permission « Modifier les dépenses » requise"'}>Affecter</button>` : '<button class="btn btn-secondary" data-refresh>Actualiser</button>'}
      </div><div data-table></div>`;
      this._bindDetails(); this._renderTable(); return;
    }
    // État vide standardisé (DataState) pour les onglets référentiels
    const refItems = this.activeTab === 'references' ? this.accountCodes : this.activeTab === 'users' ? this.aliases : this.sites;
    const refQuery = target.dataset.query || '';
    const hasRefMatch = refItems.some(item => !refQuery || JSON.stringify(item).toLowerCase().includes(refQuery.toLowerCase()));
    if (!hasRefMatch) {
      target.innerHTML = `<div class="page-filters"><input class="form-input" type="search" data-ref-search placeholder="Rechercher dans le référentiel…" value="${refQuery}">${this._canManageRefs() ? '<button class="btn btn-primary" data-add-ref>Ajouter</button>' : ''}</div>${renderEmptyState(refItems.length ? 'Aucun résultat pour cette recherche.' : 'Aucune donnée dans ce référentiel.', this._canManageRefs() && !refItems.length ? 'Ajouter' : '', 'data-empty-add')}`;
      target.querySelector('[data-ref-search]').onchange = event => { target.dataset.query = event.target.value; this._renderTabContent(); };
      target.querySelector('[data-add-ref]')?.addEventListener('click', () => this._promptReference());
      target.querySelector('[data-empty-add]')?.addEventListener('click', () => this._promptReference());
      return;
    }
    this._renderReferencesTable(target); this._renderVisibilityColumn(target); this._enhanceReferenceActions(target); return;
  }
  _renderCategorySettings(target) {
    const editIcon = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"></path><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path></svg>';
    const deleteIcon = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"></path><path d="M10 11v6"></path><path d="M14 11v6"></path></svg>';
    const query = target.dataset.query || '';
    const filteredCategories = this.categories.filter(category => !query || category.name.toLowerCase().includes(query.toLowerCase()));
    const canManage = this._canManageRefs();
    // État vide standardisé (DataState) — distinct de l'erreur de chargement
    if (!filteredCategories.length) {
      target.innerHTML = `<div class="intendance-settings"><div class="page-filters"><input class="form-input" type="search" data-category-search placeholder="Rechercher une catégorie…" value="${query}">${canManage ? '<button type="button" class="btn btn-primary" data-add-category>Ajouter une catégorie</button>' : ''}</div>${renderEmptyState(this.categories.length ? 'Aucune catégorie ne correspond à cette recherche.' : 'Aucune catégorie disponible.', canManage && !this.categories.length ? 'Ajouter une catégorie' : '', 'data-empty-add')}</div>`;
      target.querySelector('[data-category-search]').onchange = event => { target.dataset.query = event.target.value; this._renderTabContent(); };
      target.querySelector('[data-add-category]')?.addEventListener('click', () => this._promptCategory());
      target.querySelector('[data-empty-add]')?.addEventListener('click', () => this._promptCategory());
      return;
    }
    const rows = filteredCategories.map(category => `<tr data-category-id="${category.id}"><td>${category.name}</td><td><label class="category-exclusion-toggle"><input type="checkbox" data-category-visible="${category.id}" ${!category.excluded_from_dashboard ? 'checked' : ''} ${canManage ? '' : 'disabled title="Permission gestion des référentiels requise"'}><span>Visible</span></label></td><td>${category.system ? '<span class="text-muted">Catégorie système</span>' : category.virtual ? '<span class="text-muted">Issue des données</span>' : canManage ? `<div class="action-buttons"><button type="button" class="action-btn" data-tooltip="Modifier" aria-label="Modifier" data-category-edit="${category.id}">${editIcon}</button><button type="button" class="action-btn btn-danger" data-tooltip="Supprimer" aria-label="Supprimer" data-category-delete="${category.id}">${deleteIcon}</button></div>` : '<span class="text-muted" title="Permission gestion des référentiels requise">—</span>'}</td></tr>`).join('');
    target.innerHTML = `<div class="intendance-settings"><div class="page-filters"><input class="form-input" type="search" data-category-search placeholder="Rechercher une catégorie…" value="${query}">${canManage ? '<button type="button" class="btn btn-primary" data-add-category>Ajouter une catégorie</button>' : ''}</div><div class="table-container"><table class="users-table"><thead><tr><th>Catégorie</th><th>Tableau de bord</th><th>Actions</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
    target.querySelector('[data-category-search]').onchange = event => { target.dataset.query = event.target.value; this._renderTabContent(); };
    const addCategoryButton = target.querySelector('[data-add-category]');
    if (addCategoryButton) addCategoryButton.onclick = () => this._promptCategory();
    target.querySelectorAll('[data-category-visible]').forEach(input => input.onchange = async () => {
      const id = input.dataset.categoryVisible;
      const category = this.categories.find(item => String(item.id) === id);
      const previousChecked = !input.checked;   // état avant bascule
      input.disabled = true;
      try {
        if (id === 'uncategorized') await updateUncategorizedCategory({ excluded_from_dashboard: !input.checked });
        else if (category?.virtual) await createCategory({ name: category.name, excluded_from_dashboard: !input.checked });
        else await updateCategory(Number(id), { excluded_from_dashboard: !input.checked });
        await this.loadReferences();
        toast.success('Visibilité de la catégorie mise à jour');
      } catch (error) {
        input.checked = previousChecked;   // revenir à l'état serveur connu
        notifyError(error, 'Erreur lors de la mise à jour de la visibilité de la catégorie');
        await this.loadReferences();   // rafraîchir/restaurer un état cohérent
      } finally { input.disabled = false; }
    });
    target.querySelectorAll('[data-category-edit]').forEach(button => button.onclick = () => this._promptCategory(this.categories.find(item => item.id === Number(button.dataset.categoryEdit))));
    target.querySelectorAll('[data-category-delete]').forEach(button => button.onclick = async () => {
      if (button.disabled) return; button.disabled = true;
      try { await deleteCategory(Number(button.dataset.categoryDelete)); await this.loadReferences(); toast.success('Catégorie supprimée'); }
      catch (error) { notifyError(error, 'Erreur lors de la suppression de la catégorie'); await this.loadReferences(); }
      finally { button.disabled = false; }
    });
    target.querySelectorAll('[data-category-toggle]').forEach(button => button.onclick = async () => {
      const item = this.categories.find(category => Number(category.id) === Number(button.dataset.categoryToggle));
      if (!item) return; if (button.disabled) return; button.disabled = true;
      try { await updateCategory(item.id, { is_active: !item.is_active }); await this.loadReferences(); toast.success('Statut de la catégorie mis à jour'); }
      catch (error) { notifyError(error, 'Erreur lors de la mise à jour de la catégorie'); await this.loadReferences(); }
      finally { button.disabled = false; }
    });
  }
  _promptCategory(item = null) { this._showModal(item ? 'Modifier la catégorie' : 'Ajouter une catégorie', `<form data-form><label>Nom<input name="name" required value="${item?.name || ''}"></label></form>`, async modal => { const name = String(new FormData(modal.querySelector('[data-form]')).get('name') || '').trim(); try { if (item) await updateCategory(item.id, { name, excluded_from_dashboard: item.excluded_from_dashboard }); else await createCategory({ name }); await this.loadReferences(); toast.success('Catégorie enregistrée'); return true; } catch (error) { notifyError(error, 'Erreur lors de l’enregistrement de la catégorie'); return false; } }); }
  _stopDashboard() { if (this.dashboardPage) { this.dashboardPage.destroy(); this.dashboardPage = null; } }
  destroy() { this._stopDashboard(); }
  _renderDashboard() {
    if (this.activeTab !== "dashboard") return;
    const target = this.element.querySelector('[data-tab-content]');
    if (!target) return;
    this._stopDashboard();   // clearInterval + invalider les requêtes d'un rendu précédent
    const dashboard = createIntendanceDashboardPage({
      onEditExpense: expense => this._editExpense(expense),
      onDeleteExpense: expense => this._deleteExpense(expense),
    });
    this.dashboardPage = dashboard;
    target.replaceChildren();
    const dashboardElement = dashboard.render();
    if (dashboardElement instanceof HTMLElement) target.appendChild(dashboardElement);
    Promise.resolve(dashboard.init()).catch(error => {
      // le dashboard rend son erreur ; filet contre rejet non géré
      notifyError(error, 'Erreur lors du chargement du tableau de bord dépenses');
    });
  }
  _renderReferencesTable(target) { const items = this.activeTab === 'references' ? this.accountCodes : this.activeTab === 'users' ? this.aliases : this.sites; const query = target.dataset.query || ''; const filtered = items.filter(item => !query || JSON.stringify(item).toLowerCase().includes(query.toLowerCase())); const columns = this.activeTab === 'references' ? [{ key: 'code', label: 'Code', sortable: true }, { key: 'label', label: 'Libellé', sortable: true }, { key: 'category', label: 'Catégorie', sortable: true }] : this.activeTab === 'users' ? [{ key: 'alias', label: 'Alias carte', sortable: true }, { key: 'user_name', label: 'Utilisateur', sortable: true }] : [{ key: 'name', label: 'Site', sortable: true }, { key: 'is_active', label: 'Statut', sortable: true, render: item => `<span class="status-badge ${item.is_active ? 'active' : 'inactive'}">${item.is_active ? 'Actif' : 'Inactif'}</span>` }, { key: 'dashboard_visible', label: 'Tableau de bord', render: item => `<label class="category-exclusion-toggle"><input type="checkbox" data-site-dashboard-visible="${item.id}" ${item.dashboard_visible !== false ? 'checked' : ''} ${this._canManageRefs() ? '' : 'disabled title="Permission gestion des référentiels requise"'}><span>${item.dashboard_visible !== false ? 'Visible' : 'Masqué'}</span></label>` }, { key: 'mapped_rooms', label: 'Local', render: item => `<button type="button" class="btn btn-secondary btn-sm" data-site-rooms="${item.id}" ${authStore.hasPermission('building.view') && this._canManageRefs() ? '' : 'disabled title="Permissions Bâtiments et gestion des référentiels requises"'}>${item.mapped_rooms?.length || 0} local${item.mapped_rooms?.length === 1 ? '' : 'aux'}</button>` }]; const table = new Table({ columns, actions: this._canManageRefs() ? [{ key: 'edit', label: 'Modifier', icon: 'edit' }, { key: 'delete', label: 'Supprimer', icon: 'trash' }] : [], onSort: (column, order) => { this.referenceSortColumn = column; this.referenceSortOrder = order; this._renderTabContent(); }, onAction: (action, item) => action === 'edit' ? this._promptReference(item) : this._deleteReference(item.id), emptyMessage: 'Aucune donnée' }); table.setData({ items: filtered, total: filtered.length, page: 1, pageSize: filtered.length || 1, totalPages: 1, sortBy: this.referenceSortColumn, sortOrder: this.referenceSortOrder }); target.innerHTML = `<div class="page-filters"><input class="form-input" type="search" data-ref-search placeholder="Rechercher dans le référentiel…" value="${query}">${this._canManageRefs() ? '<button class="btn btn-primary" data-add-ref>Ajouter</button>' : ''}</div><div data-reference-table></div>`; const addRefButton = target.querySelector('[data-add-ref]'); if (addRefButton) addRefButton.onclick = () => this._promptReference(); target.querySelector('[data-ref-search]').onchange = event => { target.dataset.query = event.target.value; this._renderTabContent(); }; target.querySelector('[data-reference-table]').appendChild(table.render()); target.querySelectorAll('[data-site-dashboard-visible]').forEach(input => input.onchange = async () => {
  const previousChecked = !input.checked; input.disabled = true;
  try { await updateSite(Number(input.dataset.siteDashboardVisible), { dashboard_visible: input.checked }); await this.loadReferences(); toast.success('Visibilité du site mise à jour'); }
  catch (error) { input.checked = previousChecked; notifyError(error, 'Erreur lors de la mise à jour de la visibilité du site'); }
  finally { input.disabled = false; }
}); target.querySelectorAll('[data-site-rooms]').forEach(button => button.onclick = () => this._promptSiteRooms(Number(button.dataset.siteRooms))); }
  _promptSiteRooms(siteId) { const site = this.sites.find(item => item.id === siteId); if (!site) return; const selected = new Set((site.mapped_rooms || []).map(room => room.id)); const assignedElsewhere = new Set(this.sites.filter(item => item.id !== siteId).flatMap(item => (item.mapped_rooms || []).map(room => room.id))); const buildingNames = new Map(this.buildings.map(building => [building.id, building.name])); const activeBuildingIds = new Set(this.buildings.filter(building => building.is_active).map(building => building.id)); const options = this.rooms.filter(room => activeBuildingIds.has(room.building_id) && room.usage_type && (['BUREAU', 'BUREAUX', 'LOGEMENT'].includes(room.usage_type.code) || room.usage_type.name?.toLowerCase().includes('bureau') || room.usage_type.name?.toLowerCase().includes('logement')) && (selected.has(room.id) || !assignedElsewhere.has(room.id))).map(room => `<option value="${room.id}" ${selected.has(room.id) ? 'selected' : ''}>${buildingNames.get(room.building_id) || 'Bâtiment'} — ${room.name} (${room.reference})</option>`).join(''); this._showModal('Associer le local', `<form data-form><label>Local (bureau ou logement)<select name="room_ids" multiple size="10">${options || '<option disabled>Aucun local Bureau/Logement actif disponible</option>'}</select><p class="form-hint">Maintenez Ctrl/Cmd pour sélectionner ou désélectionner plusieurs locaux. Désélectionner un local retire le mapping.</p></label></form>`, async modal => { try { const roomIds = [...modal.querySelector('[name="room_ids"]').selectedOptions].map(option => Number(option.value)); await updateSiteRooms(siteId, roomIds); await this.loadReferences(); toast.success('Locaux associés au site'); return true; } catch (error) { notifyError(error, 'Erreur lors de l’association des locaux'); return false; } }); }
  async _promptReference(item = null) { const manage = this.activeTab; const fields = manage === 'references' ? `<label>Code comptable<input name="code" value="${item?.code || ''}" ${item ? 'readonly' : 'required'}></label><label>Libellé<textarea name="label">${item?.label || ''}</textarea></label><label>Catégorie<select name="category"><option value="">Non affecté</option>${this.categories.map(category => `<option value="${category.name}" ${category.name === item?.category ? 'selected' : ''}>${category.name}</option>`).join('')}</select></label>` : manage === 'users' ? `<label>Alias de carte<input name="alias" value="${item?.alias || ''}" required></label><label>Utilisateur<select name="user_name" required><option value="">Sélectionner un utilisateur</option>${this.siteUsers.map(user => { const name = user.full_name || [user.first_name, user.last_name].filter(Boolean).join(' ') || user.username; return `<option value="${name}" ${name === item?.user_name ? 'selected' : ''}>${name}</option>`; }).join('')}${item?.user_name && !this.siteUsers.some(user => (user.full_name || [user.first_name, user.last_name].filter(Boolean).join(' ') || user.username) === item.user_name) ? `<option value="${item.user_name}" selected>Ancienne valeur : ${item.user_name}</option>` : ''}</select></label>` : `<label>Nom du site<input name="name" value="${item?.name || ''}" required></label>`; this._showModal(item ? 'Modifier' : 'Ajouter', `<form data-form>${fields}</form>`, async modal => { try { const data = Object.fromEntries(new FormData(modal.querySelector('[data-form]')).entries()); if (manage === 'references') item ? await updateAccountCode(item.id, { label: data.label, category: data.category }) : await createAccountCode(data); else if (manage === 'users') item ? await updateAlias(item.id, data) : await createAlias(data); else item ? await updateSite(item.id, data) : await createSite(data); await this.loadReferences(); toast.success(item ? 'Référence mise à jour' : 'Référence créée'); return true; } catch (error) { notifyError(error, 'Erreur lors de l’enregistrement de la référence'); return false; } }); }
  async _deleteReference(id) {
    new ConfirmDialog({
      onConfirm: async () => {
        try {
          if (this.activeTab === 'references') await deleteAccountCode(id);
          else if (this.activeTab === 'users') await deleteAlias(id);
          else {
            const site = this.sites.find(x => x.id === id);
            if (site?.is_active) await deleteSite(id);
            else await updateSite(id, { is_active: true });
          }
          await this.loadReferences();
          toast.success(this.activeTab === 'sites' ? 'Statut du site mis à jour' : 'Référence supprimée');
        } catch (error) {
          notifyError(error, 'Erreur lors de la suppression / modification de la référence');
          await this.loadReferences();   // restaurer un état cohérent
        }
      },
    }).open({ title: 'Confirmer l’action', message: 'Confirmer cette action ?', confirmText: this.activeTab === 'sites' ? 'Changer le statut' : 'Supprimer', variant: 'danger' });
  }
  _bindDetails() {
    this.element.querySelector('[data-refresh]')?.addEventListener('click', () => this.load());
    this.element.querySelector('[data-search]').onchange = e => { this.search = e.target.value; this.load(); };
    this.element.querySelector('[data-bulk]')?.addEventListener('click', async event => {
      const button = event.currentTarget;
      const siteId = Number(this.element.querySelector('[data-site]')?.value || 0);
      const ids = [...this.element.querySelectorAll('[data-expense-id]:checked')].map(input => Number(input.dataset.expenseId));
      if (!siteId || !ids.length) return;   // rien à affecter
      if (button.disabled) return; button.disabled = true;
      try {
        await assignSites(ids, siteId);
        toast.success(`Site affecté à ${ids.length} dépense(s)`);
        await this.load();
      } catch (error) {
        notifyError(error, 'Erreur lors de l’affectation en masse');
        await this.load();   // restaurer un état cohérent
      } finally {
        button.disabled = false;
      }
    });
    this.element.querySelector('[data-period-prev]')?.addEventListener('click', () => { this.periodOffset--; this.page = 1; this.load(); });
    this.element.querySelector('[data-period-next]')?.addEventListener('click', () => { this.periodOffset++; this.page = 1; this.load(); });
    this.element.querySelectorAll('[data-period-mode]').forEach(btn => btn.onclick = () => { this.periodMode = btn.dataset.periodMode; this.periodOffset = 0; this.page = 1; this._renderTabContent(); this.load(); });
    this.element.querySelector('[data-period-from]')?.addEventListener('change', e => { this.periodMode = 'custom'; this._customFrom = e.target.value; this.page = 1; this.load(); });
    this.element.querySelector('[data-period-to]')?.addEventListener('change', e => { this.periodMode = 'custom'; this._customTo = e.target.value; this.page = 1; this.load(); });
  }
  _renderVisibilityControls(target) { if (!['references', 'users'].includes(this.activeTab)) return; const items = this.activeTab === 'references' ? this.accountCodes : this.aliases; const controls = document.createElement('div'); controls.className = 'table-container intendance-visibility-controls'; controls.innerHTML = `<strong>Visibilité dans le tableau de bord</strong>${items.map(item => `<label class="category-exclusion-toggle"><input type="checkbox" data-dashboard-visibility="${item.id}" ${item.dashboard_visible !== false ? 'checked' : ''}><span>${this.activeTab === 'users' ? item.user_name : item.code} — ${item.dashboard_visible !== false ? 'Visible' : 'Masqué'}</span></label>`).join('')}`; target.appendChild(controls); controls.querySelectorAll('[data-dashboard-visibility]').forEach(input => input.onchange = async () => { const id = Number(input.dataset.dashboardVisibility); const previousChecked = !input.checked; input.disabled = true; try { if (this.activeTab === 'users') await updateAlias(id, { dashboard_visible: input.checked }); else await updateAccountCode(id, { dashboard_visible: input.checked }); await this.loadReferences(); toast.success('Visibilité mise à jour'); } catch (error) { input.checked = previousChecked; notifyError(error, 'Erreur lors de la mise à jour de la visibilité'); } finally { input.disabled = false; } }); if (!this._canManageRefs()) target.querySelectorAll('[data-dashboard-visibility]').forEach(input => { input.disabled = true; input.title = 'Permission gestion des référentiels requise'; }); }
  _renderVisibilityColumn(target) { if (!['references', 'users'].includes(this.activeTab)) return; const items = this.activeTab === 'references' ? this.accountCodes : this.aliases; const table = target.querySelector('.users-table'); if (!table) return; const header = table.querySelector('thead tr'); const actionHeader = header?.lastElementChild; actionHeader?.insertAdjacentHTML('beforebegin', '<th>Tableau de bord</th>'); table.querySelectorAll('tbody tr[data-id]').forEach(row => { const item = items.find(entry => String(entry.id) === row.dataset.id); if (!item) return; const actionCell = row.lastElementChild; actionCell?.insertAdjacentHTML('beforebegin', `<td><label class="category-exclusion-toggle"><input type="checkbox" data-dashboard-visibility="${item.id}" ${item.dashboard_visible !== false ? 'checked' : ''}><span>${item.dashboard_visible !== false ? 'Visible' : 'Masqué'}</span></label></td>`); }); table.querySelectorAll('[data-dashboard-visibility]').forEach(input => input.onchange = async () => { const id = Number(input.dataset.dashboardVisibility); const previousChecked = !input.checked; input.disabled = true; try { if (this.activeTab === 'users') await updateAlias(id, { dashboard_visible: input.checked }); else await updateAccountCode(id, { dashboard_visible: input.checked }); await this.loadReferences(); toast.success('Visibilité mise à jour'); } catch (error) { input.checked = previousChecked; notifyError(error, 'Erreur lors de la mise à jour de la visibilité'); } finally { input.disabled = false; } }); if (!this._canManageRefs()) target.querySelectorAll('[data-dashboard-visibility]').forEach(input => { input.disabled = true; input.title = 'Permission gestion des référentiels requise'; }); }
  async _toggleReference(item, button = null) {
    const active = item.is_active !== false;
    const update = this.activeTab === 'references' ? updateAccountCode : this.activeTab === 'users' ? updateAlias : updateSite;
    if (button?.disabled) return;
    if (button) button.disabled = true;
    try {
      await update(item.id, { is_active: !active });
      await this.loadReferences();
      toast.success('Statut de la référence mis à jour');
    } catch (error) {
      notifyError(error, 'Erreur lors de la mise à jour de la référence');
      await this.loadReferences();   // restaurer un état cohérent
    } finally {
      if (button) button.disabled = false;
    }
  }
  _enhanceReferenceActions(target) { if (!['references', 'users', 'sites'].includes(this.activeTab)) return; const items = this.activeTab === 'references' ? this.accountCodes : this.activeTab === 'users' ? this.aliases : this.sites; target.querySelectorAll('tbody tr[data-id]').forEach(row => { const item = items.find(entry => String(entry.id) === row.dataset.id); const actions = row.lastElementChild?.querySelector('.action-buttons'); if (!item || !actions) return; const button = document.createElement('button'); button.type = 'button'; button.className = 'action-btn'; button.title = item.is_active === false ? 'Activer' : 'Désactiver'; button.setAttribute('aria-label', button.title); button.dataset.tooltip = button.title; button.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18.36 6.64a9 9 0 1 1-12.73 0"></path><line x1="12" y1="2" x2="12" y2="12"></line></svg>'; if (!this._canManageRefs()) { button.disabled = true; button.title = 'Permission gestion des référentiels requise'; button.setAttribute('aria-label', button.title); button.dataset.tooltip = button.title; } button.onclick = () => this._toggleReference(item, button); actions.insertBefore(button, actions.lastElementChild); }); }
  _enhanceCategoryTable(target) { const table = target.querySelector('.users-table'); if (!table) return; table.querySelector('thead tr')?.insertAdjacentHTML('afterbegin', '<th>Statut</th>'); table.querySelectorAll('tbody tr[data-category-id]').forEach(row => { const item = this.categories.find(category => String(category.id) === row.dataset.categoryId); if (!item || item.system || item.virtual) return; row.insertAdjacentHTML('afterbegin', `<td><span class="status-badge ${item.is_active === false ? 'inactive' : 'active'}">${item.is_active === false ? 'Inactif' : 'Actif'}</span></td>`); const actions = row.lastElementChild?.querySelector('.action-buttons'); if (!actions) return; const button = document.createElement('button'); button.type = 'button'; button.className = 'action-btn'; button.title = item.is_active === false ? 'Activer' : 'Désactiver'; button.setAttribute('aria-label', button.title); button.dataset.tooltip = button.title; button.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18.36 6.64a9 9 0 1 1-12.73 0"></path><line x1="12" y1="2" x2="12" y2="12"></line></svg>'; if (!this._canManageRefs()) { button.disabled = true; button.title = 'Permission gestion des référentiels requise'; button.setAttribute('aria-label', button.title); button.dataset.tooltip = button.title; } button.onclick = async () => { if (button.disabled) return; button.disabled = true; try { await updateCategory(item.id, { is_active: item.is_active === false }); await this.loadReferences(); toast.success('Statut de la catégorie mis à jour'); } catch (error) { notifyError(error, 'Erreur lors de la mise à jour de la catégorie'); await this.loadReferences(); } finally { button.disabled = false; } }; actions.insertBefore(button, actions.lastElementChild); }); }
  _renderTable() {
    if (!this.element) return;
    const site = this.element.querySelector("[data-site]");
    if (site) site.innerHTML = '<option value="">Affecter le site sélectionné…</option>' + this.sites.map(item => `<option value="${item.id}">${item.name}</option>`).join('');
    const container = this.element.querySelector("[data-table]");
    if (!container) return;
    if (this.loading) { container.replaceChildren(); container.innerHTML = renderLoadingState('Chargement des dépenses…'); return; }
    if (this.loadError) {
      container.replaceChildren(); container.innerHTML = renderErrorState(this.loadError, 'Réessayer');
      container.querySelector('[data-retry], [data-action="retry"]')?.addEventListener('click', () => {
        Promise.resolve(this.load()).catch(error => notifyError(error, 'Erreur lors du chargement des dépenses'));
      });
      return;
    }
    const missingSites = this.activeTab === "missing-sites";
    this.table.columns = missingSites ? this.expenseColumns.filter(column => column.key !== "category") : this.expenseColumns;
    this.table.actions = (missingSites || !this._canEdit()) ? [] : this.expenseActions;
    const tableElement = this.table.render();
    container.replaceChildren(tableElement);
    if (missingSites) {
      tableElement.querySelector('thead tr')?.insertAdjacentHTML('afterbegin', '<th></th>');
      tableElement.querySelectorAll('tbody tr[data-id]').forEach(row => row.insertAdjacentHTML('afterbegin', `<td><input type="checkbox" data-expense-id="${row.dataset.id}" aria-label="Sélectionner la dépense"></td>`));
    }
    tableElement.querySelectorAll('[data-site-edit]').forEach(select => {
      select.onchange = async () => {
        const id = Number(select.dataset.siteEdit);
        const siteId = select.value ? Number(select.value) : null;
        const item = this.items.find(entry => Number(entry.id) === id);
        const previousSiteId = item?.site_id == null ? '' : String(item.site_id);
        select.disabled = true;
        try { await updateExpense(id, { site_id: siteId }); toast.success('Site affecté à la dépense'); await this.load(); }
        catch (error) {
          notifyError(error, "Échec de l'affectation");
          select.value = previousSiteId;   // restaurer l'état affiché
        } finally { select.disabled = false; }
      };
    });
    const totalPages = this.table.data.totalPages || 1;
    const pager = document.createElement("div");
    pager.className = "users-pagination";
    pager.innerHTML = `<div class="pagination-info">Page <strong>${this.page}</strong> sur <strong>${totalPages}</strong> (${this.table.data.total} total)</div><div class="pagination-controls"><button class="btn btn-sm btn-secondary" data-page-prev ${this.page <= 1 ? "disabled" : ""}>‹ Précédent</button><button class="btn btn-sm btn-secondary" data-page-next ${this.page >= totalPages ? "disabled" : ""}>Suivant ›</button></div>`;
    container.appendChild(pager);
    pager.querySelector("[data-page-prev]").onclick = () => { if (this.page > 1) { this.page -= 1; this.load(); } };
    pager.querySelector("[data-page-next]").onclick = () => { if (this.page < totalPages) { this.page += 1; this.load(); } };
  }
}
export const createIntendanceExpensesPage = () => new IntendanceExpensesPage();
