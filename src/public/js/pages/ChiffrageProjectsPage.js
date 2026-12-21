import { chiffrageApi } from '../services/chiffrageApi.js';
import { createChiffrageNomenclaturePage } from './ChiffrageNomenclaturePage.js';
import { createChiffrageCostDetailsPage } from './ChiffrageCostDetailsPage.js';
import { createChiffrageBudgetEdePage } from './ChiffrageBudgetEdePage.js';
import { createChiffrageBudgetAnalysisPage } from './ChiffrageBudgetAnalysisPage.js';
import { createChiffrageRatiosPage } from './ChiffrageRatiosPage.js';
import { Table } from '../components/Table.js';
import { toast } from '../components/Toast.js';

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function statusBadge(status) {
  const s = String(status || '').toLowerCase();
  if (s === 'active' || s === 'actif') return '<span class="badge badge-success">Actif</span>';
  if (s === 'archived' || s === 'closed') return '<span class="badge badge-secondary">Closed</span>';
  if (s === 'canceled' || s === 'cancelled') return '<span class="badge badge-warning">Canceled</span>';
  return `<span class="badge badge-secondary">${escapeHtml(status || '-')}</span>`;
}

function fmtNum(v) {
  if (v === null || v === undefined || v === '') return '-';
  const n = Number(v);
  if (Number.isNaN(n)) return escapeHtml(String(v));
  return n.toLocaleString('fr-FR');
}

function normalize(s) {
  return String(s ?? '').toLowerCase().normalize('NFD').replace(/\p{Diacritic}/gu, '');
}

function fmtVal(v) {
  if (v === null || v === undefined || v === '') return '<span class="text-muted">-</span>';
  return escapeHtml(String(v));
}

