import { chiffrageApi } from '../services/chiffrageApi.js';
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
  let state = {
    loading: false,
    error: null,
    projects: [],
    total: 0,
    page: 1,
    pageSize: 200,
    search: '',
    showForm: false,
    editing: null,
    importLoading: false,
    preview: null,
    previewSelected: {}, // key -> bool
  };

  function setState(patch) { state = { ...state, ...patch }; render(); }

  async function load() {
    setState({ loading: true, error: null });
    try {
      const data = await chiffrageApi.listProjects({ page: state.page, page_size: state.pageSize, search: state.search || undefined });
      setState({ loading: false, projects: data.items || [], total: data.total ?? 0 });
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur de chargement' });
    }
  }

  function filtered() {
    const q = normalize(state.search).trim();
    if (!q) return state.projects;
    return state.projects.filter(p => {
      const hay = [p.reference, p.name, p.location_country, p.location_number, p.project_category, p.status, p.building_area_m2, p.land_area_m2, p.seats_count]
        .map(normalize).join(' ');
      return hay.includes(q);
    });
  }

  function previewKey(row) {
    return `${row.action}:${row.existing_id || 'new'}:${row.data?.reference || ''}:${row.data?.name || ''}:${row.row_num}`;
  }

  async function handleImport(file) {
    if (!file) return;
    setState({ importLoading: true });
    try {
      const preview = await chiffrageApi.previewProjectsImport(file);
      const selected = {};
      for (const row of (preview.rows || [])) {
        // default: create checked, updates checked
        selected[previewKey(row)] = true;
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
      if (!state.previewSelected[previewKey(row)]) continue;
      if (row.action === 'create') creates.push(row.data);
      if (row.action === 'update') {
        updates.push({ id: row.existing_id, fields: Object.fromEntries((row.changes || []).map(c => [c.field, c.new])) });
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
      setState({ importLoading: false, preview: null, previewSelected: {} });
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
        <div class="modal" style="max-width:760px;width:95vw;">
          <div class="modal-content">
            <div class="modal-header">
              <h2>${p.id ? 'Modifier le projet' : 'Nouveau projet'}</h2>
              <button class="btn-icon" id="project-form-close" title="Fermer" type="button">×</button>
            </div>
            <form id="project-form">
              <div class="modal-body">
                <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;">
                  <label class="form-group"><span>Project No.</span><input class="form-control" name="reference" value="${escapeHtml(p.reference || '')}"></label>
                  <label class="form-group"><span>Project *</span><input class="form-control" name="name" required value="${escapeHtml(p.name || '')}"></label>
                  <label class="form-group"><span>Geo Name</span><input class="form-control" name="location_country" value="${escapeHtml(p.location_country || '')}"></label>
                  <label class="form-group"><span>Location Number</span><input class="form-control" name="location_number" value="${escapeHtml(p.location_number || '')}"></label>
                  <label class="form-group" style="grid-column:1/-1;"><span>Project Category Local Description</span><input class="form-control" name="project_category" value="${escapeHtml(p.project_category || '')}"></label>
                  <label class="form-group"><span>Building Area</span><input class="form-control" name="building_area_m2" type="number" step="0.01" value="${p.building_area_m2 ?? ''}"></label>
                  <label class="form-group"><span>Property Area</span><input class="form-control" name="land_area_m2" type="number" step="0.01" value="${p.land_area_m2 ?? ''}"></label>
                  <label class="form-group"><span>Seats</span><input class="form-control" name="seats_count" type="number" step="1" value="${p.seats_count ?? ''}"></label>
                  <label class="form-group"><span>Project Status</span>
                    <select class="form-control" name="status">
                      <option value="active" ${String(p.status||'active')==='active'?'selected':''}>Active</option>
                      <option value="archived" ${String(p.status||'')==='archived'?'selected':''}>Closed / Archived</option>
                    </select>
                  </label>
                </div>
                <input type="hidden" name="typology" value="${escapeHtml(p.typology || 'SALLE_DE_CULTE')}">
              </div>
              <div class="modal-footer">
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
    const selectedCount = rows.filter(r => state.previewSelected[previewKey(r)]).length;

    const renderRowChanges = (row) => `
      <div style="font-size:12px;margin-top:6px;display:grid;gap:4px;">
        ${(row.changes || []).map(c => `
          <div><span class="text-muted">${escapeHtml(c.label)}:</span> ${fmtVal(c.old)} <span style="opacity:.7">→</span> <strong>${fmtVal(c.new)}</strong></div>
        `).join('')}
      </div>`;

    const renderItem = (row) => {
      const key = previewKey(row);
      const checked = !!state.previewSelected[key];
      const label = row.action === 'create'
        ? `Créer <strong>${escapeHtml(row.data?.name || '-')}</strong> <span class="text-muted">(N° ${escapeHtml(row.data?.reference || '-')})</span>`
        : `Mettre à jour <strong>${escapeHtml(row.existing_name || row.data?.name || '-')}</strong> <span class="text-muted">(N° ${escapeHtml(row.data?.reference || '-')}, id ${row.existing_id})</span>`;
      return `
        <label style="display:block;padding:10px 0;border-bottom:1px solid var(--color-border-light,#e5e7eb);cursor:pointer;">
          <div style="display:flex;gap:10px;align-items:flex-start;">
            <input type="checkbox" data-preview-key="${escapeHtml(key)}" ${checked ? 'checked' : ''} style="margin-top:4px;">
            <div style="flex:1;">
              <div>${label} ${row.duplicate_in_file ? '<span class="badge badge-warning" style="margin-left:6px;">Doublon fichier</span>' : ''}</div>
              ${row.action === 'update' ? renderRowChanges(row) : `<div style="font-size:12px;margin-top:6px;" class="text-muted">${escapeHtml(row.data?.project_category || '-')} · ${escapeHtml(row.data?.location_country || '-')} · Loc ${escapeHtml(row.data?.location_number || '-')}</div>`}
            </div>
          </div>
        </label>`;
    };

    return `
      <div class="modal-overlay" id="import-preview-modal">
        <div class="modal" style="max-width:980px;width:96vw;">
          <div class="modal-content">
            <div class="modal-header">
              <h2>Vérification import projets</h2>
              <button class="btn-icon" id="import-preview-close" title="Fermer" type="button">×</button>
            </div>
            <div class="modal-body" style="max-height:70vh;overflow:auto;">
              <p class="text-muted" style="margin-top:0;">Fichier: <strong>${escapeHtml(p.source_file || '-')}</strong> · ${p.total_rows || 0} ligne(s) lue(s)</p>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
                <span class="badge badge-success">Nouveaux: ${p.summary?.create || 0}</span>
                <span class="badge badge-warning">Modifiés: ${p.summary?.update || 0}</span>
                <span class="badge badge-secondary">Inchangés: ${p.summary?.unchanged || 0}</span>
                <span class="badge badge-secondary">Doublons fichier: ${p.summary?.duplicates_in_file || 0}</span>
              </div>
              <p class="text-muted" style="margin-top:0;">Coche les lignes à appliquer. Pour les projets existants modifiés, chaque ligne cochée applique les changements affichés.</p>

              ${creates.length ? `
                <div style="margin:16px 0 8px;display:flex;justify-content:space-between;align-items:center;gap:8px;">
                  <h3 style="margin:0;font-size:15px;">Nouveaux projets (${creates.length})</h3>
                  <div style="display:flex;gap:8px;">
                    <button type="button" class="btn btn-sm btn-secondary" id="preview-select-all-create">Tout cocher</button>
                    <button type="button" class="btn btn-sm btn-secondary" id="preview-select-none-create">Tout décocher</button>
                  </div>
                </div>
                <div style="border:1px solid var(--color-border-light,#e5e7eb);border-radius:8px;padding:0 12px;">
                  ${creates.map(renderItem).join('')}
                </div>
              ` : ''}

              ${updates.length ? `
                <div style="margin:16px 0 8px;display:flex;justify-content:space-between;align-items:center;gap:8px;">
                  <h3 style="margin:0;font-size:15px;">Projets existants modifiés (${updates.length})</h3>
                  <div style="display:flex;gap:8px;">
                    <button type="button" class="btn btn-sm btn-secondary" id="preview-select-all-update">Tout cocher</button>
                    <button type="button" class="btn btn-sm btn-secondary" id="preview-select-none-update">Tout décocher</button>
                  </div>
                </div>
                <div style="border:1px solid var(--color-border-light,#e5e7eb);border-radius:8px;padding:0 12px;">
                  ${updates.map(renderItem).join('')}
                </div>
              ` : ''}

              ${!creates.length && !updates.length ? '<div class="empty-state">Aucune création ni modification détectée. Tout est déjà à jour.</div>' : ''}
            </div>
            <div class="modal-footer" style="display:flex;gap:8px;justify-content:space-between;align-items:center;flex-wrap:wrap;">
              <span class="text-muted">${selectedCount} action(s) sélectionnée(s)</span>
              <div style="display:flex;gap:8px;">
                <button type="button" class="btn btn-secondary" id="import-preview-cancel">Annuler</button>
                <button type="button" class="btn btn-primary" id="import-preview-apply" ${state.importLoading ? 'disabled' : ''}>${state.importLoading ? 'Application...' : 'Appliquer les modifications'}</button>
              </div>
            </div>
          </div>
        </div>
      </div>`;
  }

  function renderTable() {
    const rows = filtered();
    if (state.loading) return '<div class="loading">Chargement...</div>';
    if (state.error) return `<div class="alert alert-danger">${escapeHtml(state.error)}</div>`;
    if (!rows.length) return '<div class="empty-state">Aucun projet. Utilisez “Actualiser” pour importer le fichier Excel.</div>';
    return `
      <div class="table-responsive">
        <table class="table">
          <thead>
            <tr>
              <th>Project No.</th>
              <th>Project</th>
              <th>Geo Name</th>
              <th>Location Number</th>
              <th>Project Category Local Description</th>
              <th>Building Area</th>
              <th>Property Area</th>
              <th>Seats</th>
              <th>Project Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map(p => `
              <tr>
                <td>${escapeHtml(p.reference || '-')}</td>
                <td><a href="#/chiffrage/projects/${p.id}" class="link-primary">${escapeHtml(p.name || '-')}</a></td>
                <td>${escapeHtml(p.location_country || '-')}</td>
                <td>${escapeHtml(p.location_number || '-')}</td>
                <td>${escapeHtml(p.project_category || '-')}</td>
                <td>${fmtNum(p.building_area_m2)}</td>
                <td>${fmtNum(p.land_area_m2)}</td>
                <td>${fmtNum(p.seats_count)}</td>
                <td>${statusBadge(p.status)}</td>
                <td style="white-space:nowrap;display:flex;gap:6px;">
                  <a class="btn btn-sm btn-secondary" href="#/chiffrage/projects/${p.id}">Ouvrir</a>
                  <button class="btn btn-sm btn-outline" data-action="edit" data-id="${p.id}">Modifier</button>
                </td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
  }

  function render() {
    if (!container) return;
    const rows = filtered();
    container.innerHTML = `
      <div class="page-header" style="display:flex;justify-content:space-between;gap:16px;align-items:flex-start;flex-wrap:wrap;">
        <div>
          <h1>Chiffrage — Projets</h1>
          <p class="text-muted">Liste des projets (source: PT - Liste des projets). ${state.total} projet(s) en base.</p>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <input type="file" id="projects-import-file" accept=".xlsx,.xlsm,.xls" style="display:none">
          <button class="btn btn-secondary" id="projects-refresh-import" ${state.importLoading ? 'disabled' : ''}>${state.importLoading ? 'Analyse...' : 'Actualiser (import Excel)'}</button>
          <button class="btn btn-primary" id="projects-create">Nouveau projet</button>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
          <input class="form-control" id="projects-search" type="search" placeholder="Rechercher (n°, nom, pays, location, catégorie, statut...)" value="${escapeHtml(state.search)}" style="min-width:320px;flex:1;">
          <span class="text-muted">${rows.length} affiché(s)</span>
        </div>
      </div>

      <div class="card">
        ${renderTable()}
      </div>

      ${renderForm()}
      ${renderPreviewModal()}
    `;

    bind();
  }

  function bind() {
    container.querySelector('#projects-create')?.addEventListener('click', () => openForm(null));
    container.querySelector('#projects-refresh-import')?.addEventListener('click', () => {
      container.querySelector('#projects-import-file')?.click();
    });
    container.querySelector('#projects-import-file')?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      e.target.value = '';
      if (file) await handleImport(file);
    });

    const search = container.querySelector('#projects-search');
    search?.addEventListener('input', (e) => {
      state.search = e.target.value;
      render();
      const s = container.querySelector('#projects-search');
      if (s) { s.focus(); s.selectionStart = s.selectionEnd = s.value.length; }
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

    // Preview modal
    container.querySelector('#import-preview-close')?.addEventListener('click', closePreview);
    container.querySelector('#import-preview-cancel')?.addEventListener('click', closePreview);
    container.querySelector('#import-preview-modal')?.addEventListener('click', (e) => {
      if (e.target.id === 'import-preview-modal') closePreview();
    });
    container.querySelector('#import-preview-apply')?.addEventListener('click', applyPreview);

    const toggleGroup = (action, value) => {
      const next = { ...state.previewSelected };
      for (const row of (state.preview?.rows || [])) {
        if (row.action === action) next[previewKey(row)] = value;
      }
      state.previewSelected = next;
      render();
    };
    container.querySelector('#preview-select-all-create')?.addEventListener('click', () => toggleGroup('create', true));
    container.querySelector('#preview-select-none-create')?.addEventListener('click', () => toggleGroup('create', false));
    container.querySelector('#preview-select-all-update')?.addEventListener('click', () => toggleGroup('update', true));
    container.querySelector('#preview-select-none-update')?.addEventListener('click', () => toggleGroup('update', false));

    container.querySelectorAll('[data-preview-key]').forEach(cb => {
      cb.addEventListener('change', () => {
        state.previewSelected = { ...state.previewSelected, [cb.getAttribute('data-preview-key')]: cb.checked };
        // update just the footer count cheaply by rerender
        render();
      });
    });
  }

  return {
    async render() {
      container = document.createElement('div');
      container.className = 'page chiffrage-projects-page';
      render();
      await load();
      return container;
    },
    unmount() { container = null; }
  };
}
