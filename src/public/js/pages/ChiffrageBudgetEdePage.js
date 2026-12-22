import { chiffrageApi } from '../services/chiffrageApi.js';
import { toast } from '../components/Toast.js';
import { formatSerieLabel, formatSubLabel, getGroupingInfo, normalizeDimCode } from '../utils/chiffrageGrouping.js';

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function fmtNum(v) {
  if (v === null || v === undefined || v === '') return '-';
  const n = Number(v);
  if (Number.isNaN(n)) return String(v);
  return n.toLocaleString('fr-FR', { maximumFractionDigits: 2 });
}

export function createChiffrageBudgetEdePage({ embedded = false, getCommonFilters = null } = {}) {
  let container = null;
  let state = {
    loading: false,
    error: null,
    items: [],
    total: 0,
    page: 1,
    pageSize: 10,
    projectPage: 1,
    projectPageSize: 20,
    projectItems: [],
    projectTotal: 0,
    projectLines: {},
    projectLinesLoading: {},
    sortBy: 'project_no',
    sortOrder: 'asc',
    grouped: true,
    expanded: {},
    filters: { project_no: '', project_name: '', project_dim_code: '', q: '' },
    importLoading: false,
    preview: null,
    importFile: null,
    projects: [],
    selectedProjectId: '',
    showProjectPicker: false,
    projectsLoading: false,
    projectsLoadError: null,
    projectPickerSearch: '',
  };

  function setState(p) { state = { ...state, ...p }; render(); }

  const COLUMNS = [
    { key: 'project_no', label: 'N° de Projet', width: '8%' },
    { key: 'project_name', label: 'Nom du Projet', width: '14%' },
    { key: 'project_dim_code', label: 'Code', width: '9%', render: (r) => `<code>${escapeHtml(r.project_dim_code || '-')}</code>` },
    { key: 'project_dimension_name', label: 'Dimensions', width: '14%' },
    { key: 'item_description', label: 'Description', width: '27%' },
    { key: 'quantity', label: 'Quantité', num: true, width: '7%', render: (r) => fmtNum(r.quantity) },
    { key: 'base_uom_code', label: 'Unité', width: '5%' },
    { key: 'unit_price', label: 'Prix Unitaire', num: true, width: '8%', render: (r) => fmtNum(r.unit_price) },
    { key: 'material_total', label: 'Prix Total', num: true, width: '8%', render: (r) => fmtNum(r.material_total) },
  ];

  function sortRows(rows) {
    const key = state.sortBy || COLUMNS[0].key;
    const dir = state.sortOrder === 'desc' ? -1 : 1;
    const col = COLUMNS.find(c => c.key === key);
    return [...(rows || [])].sort((a,b) => {
      let av = a?.[key], bv = b?.[key];
      if (col?.num) {
        av = (av === null || av === undefined || av === '') ? Number.NEGATIVE_INFINITY : Number(av);
        bv = (bv === null || bv === undefined || bv === '') ? Number.NEGATIVE_INFINITY : Number(bv);
        if (Number.isNaN(av)) av = Number.NEGATIVE_INFINITY;
        if (Number.isNaN(bv)) bv = Number.NEGATIVE_INFINITY;
        return (av - bv) * dir;
      }
      if (col?.date) {
        av = av ? new Date(av).getTime() : Number.NEGATIVE_INFINITY;
        bv = bv ? new Date(bv).getTime() : Number.NEGATIVE_INFINITY;
        if (Number.isNaN(av)) av = Number.NEGATIVE_INFINITY;
        if (Number.isNaN(bv)) bv = Number.NEGATIVE_INFINITY;
        return (av - bv) * dir;
      }
      av = String(av ?? '').toLowerCase();
      bv = String(bv ?? '').toLowerCase();
      return av.localeCompare(bv, 'fr', { numeric: true, sensitivity: 'base' }) * dir;
    });
  }

  function sortIcon(key) {
    if (state.sortBy !== key) {
      return '<svg class="sort-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:middle;opacity:.45;"><polyline points="7 15 12 20 17 15"></polyline><polyline points="7 9 12 4 17 9"></polyline></svg>';
    }
    const points = state.sortOrder === 'asc' ? '18 15 12 9 6 15' : '6 9 12 15 18 9';
    return `<svg class="sort-icon sort-icon--active" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align:middle;"><polyline points="${points}"></polyline></svg>`;
  }

  function groupKeyProject(r) { return `p::${r.project_no || '(sans projet)'}`; }
  function groupKeySerie(r) { const code = String(r.project_dim_code || '').trim(); const serie = code.match(/^(\d{2})/)?.[1] || code.slice(0,2) || '(sans série)'; return `${groupKeyProject(r)}::s::${serie}`; }
  function groupKeyCode(r) { return `${groupKeySerie(r)}::c::${r.project_dim_code || '(sans code)'}`; }
  function isExpanded(key) { return !!state.expanded[key]; }
  let _allExpandableKeys = [];
  let _focusKey = null;
  function toggleExpanded(key) { _focusKey = key; state.expanded = { ...state.expanded, [key]: !state.expanded[key] }; }
  function toggleAllExpanded() {
    const allOpen = _allExpandableKeys.length > 0 && _allExpandableKeys.every(k => !!state.expanded[k]);
    if (allOpen) { state.expanded = {}; }
    else { const next = { ...state.expanded }; _allExpandableKeys.forEach(k => { next[k] = true; }); state.expanded = next; }
    render();
  }

  function sumRows(rows, field) {
    return rows.reduce((acc, r) => acc + (Number(r?.[field]) || 0), 0);
  }
  function fmtGroupMoney(v) {
    const n = Number(v || 0);
    return n.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }


  function serieLabel(serie, rows) {
    const fromCode = rows && rows[0] ? (rows[0].project_dim_code || '') : '';
    return formatSerieLabel(String(serie || '').trim() || fromCode);
  }
  function getProjectGroups(rows) {
    const byProject = new Map();
    for (const r of rows) {
      const pKey = groupKeyProject(r);
      if (!byProject.has(pKey)) byProject.set(pKey, { key: pKey, project_no: r.project_no || '(sans projet)', project_name: r.project_name || '', rows: [] });
      byProject.get(pKey).rows.push(r);
    }
    return Array.from(byProject.values());
  }

  function renderGroupedRowsFromProjects() {
    const projects = Array.isArray(state.projectItems) ? state.projectItems : [];
    const out = [];
    for (const proj of projects) {
      const key = `p::${proj.project_no || '(sans projet)'}`;
      const pOpen = isExpanded(key);
      const lines = state.projectLines[String(proj.project_no || '')] || null;
      const loadingLines = !!state.projectLinesLoading[String(proj.project_no || '')];
      out.push(`
        <tr class="group-row group-row-project" data-toggle-key="${escapeHtml(key)}" data-project-no="${escapeHtml(proj.project_no || '')}" style="cursor:pointer;background:var(--color-bg-secondary,#f8fafc);font-weight:700;">
          <td colspan="8">
            <span style="display:inline-flex;align-items:center;gap:8px;">
              <span aria-hidden="true">${pOpen ? '\u25BE' : '\u25B8'}</span>
              <span>${escapeHtml(proj.project_no || '(sans projet)')}${proj.project_name ? ` — ${escapeHtml(proj.project_name)}` : ''}</span>
              <span class="text-muted" style="font-weight:500;">(${Number(proj.lines_count || 0)} ligne(s))</span>
              ${loadingLines ? '<span class="text-muted" style="font-weight:400;">Chargement...</span>' : ''}
            </span>
          </td>
          <td style="white-space:nowrap;text-align:right;">${fmtGroupMoney(proj.material_total || 0)}</td>
        </tr>`);
      if (!pOpen) continue;
      if (!lines) {
        if (!loadingLines) setTimeout(() => loadProjectLines(proj.project_no), 0);
        out.push(`<tr><td colspan="9" class="text-muted" style="padding-left:28px;">Chargement des lignes...</td></tr>`);
        continue;
      }
      const bySerie = new Map();
      for (const r of lines) {
        const sKey = groupKeySerie(r);
        const code = String(r.project_dim_code || '').trim();
        const serie = code.match(/^(\d{2})/)?.[1] || code.slice(0,2) || '(sans série)';
        if (!bySerie.has(sKey)) bySerie.set(sKey, { key: sKey, serie, rows: [] });
        bySerie.get(sKey).rows.push(r);
      }
      for (const serie of Array.from(bySerie.values()).sort((a,b)=>String(a.serie||'').localeCompare(String(b.serie||''), 'fr', {numeric:true, sensitivity:'base'}))) {
        const sOpen = isExpanded(serie.key);
        _allExpandableKeys.push(serie.key);
        out.push(`
          <tr class="group-row group-row-serie" data-toggle-key="${escapeHtml(serie.key)}" style="cursor:pointer;background:var(--color-bg-tertiary,#f3f4f6);font-weight:600;">
            <td colspan="8" style="padding-left:28px;">
              <span style="display:inline-flex;align-items:center;gap:8px;">
                <span aria-hidden="true">${sOpen ? '\u25BE' : '\u25B8'}</span>
                <span>${escapeHtml(serieLabel(serie.serie, serie.rows))}</span>
                <span class="text-muted" style="font-weight:500;">(${serie.rows.length} ligne(s))</span>
              </span>
            </td>
            <td style="white-space:nowrap;text-align:right;">${fmtGroupMoney(sumRows(serie.rows, 'material_total'))}</td>
          </tr>`);
        if (!sOpen) continue;

        // Sous-groupe (S1/A/B/...)
        const bySub = new Map();
        for (const r of serie.rows) {
          const gi = getGroupingInfo(r.project_dim_code || '');
          const subCode = gi.subCode || '(sans-sous-groupe)';
          const subLabel = (gi.subShort || gi.subCode?.replace(/^\d{2}/,'') || '') ? `${(gi.subShort || gi.subCode.replace(/^\d{2}/,''))} - ${gi.subLabel || ''}` : '(Sans sous-groupe)';
          const key = `${serie.key}::sub::${subCode}`;
          if (!bySub.has(key)) bySub.set(key, { key, subCode, subLabel, rows: [] });
          bySub.get(key).rows.push(r);
        }
        const subValues = Array.from(bySub.values()).sort((a,b)=>String(a.subCode||'').localeCompare(String(b.subCode||''), 'fr', {numeric:true,sensitivity:'base'}));
        const showSubLevel = !(subValues.length === 1 && (subValues[0].subCode === '(sans-sous-groupe)' || !subValues[0].subCode));

        const renderCodeGroups = (rows, padLeft) => {
          const byCode = new Map();
          for (const r of rows) {
            const cKey = groupKeyCode(r);
            if (!byCode.has(cKey)) byCode.set(cKey, { key: cKey, code: r.project_dim_code || '(sans code)', name: r.project_dimension_name || '', rows: [] });
            byCode.get(cKey).rows.push(r);
          }
          for (const code of Array.from(byCode.values()).sort((a,b)=>String(a.code||'').localeCompare(String(b.code||''), 'fr', {numeric:true, sensitivity:'base'}))) {
            const cOpen = isExpanded(code.key);
            _allExpandableKeys.push(code.key);
            _allExpandableKeys.push(code.key);
            _allExpandableKeys.push(code.key);
            out.push(`
            <tr class="group-row group-row-code" data-toggle-key="${escapeHtml(code.key)}" style="cursor:pointer;font-weight:600;">
              <td colspan="8" style="padding-left:${padLeft}px;">
                <span style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">
                  <span aria-hidden="true">${cOpen ? '\u25BE' : '\u25B8'}</span>
                  <code>${escapeHtml(code.code)}</code>
                  <span>${escapeHtml(code.name || getGroupingInfo(code.code).label || '')}</span>
                  <span class="text-muted" style="font-weight:500;">(${code.rows.length} ligne(s))</span>
                </span>
              </td>
              <td style="white-space:nowrap;text-align:right;">${fmtGroupMoney(sumRows(code.rows, 'material_total'))}</td>
            </tr>`);
            if (!cOpen) continue;
            for (const r of code.rows) {
              out.push(`
              <tr class="group-row-detail">
                <td style="padding-left:${padLeft + 20}px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml(r.project_no || '')}">${escapeHtml(r.project_no || '-')}</td>
                <td style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml(r.project_name || '')}">${escapeHtml(r.project_name || '-')}</td>
                <td style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"><code>${escapeHtml(r.project_dim_code || '-')}</code></td>
                <td style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml(r.project_dimension_name || '')}">${escapeHtml(r.project_dimension_name || '-')}</td>
                <td style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml(r.item_description || '')}">${escapeHtml(r.item_description || '-')}</td>
                <td style="white-space:nowrap;">${fmtNum(r.quantity)}</td>
                <td style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(r.base_uom_code || '-')}</td>
                <td style="white-space:nowrap;">${fmtNum(r.unit_price)}</td>
                <td style="white-space:nowrap;text-align:right;font-weight:700;">${fmtGroupMoney(r.material_total)}</td>
              </tr>`);
            }
          }
        };

        if (!showSubLevel) {
          renderCodeGroups(serie.rows, 48);
        } else {
          for (const sub of subValues) {
            const subOpen = isExpanded(sub.key);
        _allExpandableKeys.push(sub.key);
            out.push(`
          <tr class="group-row group-row-sub" data-toggle-key="${escapeHtml(sub.key)}" style="cursor:pointer;background:var(--color-bg-tertiary,#f6f7f9);font-weight:600;">
            <td colspan="8" style="padding-left:44px;">
              <span style="display:inline-flex;align-items:center;gap:8px;">
                <span aria-hidden="true">${subOpen ? '\u25BE' : '\u25B8'}</span>
                <span>${escapeHtml(sub.subLabel)}</span>
                <span class="text-muted" style="font-weight:500;">(${sub.rows.length} ligne(s))</span>
              </span>
            </td>
            <td style="white-space:nowrap;text-align:right;">${fmtGroupMoney(sumRows(sub.rows, 'material_total'))}</td>
          </tr>`);
            if (!subOpen) continue;
            renderCodeGroups(sub.rows, 64);
          }
        }
      }
    }

    return out.join('');
  }

  async function load() {
    setState({ loading: true, error: null });
    try {
      const common = {
        q: ((getCommonFilters && getCommonFilters().q) || state.filters.q) || undefined,
        project_no: ((getCommonFilters && getCommonFilters().project_no) || state.filters.project_no) || undefined,
        project_name: state.filters.project_name || undefined,
        project_dim_code: state.filters.project_dim_code || undefined,
      };
      if (!state.grouped) {
        const res = await chiffrageApi.listBudgetEdeDetails({ page: state.page, page_size: state.pageSize, ...common });
        const items = Array.isArray(res?.items) ? res.items : [];
        const total = typeof res?.total === 'number' ? res.total : items.length;
        setState({ loading: false, items, total });
      } else {
        const res = await chiffrageApi.listBudgetEdeDetailProjects({ page: state.projectPage, page_size: state.projectPageSize, ...common });
        const projectItems = Array.isArray(res?.items) ? res.items : [];
        const projectTotal = typeof res?.total === 'number' ? res.total : projectItems.length;
        setState({ loading: false, projectItems, projectTotal, items: [], total: projectTotal });
      }
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur de chargement du budget EDE' });
    }
  }

  async function loadProjectLines(projectNo) {
    const key = String(projectNo || '');
    if (!key || state.projectLines[key] || state.projectLinesLoading[key]) return;
    state.projectLinesLoading = { ...state.projectLinesLoading, [key]: true };
    render();
    try {
      const common = {
        q: ((getCommonFilters && getCommonFilters().q) || state.filters.q) || undefined,
        project_no: key,
        project_name: state.filters.project_name || undefined,
        project_dim_code: state.filters.project_dim_code || undefined,
      };
      let page = 1;
      const pageSize = 500;
      let all = [];
      let total = 0;
      while (true) {
        const res = await chiffrageApi.listBudgetEdeDetails({ page, page_size: pageSize, ...common });
        const items = Array.isArray(res?.items) ? res.items : [];
        total = typeof res?.total === 'number' ? res.total : total;
        all = all.concat(items);
        if (!items.length || all.length >= total || items.length < pageSize) break;
        page += 1;
        if (page > 50) break;
      }
      state.projectLines = { ...state.projectLines, [key]: all };
    } catch (e) {
      toast.error(e?.message || 'Erreur de chargement du projet');
    } finally {
      state.projectLinesLoading = { ...state.projectLinesLoading, [key]: false };
      render();
    }
  }

  async function loadProjectsForPicker() {
    state.projectsLoading = true;
    state.projectsLoadError = null;
    try {
      const all = [];
      let page = 1;
      const pageSize = 200;
      while (true) {
        const res = await chiffrageApi.listProjects({ page, page_size: pageSize });
        const items = Array.isArray(res?.items) ? res.items : (Array.isArray(res) ? res : []);
        all.push(...items);
        const total = typeof res?.total === 'number' ? res.total : all.length;
        if (!items.length || all.length >= total) break;
        page += 1;
        if (page > 20) break; // safety
      }
      state.projects = all;
      state.projectsLoadError = null;
    } catch (e) {
      console.error('[BudgetEDE] load projects error', e);
      state.projects = [];
      state.projectsLoadError = e?.message || 'Erreur de chargement des projets';
    } finally {
      state.projectsLoading = false;
    }
  }

  function closePreview() {
    state.preview = null;
    state.importFile = null;
    state.importLoading = false;
    render();
  }

  function closePicker() {
    state.showProjectPicker = false;
    state.importLoading = false;
    render();
  }

  function getProjectNoOptions() {
    const set = new Set();
    (state.items || []).forEach(r => { const v = (r.project_no || '').toString().trim(); if (v) set.add(v); });
    return Array.from(set).sort((a,b) => a.localeCompare(b, 'fr', {numeric:true}));
  }
  function getDimCodeOptions() {
    const set = new Set();
    (state.items || []).forEach(r => { const v = (r.project_dim_code || '').toString().trim(); if (v) set.add(v); });
    return Array.from(set).sort((a,b) => a.localeCompare(b, 'fr', {numeric:true}));
  }

  function renderProjectPickerModal() {
    if (!state.showProjectPicker) return '';
    const q = String(state.projectPickerSearch || '').trim().toLowerCase();
    const projects = (state.projects || []).filter(p => {
      if (!q) return true;
      const hay = `${p.reference || ''} ${p.name || ''}`.toLowerCase();
      return hay.includes(q);
    });
    const projectOptions = projects.slice(0, 500);
    return `
      <div class="modal-overlay" id="ede-import-picker-modal">
        <div class="modal open" style="max-width:760px;width:96vw;">
          <div class="modal-content">
            <div class="modal-header">
              <h2>Import Budget EDE</h2>
              <button type="button" class="modal-close" id="ede-import-picker-close" aria-label="Fermer">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <div class="modal-body">
              <p class="text-muted" style="margin-top:0;">Sélectionnez le projet existant auquel rattacher les lignes importées, puis choisissez le fichier Excel (onglet "Budget Details"). Seules les lignes avec une quantité seront importées.</p>
              <div class="form-group" style="margin-bottom:12px;">
                <label for="ede-project-search"><strong>Projet *</strong></label>
                <input id="ede-project-search" type="search" class="form-input" placeholder="Rechercher un projet (n° ou nom)..." value="${escapeHtml(state.projectPickerSearch || '')}" style="margin-bottom:8px;">
                <select id="ede-project-select" class="form-input" size="8" style="min-height:180px;">
                  ${state.projectsLoading ? `<option value="">Chargement des projets...</option>` : ''}
                  ${!state.projectsLoading && state.projectsLoadError ? `<option value="">Erreur: ${escapeHtml(state.projectsLoadError)}</option>` : ''}
                  ${!state.projectsLoading && !state.projectsLoadError && !projectOptions.length ? `<option value="">Aucun projet trouvé</option>` : ''}
                  ${!state.projectsLoading ? projectOptions.map(p => {
                    const label = `${p.reference || '-'} — ${p.name || '-'}`;
                    return `<option value="${p.id}" ${String(state.selectedProjectId) === String(p.id) ? 'selected' : ''}>${escapeHtml(label)}</option>`;
                  }).join('') : ''}
                </select>
                <div class="text-muted" style="margin-top:6px;font-size:12px;">${state.projectsLoading ? 'Chargement...' : `${projectOptions.length} projet(s) affiché(s)${(state.projects||[]).length > projectOptions.length ? ` (filtrés sur ${(state.projects||[]).length})` : ''}`}</div>
              </div>
              <div class="form-group">
                <label for="ede-import-file"><strong>Fichier Excel *</strong></label>
                <button class="btn btn-secondary" id="ede-filters-reset">Réinitialiser</button>
          <input type="file" id="ede-import-file" class="form-input" accept=".xlsx,.xlsm,.xls">
                <div class="text-muted" style="margin-top:6px;font-size:12px;">Colonnes attendues : Description de l'article, Quantité, UdM base, Coût unitaire, Total avec inflation, Proj. Dimension...</div>
              </div>
            </div>
            <div class="form-actions" style="justify-content:flex-end;gap:8px;flex-wrap:wrap;">
              <button type="button" class="btn btn-secondary" id="ede-import-picker-cancel">Annuler</button>
              <button type="button" class="btn btn-primary" id="ede-import-analyze" ${state.importLoading || state.projectsLoading ? 'disabled' : ''}>${state.importLoading ? 'Analyse...' : 'Analyser'}</button>
            </div>
          </div>
        </div>
      </div>`;
  }

  function renderPreviewModal() {
    if (!state.preview) return '';
    const p = state.preview;
    const s = p.summary || {};
    const sample = p.sample_new || [];
    const proj = p.project || {};
    return `
      <div class="modal-overlay" id="ede-import-preview-modal">
        <div class="modal open" style="max-width:980px;width:96vw;">
          <div class="modal-content">
            <div class="modal-header">
              <h2>Vérification import Budget EDE</h2>
              <button type="button" class="modal-close" id="ede-import-preview-close" aria-label="Fermer">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <div class="modal-body" style="max-height:72vh;overflow:auto;">
              <p class="text-muted" style="margin-top:0;">Projet: <strong>${escapeHtml(proj.reference || '-')} ? ${escapeHtml(proj.name || '-')}</strong><br>Fichier: <strong>${escapeHtml(p.source_file || state.importFile?.name || '-')}</strong> ?? ${p.total_rows || 0} ligne(s) avec quantité</p>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
                <span class="badge badge-success">Nouvelles lignes: ${s.to_create || 0}</span>
                <span class="badge badge-secondary">Déjà existantes : ${s.existing || 0}</span>
                <span class="badge badge-warning">Doublons fichier ignorés : ${s.duplicates_in_file || 0}</span>
                <span class="badge badge-secondary">Erreurs lecture : ${s.parse_errors || 0}</span>
              </div>
              <div class="alert alert-info" style="margin-bottom:12px;">Seules les lignes avec une quantité sont prises en compte. Les doublons déjà existants ne seront pas recréés.</div>
              ${(p.errors || []).length ? `
                <div class="alert alert-warning" style="margin-bottom:12px;">
                  <strong>Erreurs de lecture (aperçu) :</strong>
                  <div style="margin-top:6px;font-size:12px;">${(p.errors || []).slice(0, 10).map(e => `<div>${escapeHtml(e)}</div>`).join('')}</div>
                </div>` : ''}
              ${sample.length ? `
                <h3 style="margin:16px 0 8px;font-size:15px;">Aper??u des lignes ?? ajouter (${Math.min(sample.length, 20)} / ${s.to_create || 0})</h3>
                <div class="table-responsive">
                  <table class="table">
                    <thead style="position:sticky;top:0;background:var(--color-bg-secondary,#f8fafc);z-index:2;"><tr>
                      <th>Project No.</th><th>Project Name</th><th>Dim. Code</th><th>Item Description</th><th>Qty</th><th>UOM</th><th>Unit Price</th><th>Total</th>
                    </tr></thead>
                    <tbody>
                      ${sample.map(r => `
                        <tr>
                          <td>${escapeHtml(r.project_no || '-')}</td>
                          <td>${escapeHtml(r.project_name || '-')}</td>
                          <td>${escapeHtml(r.project_dim_code || '-')}</td>
                          <td>${escapeHtml(r.item_description || '-')}</td>
                          <td>${fmtNum(r.quantity)}</td>
                          <td>${escapeHtml(r.base_uom_code || '-')}</td>
                          <td>${fmtNum(r.unit_price)}</td>
                          <td>${fmtNum(r.material_total)}</td>
                        </tr>`).join('')}
                    </tbody>
                  </table>
                </div>` : '<div class="empty-state" style="padding:24px 0;">Aucune nouvelle ligne ?? ajouter.</div>'}
            </div>
            <div class="form-actions" style="justify-content:space-between;flex-wrap:wrap;">
              <span class="text-muted">${s.to_create || 0} ligne(s) ?? ajouter</span>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button type="button" class="btn btn-secondary" id="ede-import-preview-cancel">Annuler</button>
                <button type="button" class="btn btn-primary" id="ede-import-preview-apply" ${state.importLoading || !(s.to_create || 0) ? 'disabled' : ''}>${state.importLoading ? 'Import en cours...' : 'Ajouter les lignes manquantes'}</button>
              </div>
            </div>
          </div>
        </div>
      </div>`;
  }

  function renderTable() {
    if (state.loading) return '<div class="empty-state">Chargement...</div>';
    if (state.error) return `<div class="alert alert-danger">${escapeHtml(state.error)}</div>`;

    if (state.grouped) {
      const projects = Array.isArray(state.projectItems) ? state.projectItems : [];
      if (!projects.length) return '<div class="empty-state">Aucun projet à afficher. Utilisez « Actualiser » ou réinitialisez les filtres.</div>';
      const body = renderGroupedRowsFromProjects();
      return `
        <div style="display:flex;gap:8px;align-items:center;margin:0 0 8px 0;flex-wrap:wrap;">
          <span class="text-muted" style="font-size:12px;">Affichage :</span>
          <button type="button" class="btn btn-sm btn-primary" id="ede-group-toggle">Groupé par projet</button>
          <button class="btn btn-secondary btn-sm" id="ede-toggle-all">${(_allExpandableKeys.length>0 && _allExpandableKeys.every(k=>!!state.expanded[k])) ? 'Tout replier' : 'Tout d?plier'}</button>
          <span class="text-muted" style="font-size:12px;">${state.projectTotal} projet(s)</span>
        </div>
        <div class="table-wrapper" style="max-height:calc(100vh - 320px);overflow:auto;width:100%;border:1px solid var(--color-border,#e5e7eb);border-radius:8px;background:var(--color-bg-primary,#fff);">
          <table class="users-table" style="width:100%;table-layout:fixed;min-width:0;">
            <colgroup>${COLUMNS.map(c => `<col style="width:${c.width || 'auto'};">`).join('')}</colgroup>
            <thead>
              <tr>
                ${COLUMNS.map(c => `<th style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(c.label)}</th>`).join('')}
              </tr>
            </thead>
            <tbody>
              ${body}
            </tbody>
          </table>
        </div>`;
    }

    const rows = sortRows(state.items || []);
    if (!rows.length) return '<div class="empty-state">Aucune ligne affichée. Utilisez « Actualiser » pour importer le fichier Excel ou réinitialisez les filtres.</div>';
    const body = rows.map(r => `
              <tr>
                ${COLUMNS.map(c => `<td style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${escapeHtml(String(r[c.key] ?? ''))}">${c.render ? c.render(r) : escapeHtml(r[c.key] ?? '-')}</td>`).join('')}
              </tr>`).join('');
    return `
      <div style="display:flex;gap:8px;align-items:center;margin:0 0 8px 0;flex-wrap:wrap;">
        <span class="text-muted" style="font-size:12px;">Affichage :</span>
        <button type="button" class="btn btn-sm btn-secondary" id="ede-group-toggle">Liste plate</button>
      </div>
      <div class="table-wrapper" style="max-height:calc(100vh - 340px);overflow:auto;">
        <table class="users-table" style="width:100%;table-layout:fixed;min-width:0;">
          <colgroup>${COLUMNS.map(c => `<col style="width:${c.width || 'auto'};">`).join('')}</colgroup>
          <thead>
            <tr>
              ${COLUMNS.map(c => `<th data-sort-key="${c.key}" style="cursor:pointer;user-select:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(c.label)} ${sortIcon(c.key)}</th>`).join('')}
            </tr>
          </thead>
          <tbody>
            ${body}
          </tbody>
        </table>
      </div>`;
  }
  let _savedScrollTop = 0;
  let _savedScrollLeft = 0;
  function saveScroll() {
    const el = container?.querySelector('.table-wrapper');
    _savedScrollTop = el?.scrollTop || 0;
    _savedScrollLeft = el?.scrollLeft || 0;
  }
  function restoreScroll() {
    const el = container?.querySelector('.table-wrapper');
    if (el) { el.scrollTop = _savedScrollTop; el.scrollLeft = _savedScrollLeft; }
    if (_focusKey) {
      const row = container?.querySelector(`[data-toggle-key="${CSS.escape(_focusKey)}"]`);
      if (row) { row.scrollIntoView({ block: 'nearest' }); }
      _focusKey = null;
    }
  }
  function render() {
    if (!container) return;
    _allExpandableKeys = [];
    const _prevScrollEl = container.querySelector('.table-wrapper');
    const _prevScrollTop = _prevScrollEl?.scrollTop || 0;
    const _prevScrollLeft = _prevScrollEl?.scrollLeft || 0;
    const rows = state.items || [];
    const totalPages = Math.max(1, Math.ceil((state.total || 0) / state.pageSize));
    const projectNoOptions = getProjectNoOptions();
    const dimCodeOptions = getDimCodeOptions();
    container.innerHTML = `
      ${embedded ? '' : `
      <div class="page-header">
        <div class="page-header-left"><h1>Budget EDE</h1></div>
        <div class="page-header-right"><span class="page-info">${state.total} ligne(s)</span></div>
      </div>
      <div class="admin-tabs" role="tablist" aria-label="Navigation budget EDE">
        <button role="tab" class="admin-tab" aria-selected="true">Budget EDE</button>
      </div>
      `}

      <div class="users-toolbar" style="display:flex;flex-wrap:nowrap;gap:8px;align-items:center;overflow-x:auto;margin-bottom:16px;">
        <label class="sr-only" for="ede-filter-q">Rechercher</label>
        <input id="ede-filter-q" type="search" class="form-input" placeholder="Rechercher..." value="${escapeHtml(state.filters.q)}" style="width:180px;min-width:140px;flex:0 1 180px;">
        <select id="ede-filter-project_no" class="form-input" style="width:150px;min-width:120px;flex:0 0 150px;">
          <option value="">Tous les Project No.</option>
          ${projectNoOptions.map(v => `<option value="${escapeHtml(v)}" ${state.filters.project_no === v ? 'selected' : ''}>${escapeHtml(v)}</option>`).join('')}
        </select>
        <select id="ede-filter-project_dim_code" class="form-input" style="width:170px;min-width:140px;flex:0 0 170px;">
          <option value="">Tous les Dim. Code</option>
          ${dimCodeOptions.map(v => `<option value="${escapeHtml(v)}" ${state.filters.project_dim_code === v ? 'selected' : ''}>${escapeHtml(v)}</option>`).join('')}
        </select>
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:nowrap;flex:0 0 auto;">
          <button class="btn btn-primary" id="ede-refresh-import" ${state.importLoading ? 'disabled' : ''}>${state.importLoading ? 'Analyse...' : 'Actualiser'}</button>
        </div>
      </div>

      ${renderTable()}

      ${state.grouped ? (() => { const tp = Math.max(1, Math.ceil((state.projectTotal || 0) / state.projectPageSize)); return `
      <div class="users-pagination">
        <div class="pagination-info">Projets page <strong>${state.projectPage}</strong> sur <strong>${tp}</strong> (${state.projectTotal} projet(s))</div>
        <div class="pagination-controls">
          <button class="btn btn-sm btn-secondary" id="ede-project-prev" ${state.projectPage <= 1 ? 'disabled' : ''}>Précédent</button>
          <button class="btn btn-sm btn-secondary" id="ede-project-next" ${state.projectPage >= tp ? 'disabled' : ''}>Suivant</button>
        </div>
      </div>`; })() : `<div class="users-pagination">
        <div class="pagination-info">Page <strong>${state.page}</strong> sur <strong>${totalPages}</strong> (${state.total} total) — <strong>${rows.length}</strong> affichée(s)</div>
        <div class="pagination-controls">
          <button class="btn btn-sm btn-secondary" id="ede-prev" ${state.page <= 1 ? 'disabled' : ''}>Précédent</button>
          <button class="btn btn-sm btn-secondary" id="ede-next" ${state.page >= totalPages ? 'disabled' : ''}>Suivant</button>
        </div>
      </div>`}

      ${renderProjectPickerModal()}
      ${renderPreviewModal()}
    `;

    bind();
    const newScroll = container.querySelector('.table-wrapper');
    if (newScroll) { newScroll.scrollTop = _prevScrollTop; newScroll.scrollLeft = _prevScrollLeft; }
    if (_focusKey) {
      const row = container.querySelector(`[data-toggle-key="${CSS.escape(_focusKey)}"]`);
      if (row) { row.scrollIntoView({ block: 'nearest' }); }
      _focusKey = null;
    }
  }

  function bind() {
    container.querySelector('#ede-toggle-all')?.addEventListener('click', () => toggleAllExpanded());
    container.querySelector('#ede-group-toggle')?.addEventListener('click', async () => {
      state.grouped = !state.grouped;
      state.projectPage = 1;
      state.page = 1;
      state.expanded = {};
      state.projectLines = {};
      state.projectLinesLoading = {};
      await load();
    });

    container.querySelectorAll('[data-toggle-key]').forEach(row => {
      if (!row.hasAttribute('tabindex')) row.setAttribute('tabindex', '0');
      row.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); row.click(); } });
      row.addEventListener('click', () => {
        const key = row.getAttribute('data-toggle-key');
        toggleExpanded(key);
        const projectNo = row.getAttribute('data-project-no');
        if (projectNo && isExpanded(key)) {
          loadProjectLines(projectNo);
        }
        render();
      });
    });
    container.querySelector('#ede-project-prev')?.addEventListener('click', async () => {
      if (state.projectPage <= 1) return;
      state.projectPage -= 1; state.expanded = {}; await load();
    });
    container.querySelector('#ede-project-next')?.addEventListener('click', async () => {
      const tp = Math.max(1, Math.ceil((state.projectTotal || 0) / state.projectPageSize));
      if (state.projectPage >= tp) return;
      state.projectPage += 1; state.expanded = {}; await load();
    });
    container.querySelectorAll('th[data-sort-key]').forEach(th => {
      th.addEventListener('click', () => {
        const key = th.dataset.sortKey;
        if (state.sortBy === key) state.sortOrder = state.sortOrder === 'asc' ? 'desc' : 'asc';
        else { state.sortBy = key; state.sortOrder = 'asc'; }
        render();
      });
    });
    const searchEl = container.querySelector('#ede-filter-q');
    searchEl?.addEventListener('input', (e) => {
      state.filters = { ...state.filters, q: e.target.value };
      const pos = e.target.selectionStart;
      render();
      const next = container.querySelector('#ede-filter-q');
      if (next) { next.focus(); if (pos != null && next.setSelectionRange) next.setSelectionRange(pos, pos); }
    });
    searchEl?.addEventListener('keydown', async (e) => { if (e.key === 'Enter') { state.page = 1; await load(); } });

    container.querySelector('#ede-filter-project_no')?.addEventListener('change', async (e) => {
      state.filters = { ...state.filters, project_no: e.target.value }; state.page = 1; render(); await load();
    });
    container.querySelector('#ede-filter-project_dim_code')?.addEventListener('change', async (e) => {
      state.filters = { ...state.filters, project_dim_code: e.target.value }; state.page = 1; render(); await load();
    });
    container.querySelector('#ede-filters-reset')?.addEventListener('click', async () => {
      state.filters = { project_no: '', project_name: '', project_dim_code: '', q: '' }; state.page = 1; render(); await load();
    });
    container.querySelector('#ede-prev')?.addEventListener('click', async () => { if (state.page <= 1) return; state.page -= 1; await load(); });
    container.querySelector('#ede-next')?.addEventListener('click', async () => {
      const totalPages = Math.max(1, Math.ceil((state.total || 0) / state.pageSize));
      if (state.page >= totalPages) return; state.page += 1; await load();
    });

    // Import: open project picker
    container.querySelector('#ede-refresh-import')?.addEventListener('click', async () => {
      state.showProjectPicker = true;
      state.importFile = null;
      state.projectPickerSearch = '';
      state.projectsLoadError = null;
      render();
      await loadProjectsForPicker();
      render();
    });

    container.querySelector('#ede-import-picker-close')?.addEventListener('click', closePicker);
    container.querySelector('#ede-import-picker-cancel')?.addEventListener('click', closePicker);
    container.querySelector('#ede-import-picker-modal')?.addEventListener('click', (e) => {
      if (e.target?.id === 'ede-import-picker-modal') closePicker();
    });
    container.querySelector('#ede-project-select')?.addEventListener('change', (e) => {
      state.selectedProjectId = e.target.value;
    });
    const projSearch = container.querySelector('#ede-project-search');
    projSearch?.addEventListener('input', (e) => {
      state.projectPickerSearch = e.target.value;
      const pos = e.target.selectionStart;
      // preserve selected project id
      const sel = container.querySelector('#ede-project-select');
      const currentSel = sel?.value || state.selectedProjectId;
      render();
      const next = container.querySelector('#ede-project-search');
      if (next) { next.focus(); if (pos != null && next.setSelectionRange) next.setSelectionRange(pos, pos); }
      const nextSel = container.querySelector('#ede-project-select');
      if (nextSel && currentSel) nextSel.value = currentSel;
    });
    container.querySelector('#ede-import-file')?.addEventListener('change', (e) => {
      state.importFile = e.target.files?.[0] || null;
    });
    container.querySelector('#ede-import-analyze')?.addEventListener('click', async () => {
      const projectId = state.selectedProjectId || container.querySelector('#ede-project-select')?.value;
      const file = state.importFile || container.querySelector('#ede-import-file')?.files?.[0];
      if (!projectId) { toast.error('Sélectionnez un projet.'); return; }
      if (!file) { toast.error('Sélectionnez un fichier Excel.'); return; }
      state.selectedProjectId = projectId;
      state.importFile = file;
      setState({ importLoading: true, error: null });
      try {
        const preview = await chiffrageApi.previewBudgetEdeDetailsImport(file, projectId);
        state.preview = preview;
        state.showProjectPicker = false;
        state.importLoading = false;
        render();
      } catch (err) {
        console.error('[BudgetEDE] preview import error', err);
        state.importLoading = false;
        toast.error(err?.message || "Erreur lors de l'analyse du fichier Excel");
        render();
      }
    });

    container.querySelector('#ede-import-preview-close')?.addEventListener('click', closePreview);
    container.querySelector('#ede-import-preview-cancel')?.addEventListener('click', closePreview);
    container.querySelector('#ede-import-preview-modal')?.addEventListener('click', (e) => {
      if (e.target?.id === 'ede-import-preview-modal') closePreview();
    });
    container.querySelector('#ede-import-preview-apply')?.addEventListener('click', async () => {
      if (!state.importFile || !state.selectedProjectId) { toast.error("Fichier ou projet manquant. Relancez l'analyse."); return; }
      try {
        setState({ importLoading: true });
        const result = await chiffrageApi.applyBudgetEdeDetailsImport(state.importFile, state.selectedProjectId);
        const msg = `Import terminé : ${result.created || 0} ajoutée(s), ${result.skipped || 0} déjà existante(s), ${result.duplicates_in_file || 0} doublon(s) fichier ignoré(s).`;
        if (result.total_errors) toast.warning(msg + ` ${result.total_errors} erreur(s).`);
        else toast.success(msg);
        state.preview = null;
        state.importFile = null;
        state.importLoading = false;
        state.page = 1;
        await load();
      } catch (err) {
        console.error('[BudgetEDE] apply import error', err);
        state.importLoading = false;
        toast.error(err?.message || "Erreur lors de l'import");
        render();
      }
    });
  }

  return {
    async reload() { state.page = 1; await load(); },
    async render() {
      container = document.createElement('div');
      container.className = embedded ? 'chiffrage-budget-ede-embedded' : 'page-content chiffrage-budget-ede-page';
      container.style.maxWidth = '100%';
      container.style.width = '100%';
      if (!embedded) container.style.padding = '12px 16px';
      render();
      await load();
      return container;
    },
    unmount() { container = null; }
  };
}
