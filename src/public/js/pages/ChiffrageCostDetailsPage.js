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

function fmtDate(v) {
  if (!v) return '-';
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return escapeHtml(String(v));
  return d.toLocaleDateString('fr-FR');
}

export function createChiffrageCostDetailsPage({ embedded = false, getCommonFilters = null } = {}) {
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
    sortBy: 'project_number',
    sortOrder: 'asc',
    grouped: true,
    expanded: {},
    filters: {
      q: '',
      project_number: '',
      proj_dim_code: '',
      cost_type: '',
    },
    importLoading: false,
    preview: null,
    importFile: null,
  };

  function setState(p) { state = { ...state, ...p }; render(); }

  const COLUMNS = [
    { key: 'project_number', label: 'N? de Projet' },
    { key: 'proj_dim_code', label: 'Code', render: (r) => `<code>${escapeHtml(r.proj_dim_code || '-')}</code>` },
    { key: 'item_code', label: 'Code Hub' },
    { key: 'transaction_description', label: 'Description' },
    { key: 'quantity', label: 'Quantit?', num: true, render: (r) => fmtNum(r.quantity) },
    { key: 'unit_cost', label: 'Unit?', num: true, render: (r) => fmtNum(r.unit_cost) },
    { key: 'extended_cost', label: 'Co?t total', num: true, render: (r) => fmtNum(r.extended_cost) },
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

  function groupKeyProject(r) { return `p::${r.project_number || '(sans projet)'}`; }
  function groupKeySerie(r) { const code = String(r.proj_dim_code || '').trim(); const serie = code.match(/^(\d{2})/)?.[1] || code.slice(0,2) || '(sans série)'; return `${groupKeyProject(r)}::s::${serie}`; }
  function groupKeyCode(r) { return `${groupKeySerie(r)}::c::${r.proj_dim_code || '(sans code)'}`; }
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


  function serieLabel(serie, rows) {
    // Canonical EDE grouping
    const fromCode = rows && rows[0] ? (rows[0].proj_dim_code || rows[0].project_dim_code || rows[0].proj_dim_code || '') : '';
    const bySerie = formatSerieLabel(String(serie || '').trim() || fromCode);
    return bySerie;
  }
  function getProjectGroups(rows) {
    const byProject = new Map();
    for (const r of rows) {
      const pKey = groupKeyProject(r);
      if (!byProject.has(pKey)) byProject.set(pKey, { key: pKey, project_number: r.project_number || '(sans projet)', project_name: r.project_name || '', rows: [] });
      byProject.get(pKey).rows.push(r);
    }
    return Array.from(byProject.values());
  }

  function renderGroupedRowsFromProjects() {
    const projects = Array.isArray(state.projectItems) ? state.projectItems : [];
    const out = [];
    const colCount = COLUMNS.length;
    for (const proj of projects) {
      const key = `p::${proj.project_no || '(sans projet)'}`;
      const pOpen = isExpanded(key);
      const lines = state.projectLines[String(proj.project_no || '')] || null;
      const loadingLines = !!state.projectLinesLoading[String(proj.project_no || '')];
      out.push(`
        <tr class="group-row group-row-project" data-toggle-key="${escapeHtml(key)}" data-project-no="${escapeHtml(proj.project_no || '')}" style="cursor:pointer;background:var(--color-bg-secondary,#f8fafc);font-weight:700;">
          <td colspan="${colCount - 1}">
            <span style="display:inline-flex;align-items:center;gap:8px;">
              <span aria-hidden="true">${pOpen ? '\u25BE' : '\u25B8'}</span>
              <span>${escapeHtml(proj.project_no || '(sans projet)')}${proj.project_name ? ` — ${escapeHtml(proj.project_name)}` : ''}</span>
              <span class="text-muted" style="font-weight:500;">(${Number(proj.lines_count || 0)} ligne(s))</span>
              ${loadingLines ? '<span class="text-muted" style="font-weight:400;">Chargement...</span>' : ''}
            </span>
          </td>
          <td style="white-space:nowrap;text-align:right;">${fmtNum(proj.material_total || 0)}</td>
        </tr>`);
      if (!pOpen) continue;
      if (!lines) {
        if (!loadingLines) setTimeout(() => loadProjectLines(proj.project_no), 0);
        out.push(`<tr><td colspan="${colCount}" class="text-muted" style="padding-left:28px;">Chargement des lignes...</td></tr>`);
        continue;
      }
      const bySerie = new Map();
      for (const r of lines) {
        const sKey = groupKeySerie(r);
        const code = String(r.proj_dim_code || '').trim();
        const serie = code.match(/^(\d{2})/)?.[1] || code.slice(0,2) || '(sans série)';
        if (!bySerie.has(sKey)) bySerie.set(sKey, { key: sKey, serie, rows: [] });
        bySerie.get(sKey).rows.push(r);
      }
      for (const serie of Array.from(bySerie.values()).sort((a,b)=>String(a.serie||'').localeCompare(String(b.serie||''), 'fr', {numeric:true, sensitivity:'base'}))) {
        const sOpen = isExpanded(serie.key);
        _allExpandableKeys.push(serie.key);
        const serieTotal = serie.rows.reduce((a,r)=>a+(Number(r.extended_cost)||0),0);
        out.push(`
          <tr class="group-row group-row-serie" data-toggle-key="${escapeHtml(serie.key)}" style="cursor:pointer;background:var(--color-bg-tertiary,#f3f4f6);font-weight:600;">
            <td colspan="${colCount - 1}" style="padding-left:28px;">
              <span style="display:inline-flex;align-items:center;gap:8px;">
                <span aria-hidden="true">${sOpen ? '\u25BE' : '\u25B8'}</span>
                <span>${escapeHtml(serieLabel(serie.serie, serie.rows))}</span>
                <span class="text-muted" style="font-weight:500;">(${serie.rows.length} ligne(s))</span>
              </span>
            </td>
            <td style="white-space:nowrap;text-align:right;">${fmtNum(serieTotal)}</td>
          </tr>`);
        if (!sOpen) continue;

        const bySub = new Map();
        for (const r of serie.rows) {
          const gi = getGroupingInfo(r.proj_dim_code || '');
          const subCode = gi.subCode || '(sans-sous-groupe)';
          const subLabel = (gi.subShort || gi.subCode?.replace(/^\d{2}/,'')) ? `${(gi.subShort || gi.subCode.replace(/^\d{2}/,''))} - ${gi.subLabel || ''}` : '(Sans sous-groupe)';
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
            if (!byCode.has(cKey)) byCode.set(cKey, { key: cKey, code: r.proj_dim_code || '(sans code)', name: r.project_dimension_name || r.transaction_description || '', rows: [] });
            byCode.get(cKey).rows.push(r);
          }
          for (const code of Array.from(byCode.values()).sort((a,b)=>String(a.code||'').localeCompare(String(b.code||''), 'fr', {numeric:true, sensitivity:'base'}))) {
            const cOpen = isExpanded(code.key);
            _allExpandableKeys.push(code.key);
            _allExpandableKeys.push(code.key);
            const codeTotal = code.rows.reduce((a,r)=>a+(Number(r.extended_cost)||0),0);
            out.push(`
            <tr class="group-row group-row-code" data-toggle-key="${escapeHtml(code.key)}" style="cursor:pointer;font-weight:600;">
              <td colspan="${colCount - 1}" style="padding-left:${padLeft}px;">
                <span style="display:inline-flex;align-items:center;gap:8px;">
                  <span aria-hidden="true">${cOpen ? '\u25BE' : '\u25B8'}</span>
                  <code>${escapeHtml(code.code)}</code>
                  <span class="text-muted" style="font-weight:500;">(${code.rows.length} ligne(s))</span>
                </span>
              </td>
              <td style="white-space:nowrap;text-align:right;">${fmtNum(codeTotal)}</td>
            </tr>`);
            if (!cOpen) continue;
            for (const r of code.rows) {
              out.push(`
              <tr class="group-row-detail">
                ${COLUMNS.map((c, i) => `<td style="${i===0 ? `padding-left:${padLeft + 20}px;` : ''}">${c.render ? c.render(r) : escapeHtml(r[c.key] ?? '-')}</td>`).join('')}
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
            const subTotal = sub.rows.reduce((a,r)=>a+(Number(r.extended_cost)||0),0);
            out.push(`
          <tr class="group-row group-row-sub" data-toggle-key="${escapeHtml(sub.key)}" style="cursor:pointer;background:var(--color-bg-tertiary,#f6f7f9);font-weight:600;">
            <td colspan="${colCount - 1}" style="padding-left:44px;">
              <span style="display:inline-flex;align-items:center;gap:8px;">
                <span aria-hidden="true">${subOpen ? '\u25BE' : '\u25B8'}</span>
                <span>${escapeHtml(sub.subLabel)}</span>
                <span class="text-muted" style="font-weight:500;">(${sub.rows.length} ligne(s))</span>
              </span>
            </td>
            <td style="white-space:nowrap;text-align:right;">${fmtNum(subTotal)}</td>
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
        project_number: ((getCommonFilters && getCommonFilters().project_no) || state.filters.project_number) || undefined,
        proj_dim_code: state.filters.proj_dim_code || undefined,
        cost_type: state.filters.cost_type || undefined,
      };
      if (!state.grouped) {
        const res = await chiffrageApi.listCostDetails({ page: state.page, page_size: state.pageSize, ...common });
        const items = Array.isArray(res?.items) ? res.items : [];
        const total = typeof res?.total === 'number' ? res.total : items.length;
        setState({ loading: false, items, total });
      } else {
        const res = await chiffrageApi.listCostDetailProjects({ page: state.projectPage, page_size: state.projectPageSize, ...common });
        const projectItems = Array.isArray(res?.items) ? res.items : [];
        const projectTotal = typeof res?.total === 'number' ? res.total : projectItems.length;
        setState({ loading: false, projectItems, projectTotal, items: [], total: projectTotal });
      }
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur de chargement du coût réel' });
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
        project_number: key,
        proj_dim_code: state.filters.proj_dim_code || undefined,
        cost_type: state.filters.cost_type || undefined,
      };
      let page = 1;
      const pageSize = 500;
      let all = [];
      let total = 0;
      while (true) {
        const res = await chiffrageApi.listCostDetails({ page, page_size: pageSize, ...common });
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

  function closePreview() {
    state.preview = null;
    state.importFile = null;
    state.importLoading = false;
    render();
  }

  function getProjectNoOptions() {
    const set = new Set();
    (state.items || []).forEach(r => { const v = (r.project_number || '').toString().trim(); if (v) set.add(v); });
    return Array.from(set).sort((a,b) => a.localeCompare(b, 'fr', {numeric:true}));
  }
  function getDimCodeOptions() {
    const set = new Set();
    (state.items || []).forEach(r => { const v = (r.proj_dim_code || '').toString().trim(); if (v) set.add(v); });
    return Array.from(set).sort((a,b) => a.localeCompare(b, 'fr', {numeric:true}));
  }
  function getCostTypeOptions() {
    const set = new Set();
    (state.items || []).forEach(r => { const v = (r.cost_type || '').toString().trim(); if (v) set.add(v); });
    return Array.from(set).sort((a,b) => a.localeCompare(b, 'fr'));
  }

  function renderPreviewModal() {
    if (!state.preview) return '';
    const p = state.preview;
    const s = p.summary || {};
    const sample = p.sample_new || [];
    return `
      <div class="modal-overlay" id="cost-import-preview-modal">
        <div class="modal open" style="max-width:1100px;width:96vw;">
          <div class="modal-content">
            <div class="modal-header">
              <h2>V\u00e9rification import co\u00fbt r\u00e9el</h2>
              <button type="button" class="modal-close" id="cost-import-preview-close" aria-label="Fermer">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <div class="modal-body" style="max-height:72vh;overflow:auto;">
              <p class="text-muted" style="margin-top:0;">Fichier: <strong>${escapeHtml(p.source_file || state.importFile?.name || '-')}</strong> \u00b7 ${p.total_rows || 0} ligne(s) lue(s)</p>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
                <span class="badge badge-success">Nouvelles lignes: ${s.to_create || 0}</span>
                <span class="badge badge-secondary">D\u00e9j\u00e0 existantes: ${s.existing || 0}</span>
                <span class="badge badge-warning">Doublons fichier ignor\u00e9s: ${s.duplicates_in_file || 0}</span>
                <span class="badge badge-secondary">Erreurs lecture: ${s.parse_errors || 0}</span>
              </div>
              <div class="alert alert-info" style="margin-bottom:12px;">Les lignes d\u00e9j\u00e0 existantes (doublons) ne seront pas recr\u00e9\u00e9es. Seules les lignes manquantes seront ajout\u00e9es.</div>
              ${(p.errors || []).length ? `
                <div class="alert alert-warning" style="margin-bottom:12px;">
                  <strong>Erreurs de lecture (aper\u00e7u) :</strong>
                  <div style="margin-top:6px;font-size:12px;">${(p.errors || []).slice(0, 10).map(e => `<div>${escapeHtml(e)}</div>`).join('')}</div>
                </div>` : ''}
              ${sample.length ? `
                <h3 style="margin:16px 0 8px;font-size:15px;">Aper\u00e7u des lignes \u00e0 ajouter (${Math.min(sample.length, 20)} / ${s.to_create || 0})</h3>
                <div class="table-responsive">
                  <table class="table">
                    <thead style="position:sticky;top:0;background:var(--color-bg-secondary,#f8fafc);z-index:2;"><tr>
                      <th>N° de Projet</th><th>Code</th><th>Code Hub</th><th>Description</th><th>Quantité</th><th>Unité</th><th>Coût total</th>
                    </tr></thead>
                    <tbody>
                      ${sample.map(r => `
                        <tr>
                          <td>${escapeHtml(r.project_number || '-')}</td>
                          <td>${escapeHtml(r.proj_dim_code || '-')}</td>
                          <td>${escapeHtml(r.item_code || '-')}</td>
                          <td>${escapeHtml(r.transaction_description || '-')}</td>
                          <td>${fmtNum(r.quantity)}</td>
                          <td>${fmtNum(r.unit_cost)}</td>
                          <td>${fmtNum(r.extended_cost)}</td>
                        </tr>`).join('')}
                    </tbody>
                  </table>
                </div>` : '<div class="empty-state" style="padding:24px 0;">Aucune nouvelle ligne \u00e0 ajouter. Tout est d\u00e9j\u00e0 \u00e0 jour.</div>'}
            </div>
            <div class="form-actions" style="justify-content:space-between;flex-wrap:wrap;">
              <span class="text-muted">${s.to_create || 0} ligne(s) \u00e0 ajouter</span>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button type="button" class="btn btn-secondary" id="cost-import-preview-cancel">Annuler</button>
                <button type="button" class="btn btn-primary" id="cost-import-preview-apply" ${state.importLoading || !(s.to_create || 0) ? 'disabled' : ''}>${state.importLoading ? 'Import en cours...' : 'Ajouter les lignes manquantes'}</button>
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
          <button type="button" class="btn btn-sm btn-primary" id="cost-group-toggle">Groupé par projet</button>
          <button type="button" class="btn btn-sm btn-secondary" id="cost-toggle-all">${(_allExpandableKeys.length>0 && _allExpandableKeys.every(k=>!!state.expanded[k])) ? 'Tout replier' : 'Tout d?plier'}</button>
          <span class="text-muted" style="font-size:12px;">${state.projectTotal} projet(s)</span>
        </div>
        <div class="table-wrapper" style="max-height:calc(100vh - 320px);overflow:auto;;width:100%;border:1px solid var(--color-border,#e5e7eb);border-radius:8px;background:var(--color-bg-primary,#fff)">
          <table class="users-table">
            <thead>
              <tr>
                ${COLUMNS.map(c => `<th style="white-space:nowrap;">${escapeHtml(c.label)}</th>`).join('')}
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
                ${COLUMNS.map(c => `<td>${c.render ? c.render(r) : escapeHtml(r[c.key] ?? '-')}</td>`).join('')}
              </tr>`).join('');
    return `
      <div style="display:flex;gap:8px;align-items:center;margin:0 0 8px 0;flex-wrap:wrap;">
        <span class="text-muted" style="font-size:12px;">Affichage :</span>
        <button type="button" class="btn btn-sm btn-secondary" id="cost-group-toggle">Liste plate</button>
      </div>
      <div class="table-wrapper" style="max-height:calc(100vh - 320px);overflow:auto;">
        <table class="users-table">
          <thead>
            <tr>
              ${COLUMNS.map(c => `<th data-sort-key="${c.key}" style="cursor:pointer;user-select:none;white-space:nowrap;">${escapeHtml(c.label)} ${sortIcon(c.key)}</th>`).join('')}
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
    const costTypeOptions = getCostTypeOptions();
    container.innerHTML = `
      ${embedded ? '' : `
      <div class="page-header">
        <div class="page-header-left">
          <h1>Co\u00fbt r\u00e9el</h1>
        </div>
        <div class="page-header-right">
          <span class="page-info">${state.total} ligne(s)</span>
        </div>
      </div>
      <div class="admin-tabs" role="tablist" aria-label="Navigation co\u00fbt r\u00e9el">
        <button role="tab" class="admin-tab" aria-selected="true">Co\u00fbt r\u00e9el</button>
      </div>
      `}

      <div class="users-toolbar" style="display:flex;flex-wrap:nowrap;gap:8px;align-items:center;overflow-x:auto;margin-bottom:16px;">
        <label class="sr-only" for="cost-filter-q">Rechercher</label>
        <input id="cost-filter-q" type="search" class="form-input" placeholder="Rechercher..." value="${escapeHtml(state.filters.q)}" style="width:180px;min-width:140px;flex:0 1 180px;">
        <select id="cost-filter-project_number" class="form-input" style="width:150px;min-width:120px;flex:0 0 150px;">
          <option value="">Tous les N° de Projet</option>
          ${projectNoOptions.map(v => `<option value="${escapeHtml(v)}" ${state.filters.project_number === v ? 'selected' : ''}>${escapeHtml(v)}</option>`).join('')}
        </select>
        <select id="cost-filter-proj_dim_code" class="form-input" style="width:160px;min-width:130px;flex:0 0 160px;">
          <option value="">Tous les Codes</option>
          ${dimCodeOptions.map(v => `<option value="${escapeHtml(v)}" ${state.filters.proj_dim_code === v ? 'selected' : ''}>${escapeHtml(v)}</option>`).join('')}
        </select>
        <select id="cost-filter-cost_type" class="form-input" style="width:150px;min-width:120px;flex:0 0 150px;">
          <option value="">Tous les Cost Type</option>
          ${costTypeOptions.map(v => `<option value="${escapeHtml(v)}" ${state.filters.cost_type === v ? 'selected' : ''}>${escapeHtml(v)}</option>`).join('')}
        </select>
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:nowrap;flex:0 0 auto;">
          <input type="file" id="cost-import-file" accept=".xlsx,.xlsm,.xls" style="display:none">
          <button class="btn btn-primary" id="cost-refresh-import" ${state.importLoading ? 'disabled' : ''}>${state.importLoading ? 'Analyse...' : 'Actualiser'}</button>
        </div>
      </div>

      ${renderTable()}

${state.grouped ? (() => { const tp = Math.max(1, Math.ceil((state.projectTotal || 0) / state.projectPageSize)); return `
      <div class="users-pagination">
        <div class="pagination-info">Projets page <strong>${state.projectPage}</strong> sur <strong>${tp}</strong> (${state.projectTotal} projet(s))</div>
        <div class="pagination-controls">
          <button class="btn btn-sm btn-secondary" id="cost-project-prev" ${state.projectPage <= 1 ? 'disabled' : ''}>Précédent</button>
          <button class="btn btn-sm btn-secondary" id="cost-project-next" ${state.projectPage >= tp ? 'disabled' : ''}>Suivant</button>
        </div>
      </div>`; })() : `<div class="users-pagination">
        <div class="pagination-info">Page <strong>${state.page}</strong> sur <strong>${totalPages}</strong> (${state.total} total) — <strong>${rows.length}</strong> affichée(s)</div>
        <div class="pagination-controls">
          <button class="btn btn-sm btn-secondary" id="cost-prev" ${state.page <= 1 ? 'disabled' : ''}>Précédent</button>
          <button class="btn btn-sm btn-secondary" id="cost-next" ${state.page >= totalPages ? 'disabled' : ''}>Suivant</button>
        </div>
      </div>`}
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
        container.querySelector('#cost-toggle-all')?.addEventListener('click', () => toggleAllExpanded());
    container.querySelector('#cost-group-toggle')?.addEventListener('click', async () => {
      state.grouped = !state.grouped;
      state.page = 1;
      state.projectPage = 1;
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
        if (projectNo && isExpanded(key)) loadProjectLines(projectNo);
        render();
      });
    });
    container.querySelector('#cost-project-prev')?.addEventListener('click', async () => {
      if (state.projectPage <= 1) return; state.projectPage -= 1; state.expanded = {}; await load();
    });
    container.querySelector('#cost-project-next')?.addEventListener('click', async () => {
      const tp = Math.max(1, Math.ceil((state.projectTotal || 0) / state.projectPageSize));
      if (state.projectPage >= tp) return; state.projectPage += 1; state.expanded = {}; await load();
    });
    container.querySelectorAll('th[data-sort-key]').forEach(th => {
      th.addEventListener('click', () => {
        const key = th.dataset.sortKey;
        if (state.sortBy === key) state.sortOrder = state.sortOrder === 'asc' ? 'desc' : 'asc';
        else { state.sortBy = key; state.sortOrder = 'asc'; }
        render();
      });
    });
    const searchEl = container.querySelector('#cost-filter-q');
    searchEl?.addEventListener('input', (e) => {
      state.filters = { ...state.filters, q: e.target.value };
      const pos = e.target.selectionStart;
      render();
      const next = container.querySelector('#cost-filter-q');
      if (next) { next.focus(); if (pos != null && next.setSelectionRange) next.setSelectionRange(pos, pos); }
    });
    searchEl?.addEventListener('keydown', async (e) => {
      if (e.key === 'Enter') { state.page = 1; await load(); }
    });

    container.querySelector('#cost-filter-project_number')?.addEventListener('change', async (e) => {
      state.filters = { ...state.filters, project_number: e.target.value };
      state.page = 1; render(); await load();
    });
    container.querySelector('#cost-filter-proj_dim_code')?.addEventListener('change', async (e) => {
      state.filters = { ...state.filters, proj_dim_code: e.target.value };
      state.page = 1; render(); await load();
    });
    container.querySelector('#cost-filter-cost_type')?.addEventListener('change', async (e) => {
      state.filters = { ...state.filters, cost_type: e.target.value };
      state.page = 1; render(); await load();
    });

    container.querySelector('#cost-filters-reset')?.addEventListener('click', async () => {
      state.filters = { q: '', project_number: '', proj_dim_code: '', cost_type: '' };
      state.page = 1; render(); await load();
    });

    container.querySelector('#cost-prev')?.addEventListener('click', async () => {
      if (state.page <= 1) return; state.page -= 1; await load();
    });
    container.querySelector('#cost-next')?.addEventListener('click', async () => {
      const totalPages = Math.max(1, Math.ceil((state.total || 0) / state.pageSize));
      if (state.page >= totalPages) return; state.page += 1; await load();
    });

    container.querySelector('#cost-refresh-import')?.addEventListener('click', () => {
      container.querySelector('#cost-import-file')?.click();
    });
    container.querySelector('#cost-import-file')?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      e.target.value = '';
      if (!file) return;
      state.importFile = file;
      setState({ importLoading: true, error: null });
      try {
        const preview = await chiffrageApi.previewCostDetailsImport(file);
        state.preview = preview;
        state.importLoading = false;
        render();
      } catch (err) {
        console.error('[CostDetails] preview import error', err);
        state.importLoading = false;
        toast.error(err?.message || "Erreur lors de l'analyse du fichier Excel");
        render();
      }
    });

    container.querySelector('#cost-import-preview-close')?.addEventListener('click', closePreview);
    container.querySelector('#cost-import-preview-cancel')?.addEventListener('click', closePreview);
    container.querySelector('#cost-import-preview-modal')?.addEventListener('click', (e) => {
      if (e.target?.id === 'cost-import-preview-modal') closePreview();
    });
    container.querySelector('#cost-import-preview-apply')?.addEventListener('click', async () => {
      if (!state.importFile) { toast.error("Fichier import introuvable. Relancez l'analyse."); return; }
      try {
        setState({ importLoading: true });
        const result = await chiffrageApi.applyCostDetailsImport(state.importFile);
        const msg = `Import termin\u00e9 : ${result.created || 0} ajout\u00e9e(s), ${result.skipped || 0} d\u00e9j\u00e0 existante(s), ${result.duplicates_in_file || 0} doublon(s) fichier ignor\u00e9(s).`;
        if (result.total_errors) toast.warning(msg + ` ${result.total_errors} erreur(s).`);
        else toast.success(msg);
        state.preview = null;
        state.importFile = null;
        state.importLoading = false;
        state.page = 1;
        await load();
      } catch (err) {
        console.error('[CostDetails] apply import error', err);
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
      container.className = embedded ? 'chiffrage-costs-embedded' : 'page-content chiffrage-costs-page';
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