export function createChiffrageProjectsPage() {
  let container = null;
  let budgetPage = null;
  let costPage = null;
  let edePage = null;
  let analysisPage = null;
  let ratiosPage = null;
  let projectsTable = null;
  let state = {
    common: { q: '', project_no: '' },
    activeTab: 'projets',
    loading: false,
    error: null,
    projects: [],
    total: 0,
    page: 1,
    pageSize: 200,
    search: '',
    filtersOpen: false,
    filters: {
      location_country: '',
      status: 'active',
    },
    showForm: false,
    editing: null,
    importLoading: false,
    preview: null,
    previewSelected: {}, // key -> bool (creates + individual field changes)
  };

  function setState(patch) { state = { ...state, ...patch }; render(); }

  async function load() {
    setState({ loading: true, error: null });
    try {
      const data = await chiffrageApi.listProjects({
        page: state.page,
        page_size: state.pageSize,
        q: state.search || undefined,
        status: state.filters.status || undefined,
      });
      const items = Array.isArray(data?.items) ? data.items : (Array.isArray(data) ? data : []);
      const total = typeof data?.total === 'number' ? data.total : items.length;
      console.debug('[ChiffrageProjects] load result', { total, items: items.length, rawKeys: data && typeof data === 'object' ? Object.keys(data) : null });
      setState({ loading: false, projects: items, total });
    } catch (e) {
      console.error('[ChiffrageProjects] load error', e);
      setState({ loading: false, error: e?.message || 'Erreur de chargement' });
    }
  }

  function activeFiltersCount() {
    const f = state.filters || {};
    return Object.values(f).filter(v => String(v || '').trim() !== '').length;
  }

  function filtered() {
    const q = normalize(state.common?.q || state.search).trim();
    const projectNo = normalize(state.common?.project_no).trim();
    const f = state.filters || {};
    return state.projects.filter(p => {
      if (q) {
        const hay = [p.reference, p.name, p.location_country, p.location_number, p.project_category, p.status, p.building_area_m2, p.land_area_m2, p.seats_count]
          .map(normalize).join(' ');
        if (!hay.includes(q)) return false;
      }
      if (projectNo && !normalize(p.reference).includes(projectNo)) return false;
      if (f.location_country && !normalize(p.location_country).includes(normalize(f.location_country))) return false;
      if (f.status && String(p.status || '').toLowerCase() !== String(f.status).toLowerCase()) return false;
      return true;
    });
  }

  function rowKey(row) {
    return `${row.action}:${row.existing_id || 'new'}:${row.row_num}:${row.data?.reference || ''}:${row.data?.name || ''}`;
  }
  function fieldKey(row, field) {
    return `${rowKey(row)}::${field}`;
  }

  function isRowSelected(row) {
    if (row.action === 'create') return !!state.previewSelected[rowKey(row)];
    const changes = row.changes || [];
    return changes.length > 0 && changes.every(c => !!state.previewSelected[fieldKey(row, c.field)]);
  }
  function isRowPartiallySelected(row) {
    if (row.action === 'create') return false;
    const changes = row.changes || [];
    const n = changes.filter(c => !!state.previewSelected[fieldKey(row, c.field)]).length;
    return n > 0 && n < changes.length;
  }

  async function handleImport(file) {
    if (!file) return;
    setState({ importLoading: true });
    try {
      const preview = await chiffrageApi.previewProjectsImport(file);
      const selected = {};
      for (const row of (preview.rows || [])) {
        if (row.action === 'create') {
          selected[rowKey(row)] = true;
        } else if (row.action === 'update') {
          for (const c of (row.changes || [])) selected[fieldKey(row, c.field)] = true;
        }
      }
      setState({ importLoading: false, preview, previewSelected: selected });
    } catch (e) {
      setState({ importLoading: false });
      toast.show(e?.message || "Erreur analyse Excel", 'error');
    }
  }

  async function applyPreview() {
    if (!state.preview) return;
    const creates = [];
    const updates = [];
    for (const row of (state.preview.rows || [])) {
      if (row.action === 'create') {
        if (state.previewSelected[rowKey(row)]) creates.push(row.data);
      } else if (row.action === 'update') {
        const fields = {};
        for (const c of (row.changes || [])) {
          if (state.previewSelected[fieldKey(row, c.field)]) fields[c.field] = c.new;
        }
        if (Object.keys(fields).length) updates.push({ id: row.existing_id, fields });
      }
    }
    if (!creates.length && !updates.length) {
      toast.show('Aucune modification sélectionnée.', 'warning');
      return;
    }
    setState({ importLoading: true });
    try {
      const res = await chiffrageApi.applyProjectsImport({ creates, updates });
      toast.show(`Import appliqué: ${res.created} créé(s), ${res.updated} mis à jour, ${res.skipped} ignoré(s)`, 'success');
      if (res.total_errors) toast.show(`${res.total_errors} erreur(s) lors de l'application.`, 'warning');
      state = { ...state, importLoading: false, preview: null, previewSelected: {}, search: '', page: 1 };
      render();
      await load();
    } catch (e) {
      setState({ importLoading: false });
      toast.show(e?.message || "Erreur application import", 'error');
    }
  }

  function closePreview() { setState({ preview: null, previewSelected: {} }); }

  async function handleSave(form) {
    const payload = {
      reference: form.reference.value.trim() || null,
      name: form.name.value.trim(),
      typology: form.typology.value || 'SALLE_DE_CULTE',
      location_country: form.location_country.value.trim() || null,
      location_number: form.location_number.value.trim() || null,
      project_category: form.project_category.value.trim() || null,
      building_area_m2: form.building_area_m2.value ? Number(form.building_area_m2.value) : null,
      land_area_m2: form.land_area_m2.value ? Number(form.land_area_m2.value) : null,
      seats_count: form.seats_count.value ? Number(form.seats_count.value) : null,
      status: form.status.value || 'active',
      currency_code: 'EUR',
    };
    try {
      if (state.editing) {
        await chiffrageApi.updateProject(state.editing.id, payload);
        toast.show('Projet mis à jour', 'success');
      } else {
        await chiffrageApi.createProject(payload);
        toast.show('Projet créé', 'success');
      }
      setState({ showForm: false, editing: null });
      await load();
    } catch (e) {
      toast.show(e?.message || 'Erreur enregistrement', 'error');
    }
  }

  function openForm(project = null) { setState({ showForm: true, editing: project }); }
  function closeForm() { setState({ showForm: false, editing: null }); }

  function renderForm() {
    if (!state.showForm) return '';
    const p = state.editing || {};
    return `
      <div class="modal-overlay" id="project-modal">
        <div class="modal open" style="max-width:760px;width:95vw;">
          <div class="modal-content">
            <div class="modal-header">
              <h2>${p.id ? 'Modifier le projet' : 'Nouveau projet'}</h2>
              <button type="button" class="modal-close" id="project-form-close" aria-label="Fermer">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <form id="project-form">
              <div class="modal-body">
                <div class="form-grid-2">
                  <div class="form-group"><label>Project No.</label><input class="form-input" name="reference" value="${escapeHtml(p.reference || '')}"></div>
                  <div class="form-group"><label>Project *</label><input class="form-input" name="name" required value="${escapeHtml(p.name || '')}"></div>
                  <div class="form-group"><label>Geo Name</label><input class="form-input" name="location_country" value="${escapeHtml(p.location_country || '')}"></div>
                  <div class="form-group"><label>Location Number</label><input class="form-input" name="location_number" value="${escapeHtml(p.location_number || '')}"></div>
                  <div class="form-group form-group-full"><label>Project Category Local Description</label><input class="form-input" name="project_category" value="${escapeHtml(p.project_category || '')}"></div>
                  <div class="form-group"><label>Building Area</label><input class="form-input" name="building_area_m2" type="number" step="0.01" value="${p.building_area_m2 ?? ''}"></div>
                  <div class="form-group"><label>Property Area</label><input class="form-input" name="land_area_m2" type="number" step="0.01" value="${p.land_area_m2 ?? ''}"></div>
                  <div class="form-group"><label>Seats</label><input class="form-input" name="seats_count" type="number" step="1" value="${p.seats_count ?? ''}"></div>
                  <div class="form-group"><label>Project Status</label>
                    <select class="form-input" name="status">
                      <option value="active" ${String(p.status||'active')==='active'?'selected':''}>Active</option>
                      <option value="archived" ${String(p.status||'')==='archived'?'selected':''}>Closed / Archived</option>
                    </select>
                  </div>
                </div>
                <input type="hidden" name="typology" value="${escapeHtml(p.typology || 'SALLE_DE_CULTE')}">
              </div>
              <div class="form-actions">
                <button type="button" class="btn btn-secondary" id="project-form-cancel">Annuler</button>
                <button type="submit" class="btn btn-primary">${p.id ? 'Enregistrer' : 'Créer'}</button>
              </div>
            </form>
          </div>
        </div>
      </div>`;
  }

  function renderPreviewModal() {
    if (!state.preview) return '';
    const p = state.preview;
    const rows = p.rows || [];
    const creates = rows.filter(r => r.action === 'create');
    const updates = rows.filter(r => r.action === 'update');
    let selectedCount = 0;
    for (const row of rows) {
      if (row.action === 'create') { if (state.previewSelected[rowKey(row)]) selectedCount++; }
      else for (const c of (row.changes || [])) { if (state.previewSelected[fieldKey(row, c.field)]) selectedCount++; }
    }

    const renderCreate = (row) => {
      const key = rowKey(row);
      const checked = !!state.previewSelected[key];
      return `
        <label class="preview-row" style="display:block;padding:10px 12px;border-bottom:1px solid var(--color-border-light,#e5e7eb);cursor:pointer;">
          <div style="display:flex;gap:10px;align-items:flex-start;">
            <input type="checkbox" data-preview-key="${escapeHtml(key)}" ${checked ? 'checked' : ''} style="margin-top:4px;">
            <div style="flex:1;min-width:0;">
              <div style="font-weight:500;">${escapeHtml(row.data?.name || '-')} <span class="text-muted" style="font-weight:400;">(N° ${escapeHtml(row.data?.reference || '-')})</span>
                ${row.duplicate_in_file ? '<span class="badge badge-warning" style="margin-left:6px;">Doublon fichier</span>' : ''}
              </div>
              <div class="text-muted" style="font-size:12px;margin-top:4px;">${escapeHtml(row.data?.location_country || '-')} · Loc. ${escapeHtml(row.data?.location_number || '-')} · ${escapeHtml(row.data?.project_category || '-')}</div>
            </div>
          </div>
        </label>`;
    };

    const renderUpdate = (row) => {
      const changes = row.changes || [];
      const allChecked = isRowSelected(row);
      const partial = isRowPartiallySelected(row);
      return `
        <div class="preview-row" style="padding:10px 12px;border-bottom:1px solid var(--color-border-light,#e5e7eb);">
          <div style="display:flex;gap:10px;align-items:flex-start;">
            <input type="checkbox" data-preview-row-toggle="${escapeHtml(rowKey(row))}" ${allChecked ? 'checked' : ''} data-partial="${partial ? '1' : '0'}" style="margin-top:4px;">
            <div style="flex:1;min-width:0;">
              <div style="font-weight:500;">${escapeHtml(row.existing_name || row.data?.name || '-')}
                <span class="text-muted" style="font-weight:400;">(N° ${escapeHtml(row.data?.reference || '-')}, id ${row.existing_id})</span>
                ${row.duplicate_in_file ? '<span class="badge badge-warning" style="margin-left:6px;">Doublon fichier</span>' : ''}
              </div>
              <div style="margin-top:8px;display:grid;gap:6px;">
                ${changes.map(c => {
                  const k = fieldKey(row, c.field);
                  const checked = !!state.previewSelected[k];
                  return `
                    <label class="preview-change-row" style="display:flex;gap:8px;align-items:flex-start;font-size:13px;cursor:pointer;flex-wrap:wrap;">
                      <input type="checkbox" data-preview-key="${escapeHtml(k)}" ${checked ? 'checked' : ''} style="margin-top:3px;">
                      <span class="preview-change-label" style="min-width:170px;color:var(--color-text-muted,#6b7280);">${escapeHtml(c.label)}</span>
                      <span style="flex:1;min-width:0;">${fmtVal(c.old)} <span style="opacity:.7">→</span> <strong>${fmtVal(c.new)}</strong></span>
                    </label>`;
                }).join('')}
              </div>
            </div>
          </div>
        </div>`;
    };

    return `
      <div class="modal-overlay" id="import-preview-modal">
        <div class="modal" style="max-width:980px;width:96vw;">
          <div class="modal-content">
            <div class="modal-header">
              <h2>Vérification import projets</h2>
              <button class="btn-icon" id="import-preview-close" title="Fermer" type="button" aria-label="Fermer">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <div class="modal-body" style="max-height:72vh;overflow:auto;">
              <p class="text-muted" style="margin-top:0;">Fichier: <strong>${escapeHtml(p.source_file || '-')}</strong> · ${p.total_rows || 0} ligne(s) lue(s)</p>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
                <span class="badge badge-success">Nouveaux: ${p.summary?.create || 0}</span>
                <span class="badge badge-warning">Modifiés: ${p.summary?.update || 0}</span>
                <span class="badge badge-secondary">Inchangés: ${p.summary?.unchanged || 0}</span>
                <span class="badge badge-secondary">Doublons fichier: ${p.summary?.duplicates_in_file || 0}</span>
              </div>
              <div class="alert alert-info" style="margin-bottom:12px;">Valide les modifications <strong>champ par champ</strong> pour les projets existants. Les lignes non cochées seront ignorées.</div>

              ${creates.length ? `
                <div style="margin:16px 0 8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                  <h3 style="margin:0;font-size:15px;">Nouveaux projets à créer (${creates.length})</h3>
                  <div style="display:flex;gap:8px;">
                    <button type="button" class="btn btn-sm btn-secondary" id="preview-select-all-create">Tout cocher</button>
                    <button type="button" class="btn btn-sm btn-secondary" id="preview-select-none-create">Tout décocher</button>
                  </div>
                </div>
                <div style="border:1px solid var(--color-border-light,#e5e7eb);border-radius:8px;overflow:hidden;">
                  ${creates.map(renderCreate).join('')}
                </div>
              ` : ''}

              ${updates.length ? `
                <div style="margin:16px 0 8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                  <h3 style="margin:0;font-size:15px;">Projets existants modifiés (${updates.length})</h3>
                  <div style="display:flex;gap:8px;">
                    <button type="button" class="btn btn-sm btn-secondary" id="preview-select-all-update">Tout cocher</button>
                    <button type="button" class="btn btn-sm btn-secondary" id="preview-select-none-update">Tout décocher</button>
                  </div>
                </div>
                <div style="border:1px solid var(--color-border-light,#e5e7eb);border-radius:8px;overflow:hidden;">
                  ${updates.map(renderUpdate).join('')}
                </div>
              ` : ''}

              ${!creates.length && !updates.length ? '<div class="empty-state" style="padding:24px 0;">Aucune création ni modification détectée. Tout est déjà à jour.</div>' : ''}
            </div>
            <div class="modal-footer" style="display:flex;gap:8px;justify-content:space-between;align-items:center;flex-wrap:wrap;">
              <span class="text-muted">${selectedCount} modification(s) sélectionnée(s)</span>
              <div style="display:flex;gap:8px;">
                <button type="button" class="btn btn-secondary" id="import-preview-cancel">Annuler</button>
                <button type="button" class="btn btn-primary" id="import-preview-apply" ${state.importLoading ? 'disabled' : ''}>${state.importLoading ? 'Application...' : 'Appliquer la sélection'}</button>
              </div>
            </div>
          </div>
        </div>
      </div>`;
  }

  function getProjectsTable() {
    if (projectsTable) return projectsTable;
    projectsTable = new Table({
      columns: [
        { key: 'reference', label: 'Project No.', sortable: true, width: '110px' },
        { key: 'name', label: 'Project', sortable: true, render: (p, esc) => `<a href="#/chiffrage/projects/${p.id}" class="link-primary" title="${esc(p.name || '')}" style="display:block;max-width:320px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(p.name || '-')}</a>` },
        { key: 'location_country', label: 'Geo', sortable: true, width: '90px' },
        { key: 'project_category', label: 'Catégorie', sortable: true, width: '170px', render: (p, esc) => `<span title="${esc(p.project_category || '')}" style="display:block;max-width:170px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(p.project_category || '-')}</span>` },
        { key: 'building_area_m2', label: 'Surf. bât. (m²)', sortable: true, width: '110px', render: (p) => fmtNum(p.building_area_m2) },
        { key: 'land_area_m2', label: 'Surf. terrain (m²)', sortable: true, width: '120px', render: (p) => fmtNum(p.land_area_m2) },
        { key: 'seats_count', label: 'Places', sortable: true, width: '80px', render: (p) => fmtNum(p.seats_count) },
        { key: 'status', label: 'Statut', sortable: true, width: '110px', render: (p) => statusBadge(p.status) },
      ],
      actions: [
        { key: 'open', label: 'Ouvrir', title: 'Ouvrir le tableau des co\u00fbts', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>' },
        { key: 'edit', label: 'Modifier', title: 'Modifier', icon: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"></path><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path></svg>' },
      ],
      getItemId: (p) => p.id,
      emptyMessage: 'Aucun projet affich\u00e9. Utilisez \u00ab Actualiser \u00bb pour importer le fichier Excel ou r\u00e9initialisez les filtres.',
      loading: false,
      onSort: (column, order) => {
        state.sortBy = column;
        state.sortOrder = order;
        render();
      },
      onAction: (action, project) => {
        if (action === 'open') {
          window.location.hash = `#/chiffrage/projects/${project.id}`;
        } else if (action === 'edit') {
          openForm(project);
        }
      },
    });
    return projectsTable;
  }

  function refreshProjectsTableOnly() {
    const rows = sortProjects(filtered());
    const host = container?.querySelector('.table-wrapper')?.parentElement;
    const tableHost = container?.querySelector('[data-projects-table]');
    // replace existing rendered table
    const existing = container?.querySelector('.table-wrapper');
    if (existing) {
      const table = getProjectsTable();
      table.loading = !!state.loading;
      table.error = state.error || null;
      table.setData({
        items: rows,
        total: state.total || rows.length,
        page: state.page || 1,
        pageSize: state.page_size || 200,
        totalPages: Math.max(1, Math.ceil((state.total || rows.length) / (state.page_size || 200))),
        sortBy: state.sortBy || 'reference',
        sortOrder: state.sortOrder || 'asc',
      });
      const el = table.render();
      el.style.maxHeight = 'calc(100vh - 320px)';
      el.style.overflow = 'auto';
      const tbl = el.querySelector('table');
      if (tbl) { tbl.style.tableLayout = 'fixed'; tbl.style.width = '100%'; }
      existing.replaceWith(el);
    }
    const info = container?.querySelector('.users-pagination .pagination-info');
    if (info) {
      const totalPages = Math.max(1, Math.ceil((state.total || rows.length) / (state.page_size || 200)));
      info.innerHTML = `Affichage <strong>${rows.length}</strong> sur <strong>${state.total || rows.length}</strong> (page ${state.page || 1}/${totalPages})`;
    }
  }

  function sortProjects(rows) {
    const key = state.sortBy || 'reference';
    const dir = state.sortOrder === 'desc' ? -1 : 1;
    const numeric = new Set(['building_area_m2','land_area_m2','seats_count']);
    return [...rows].sort((a,b) => {
      let av = a?.[key];
      let bv = b?.[key];
      if (numeric.has(key)) {
        av = av == null || av === '' ? Number.NEGATIVE_INFINITY : Number(av);
        bv = bv == null || bv === '' ? Number.NEGATIVE_INFINITY : Number(bv);
        return (av - bv) * dir;
      }
      av = (av ?? '').toString().toLowerCase();
      bv = (bv ?? '').toString().toLowerCase();
      return av.localeCompare(bv, 'fr', { numeric: true, sensitivity: 'base' }) * dir;
    });
  }

  function renderTable() {
    const rows = sortProjects(filtered());
    const table = getProjectsTable();
    table.loading = !!state.loading;
    table.error = state.error || null;
    table.setData({
      items: rows,
      total: state.total || rows.length,
      page: state.page || 1,
      pageSize: state.page_size || 200,
      totalPages: Math.max(1, Math.ceil((state.total || rows.length) / (state.page_size || 200))),
      sortBy: state.sortBy || 'reference',
      sortOrder: state.sortOrder || 'asc',
    });
    return `<div data-projects-table></div>`;
  }

  function getGeoOptions() {
    const set = new Set();
    (state.projects || []).forEach(p => {
      const v = (p.location_country || '').trim();
      if (v) set.add(v);
    });
    return Array.from(set).sort((a,b) => a.localeCompare(b, 'fr'));
  }

  function getStatusOptions() {
    const set = new Set();
    (state.projects || []).forEach(p => {
      const v = (p.status || '').trim();
      if (v) set.add(v);
    });
    return Array.from(set).sort((a,b) => a.localeCompare(b, 'fr'));
  }

  function renderProjectsTab() {
    const rows = filtered();
    const totalPages = Math.max(1, Math.ceil((state.total || rows.length) / (state.page_size || 200)));
    return `
      ${renderTable()}

      <div class="users-pagination">
        <div class="pagination-info">Affichage <strong>${rows.length}</strong> sur <strong>${state.total || rows.length}</strong> (page ${state.page || 1}/${totalPages})</div>
        <div class="pagination-controls">
          <button class="btn btn-sm btn-secondary" id="projects-page-prev" ${(state.page || 1) <= 1 ? 'disabled' : ''}>Précédent</button>
          <button class="btn btn-sm btn-secondary" id="projects-page-next" ${(state.page || 1) >= totalPages ? 'disabled' : ''}>Suivant</button>
        </div>
      </div>

      ${renderForm()}
      ${renderPreviewModal()}
    `;
  }

  async function mountBudgetTab() {
    const host = container?.querySelector('#budget-tab-host');
    if (!host) return;
    if (!budgetPage) budgetPage = createChiffrageNomenclaturePage({ embedded: true, getCommonFilters: () => state.common });
    const el = await budgetPage.render();
    host.replaceWith(el);
  }

  async function mountCostTab() {
    const host = container?.querySelector('#cost-tab-host');
    if (!host) return;
    if (!costPage) costPage = createChiffrageCostDetailsPage({ embedded: true, getCommonFilters: () => state.common });
    const el = await costPage.render();
    host.replaceWith(el);
  }

  async function mountEdeTab() {
    const host = container?.querySelector('#ede-tab-host');
    if (!host) return;
    if (!edePage) edePage = createChiffrageBudgetEdePage({ embedded: true, getCommonFilters: () => state.common });
    const el = await edePage.render();
    host.replaceWith(el);
  }

  async function mountAnalysisTab() {
    const host = container?.querySelector('#analysis-tab-host');
    if (!host) return;
    if (!analysisPage) analysisPage = createChiffrageBudgetAnalysisPage({ embedded: true, getCommonFilters: () => state.common });
    const el = await analysisPage.render();
    host.replaceWith(el);
  }

  async function mountRatiosTab() {
    const host = container?.querySelector('#ratios-tab-host');
    if (!host) return;
    if (!ratiosPage) ratiosPage = createChiffrageRatiosPage({ embedded: true });
    const el = await ratiosPage.render();
    host.replaceWith(el);
  }

  function render() {
    if (!container) return;
    container.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <h1>${state.activeTab === 'projets' ? 'Projets' : (state.activeTab === 'ede' ? 'Budget EDE' : (state.activeTab === 'budgets' ? 'Budget PMC' : (state.activeTab === 'couts' ? 'Coût réel PMC' : 'Analyse')))}</h1>
        </div>
        <div class="page-header-right">
          <span class="page-info">${state.activeTab === 'projets' ? `${state.total} projet(s)` : ''}</span>
        </div>
      </div>

      <div class="admin-tabs" role="tablist" aria-label="Navigation chiffrage">
        <button role="tab" class="admin-tab" data-tab="projets" aria-selected="${state.activeTab === 'projets'}">Projets</button>
        <button role="tab" class="admin-tab" data-tab="ede" aria-selected="${state.activeTab === 'ede'}">Budget EDE</button>
        <button role="tab" class="admin-tab" data-tab="budgets" aria-selected="${state.activeTab === 'budgets'}">Budget PMC</button>
        <button role="tab" class="admin-tab" data-tab="couts" aria-selected="${state.activeTab === 'couts'}">Coût réel PMC</button>
        <button role="tab" class="admin-tab" data-tab="ratios" aria-selected="${state.activeTab === 'ratios'}">Ratios</button>
        <button role="tab" class="admin-tab" data-tab="analyse" aria-selected="${state.activeTab === 'analyse'}">Analyse</button>
      </div>

            ${state.activeTab === 'projets' ? `
      <div class="users-toolbar" style="display:flex;flex-wrap:nowrap;gap:8px;align-items:center;overflow-x:auto;margin-bottom:16px;">
        <label class="sr-only" for="common-search">Rechercher</label>
        <input id="common-search" type="search" class="form-input" placeholder="Rechercher..." value="${escapeHtml(state.common.q || '')}" style="width:180px;min-width:140px;flex:0 1 180px;">
        <input id="common-project-no" type="search" class="form-input" placeholder="Project No..." value="${escapeHtml(state.common.project_no || '')}" style="width:140px;min-width:110px;flex:0 0 140px;">
        <select id="filter-location_country" class="form-input" style="width:160px;min-width:130px;flex:0 0 160px;">
          <option value="">Tous les Geo</option>
          ${getGeoOptions().map(g => `<option value="${escapeHtml(g)}" ${state.filters.location_country === g ? 'selected' : ''}>${escapeHtml(g)}</option>`).join('')}
        </select>
        <select id="filter-status" class="form-input" style="width:160px;min-width:130px;flex:0 0 160px;">
          <option value="">Tous les statuts</option>
          ${getStatusOptions().map(st => { const label = st === 'active' ? 'Active' : (st === 'archived' ? 'Closed / Archived' : st); return `<option value="${escapeHtml(st)}" ${state.filters.status === st ? 'selected' : ''}>${escapeHtml(label)}</option>`; }).join('')}
        </select>
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:nowrap;align-items:center;flex:0 0 auto;">
          <button class="btn btn-secondary" id="projects-filters-reset">Réinitialiser</button>
          <input type="file" id="projects-import-file" accept=".xlsx,.xlsm,.xls" style="display:none">
          <button class="btn btn-secondary" id="projects-refresh-import" ${state.importLoading ? 'disabled' : ''}>${state.importLoading ? 'Analyse...' : 'Actualiser'}</button>
          <button class="btn btn-primary" id="projects-new">${state.showForm && !state.editing ? 'Fermer' : 'Nouveau projet'}</button>
        </div>
      </div>
      ` : ''}

      <div data-tab-content>
        ${state.activeTab === 'projets' ? renderProjectsTab() : (state.activeTab === 'budgets' ? '<div id="budget-tab-host"></div>' : (state.activeTab === 'couts' ? '<div id="cost-tab-host"></div>' : (state.activeTab === 'ede' ? '<div id="ede-tab-host"></div>' : (state.activeTab === 'ratios' ? '<div id="ratios-tab-host"></div>' : '<div id="analysis-tab-host"></div>'))))}
      </div>
    `;

    bind();
    if (state.activeTab === 'projets') {
      const host = container.querySelector('[data-projects-table]');
      if (host) {
        const table = getProjectsTable();
        const rows = sortProjects(filtered());
        table.loading = !!state.loading;
        table.error = state.error || null;
        table.onRetry = () => load();
        table.setData({
          items: rows,
          total: state.total || rows.length,
          page: state.page || 1,
          pageSize: state.page_size || 200,
          totalPages: Math.max(1, Math.ceil((state.total || rows.length) / (state.page_size || 200))),
          sortBy: state.sortBy || 'reference',
          sortOrder: state.sortOrder || 'asc',
        });
        const el = table.render();
        el.style.maxHeight = 'calc(100vh - 320px)';
        el.style.overflow = 'auto';
        const tbl = el.querySelector('table');
        if (tbl) { tbl.style.tableLayout = 'fixed'; tbl.style.width = '100%'; }
        // sticky header is handled by .table-wrapper th in app.css (dark-mode compatible)
        host.replaceWith(el);
      }
    } else if (state.activeTab === 'budgets') {
      mountBudgetTab();
    } else if (state.activeTab === 'couts') {
      mountCostTab();
    } else if (state.activeTab === 'ede') {
      mountEdeTab();
    } else if (state.activeTab === 'ratios') {
      mountRatiosTab();
    } else if (state.activeTab === 'analyse') {
      mountAnalysisTab();
    }
  }

  function bind() {
    container.querySelectorAll('.admin-tab[data-tab]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const tab = btn.dataset.tab;
        if (tab === state.activeTab) return;
        state.activeTab = tab;
        render();
        if (tab === 'projets' && !state.projects.length && !state.loading) {
          await load();
        }
      });
    });

    container.querySelector('#projects-create')?.addEventListener('click', () => openForm(null));
    container.querySelector('#projects-refresh-import')?.addEventListener('click', () => {
      container.querySelector('#projects-import-file')?.click();
    });
    container.querySelector('#projects-import-file')?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      e.target.value = '';
      if (file) await handleImport(file);
    });

    const searchEl = container.querySelector('#common-search');
    searchEl?.addEventListener('input', (e) => {
      state.common = { ...state.common, q: e.target.value };
      state.search = e.target.value;
      if (state.activeTab === 'projets') {
        refreshProjectsTableOnly();
      }
      // for budget/cost tabs: wait for Enter to reload
    });
    searchEl?.addEventListener('keydown', async (e) => {
      if (e.key === 'Enter') {
        if (state.activeTab === 'budgets' && budgetPage?.reload) await budgetPage.reload();
        if (state.activeTab === 'couts' && costPage?.reload) await costPage.reload();
        if (state.activeTab === 'ede' && edePage?.reload) await edePage.reload();
        if (state.activeTab === 'analyse' && analysisPage?.reload) await analysisPage.reload();
      }
    });

    const projNoEl = container.querySelector('#common-project-no');
    projNoEl?.addEventListener('input', (e) => {
      state.common = { ...state.common, project_no: e.target.value };
      if (state.activeTab === 'projets') {
        refreshProjectsTableOnly();
      }
      // for budget/cost tabs: wait for Enter to reload
    });
    projNoEl?.addEventListener('keydown', async (e) => {
      if (e.key === 'Enter') {
        if (state.activeTab === 'budgets' && budgetPage?.reload) await budgetPage.reload();
        if (state.activeTab === 'couts' && costPage?.reload) await costPage.reload();
        if (state.activeTab === 'ede' && edePage?.reload) await edePage.reload();
        if (state.activeTab === 'analyse' && analysisPage?.reload) await analysisPage.reload();
      }
    });

    container.querySelector('#common-filters-reset')?.addEventListener('click', async () => {
      state.filters = { location_country: '', status: 'active' };
      state.search = '';
      state.common = { q: '', project_no: '' };
      state.page = 1;
      render();
      if (state.activeTab === 'projets') await load();
      if (state.activeTab === 'budgets' && budgetPage?.reload) await budgetPage.reload();
      if (state.activeTab === 'couts' && costPage?.reload) await costPage.reload();
      if (state.activeTab === 'ede' && edePage?.reload) await edePage.reload();
      if (state.activeTab === 'analyse' && analysisPage?.reload) await analysisPage.reload();
    });

    const bindFilter = (id, key) => {
      const el = container.querySelector(id);
      if (!el) return;
      const eventName = el.tagName === 'SELECT' ? 'change' : 'input';
      el.addEventListener(eventName, (e) => {
        state.filters = { ...state.filters, [key]: e.target.value };
        const focusId = id;
        const pos = e.target.selectionStart;
        render();
        const next = container.querySelector(focusId);
        if (next && next.tagName !== 'SELECT') {
          next.focus();
          if (pos != null && next.setSelectionRange) next.setSelectionRange(pos, pos);
        }
      });
    };
    bindFilter('#filter-location_country', 'location_country');
    // status filter is server-side
    const statusEl = container.querySelector('#filter-status');
    statusEl?.addEventListener('change', async (e) => {
      state.filters = { ...state.filters, status: e.target.value };
      state.page = 1;
      render();
      await load();
    });

    container.querySelector('#projects-filters-toggle')?.addEventListener('click', () => {
      state.filtersOpen = !state.filtersOpen;
      render();
    });

    container.querySelector('#projects-filters-reset')?.addEventListener('click', async () => {
      state.filters = { location_country: '', status: '' };
      state.search = '';
      state.common = { q: '', project_no: '' };
      state.page = 1;
      render();
      await load();
    });
    container.querySelector('#projects-page-prev')?.addEventListener('click', async () => {
      if ((state.page || 1) > 1) { state.page = (state.page || 1) - 1; render(); await load(); }
    });
    container.querySelector('#projects-page-next')?.addEventListener('click', async () => {
      const totalPages = Math.max(1, Math.ceil((state.total || 0) / (state.page_size || 200)));
      if ((state.page || 1) < totalPages) { state.page = (state.page || 1) + 1; render(); await load(); }
    });

    container.querySelectorAll('[data-action="open"]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = Number(btn.getAttribute('data-id'));
        try {
          const budgets = await chiffrageApi.listBudgets(id);
          let best = null;
          for (const b of (budgets.items || [])) {
            const vRes = await chiffrageApi.listVersions(b.id);
            for (const v of (vRes.items || [])) {
              if (!best || v.is_baseline || (v.version_number > (best.version_number || 0))) best = v;
            }
          }
          if (best) {
            window.location.hash = `#/chiffrage/versions/${best.id}`;
            return;
          }
        } catch (_) { /* fallback below */ }
        window.location.hash = `#/chiffrage/projects/${id}`;
      });
    });

    container.querySelectorAll('[data-action="edit"]').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = Number(btn.getAttribute('data-id'));
        const p = state.projects.find(x => x.id === id);
        if (p) openForm(p);
      });
    });

    container.querySelector('#project-form-close')?.addEventListener('click', closeForm);
    container.querySelector('#project-form-cancel')?.addEventListener('click', closeForm);
    container.querySelector('#project-modal')?.addEventListener('click', (e) => {
      if (e.target.id === 'project-modal') closeForm();
    });
    container.querySelector('#project-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      await handleSave(e.target);
    });

    container.querySelector('#import-preview-close')?.addEventListener('click', closePreview);
    container.querySelector('#import-preview-cancel')?.addEventListener('click', closePreview);
    container.querySelector('#import-preview-modal')?.addEventListener('click', (e) => {
      if (e.target.id === 'import-preview-modal') closePreview();
    });
    container.querySelector('#import-preview-apply')?.addEventListener('click', applyPreview);

    const toggleGroup = (action, value) => {
      const next = { ...state.previewSelected };
      for (const row of (state.preview?.rows || [])) {
        if (row.action === action) {
          if (action === 'create') next[rowKey(row)] = value;
          else for (const c of (row.changes || [])) next[fieldKey(row, c.field)] = value;
        }
      }
      state.previewSelected = next;
      render();
    };
    container.querySelector('#preview-select-all-create')?.addEventListener('click', () => toggleGroup('create', true));
    container.querySelector('#preview-select-none-create')?.addEventListener('click', () => toggleGroup('create', false));
    container.querySelector('#preview-select-all-update')?.addEventListener('click', () => toggleGroup('update', true));
    container.querySelector('#preview-select-none-update')?.addEventListener('click', () => toggleGroup('update', false));

    container.querySelectorAll('[data-preview-row-toggle]').forEach(cb => {
      cb.addEventListener('change', () => {
        const key = cb.getAttribute('data-preview-row-toggle');
        const row = (state.preview?.rows || []).find(r => rowKey(r) === key);
        if (!row) return;
        const next = { ...state.previewSelected };
        for (const c of (row.changes || [])) next[fieldKey(row, c.field)] = cb.checked;
        state.previewSelected = next;
        render();
      });
    });

    container.querySelectorAll('input[type="checkbox"][data-preview-key]').forEach(cb => {
      cb.addEventListener('change', () => {
        state.previewSelected = { ...state.previewSelected, [cb.getAttribute('data-preview-key')]: cb.checked };
        render();
      });
    });
  }

  return {
    async render(route) {
      container = document.createElement('div');
      container.className = 'page-content chiffrage-projects-page';
      const tab = route?.initialTab || route?.query?.tab;
      state.activeTab = (tab === 'budgets' || tab === 'budget') ? 'budgets'
        : ((tab === 'couts' || tab === 'cout-reel' || tab === 'costs') ? 'couts'
        : ((tab === 'ede' || tab === 'budget-ede') ? 'ede'
        : ((tab === 'ratios' || tab === 'ratio') ? 'ratios'
        : ((tab === 'analyse' || tab === 'analysis') ? 'analyse' : 'projets'))));
      render();
      if (state.activeTab === 'projets') await load();
      return container;
    },
    unmount() { container = null; budgetPage = null; costPage = null; edePage = null; analysisPage = null; ratiosPage = null; }
  };
}
