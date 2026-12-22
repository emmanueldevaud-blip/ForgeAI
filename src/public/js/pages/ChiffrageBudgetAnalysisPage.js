import { chiffrageApi } from '../services/chiffrageApi.js';

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function fmtMoney(v) {
  if (v === null || v === undefined || v === '') return '-';
  const n = Number(v);
  if (Number.isNaN(n)) return String(v);
  return n.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function fmtPct(v) {
  if (v === null || v === undefined || v === '') return '-';
  const n = Number(v);
  if (Number.isNaN(n)) return '-';
  const sign = n > 0 ? '+' : '';
  return sign + n.toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' %';
}
function fmtPlainPct(v) {
  if (v === null || v === undefined || v === '') return '-';
  const n = Number(v);
  if (Number.isNaN(n)) return '-';
  return n.toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' %';
}
function deltaStyle(delta) {
  if (delta === null || delta === undefined) return 'color:var(--color-text-muted,#9ca3af);';
  const n = Number(delta);
  if (Number.isNaN(n)) return 'color:var(--color-text-muted,#9ca3af);';
  if (n > 0) return 'color:var(--color-danger,#dc2626);font-weight:700;';
  if (n < 0) return 'color:var(--color-success,#16a34a);font-weight:700;';
  return 'color:var(--color-text-primary,#374151);';
}
function deltaCell(delta, ref, pct) {
  if (delta === null || delta === undefined) return '<td style="color:var(--color-text-muted,#9ca3af);">-</td>';
  const n = Number(delta);
  if (Number.isNaN(n)) return '<td>-</td>';
  const style = deltaStyle(n);
  const arrow = n > 0 ? '\u25b2 ' : (n < 0 ? '\u25bc ' : '');
  const pctText = (pct === null || pct === undefined) ? '' : ` <span style="font-size:12px;opacity:.85;">(${escapeHtml(fmtPct(pct))})</span>`;
  return `<td style="${style}">${arrow}${escapeHtml(fmtMoney(n))}${pctText}</td>`;
}
function refCell(v) {
  return `<td style="background:var(--color-bg-secondary,#f8fafc);font-weight:700;color:var(--color-text-primary,#111827);">${escapeHtml(fmtMoney(v))}</td>`;
}
function moneyCell(v) {
  if (v === null || v === undefined) return '<td style="color:var(--color-text-muted,#9ca3af);">-</td>';
  return `<td style="color:var(--color-text-primary,inherit);">${escapeHtml(fmtMoney(v))}</td>`;
}
function m2Cell(v, {ref=false} = {}) {
  if (v === null || v === undefined) return '<td style="color:var(--color-text-muted,#9ca3af);">-</td>';
  const style = ref
    ? 'background:var(--color-bg-secondary,#f8fafc);font-weight:700;color:var(--color-text-primary,#111827);'
    : 'color:var(--color-text-primary,inherit);';
  return `<td style="${style}">${escapeHtml(fmtMoney(v))}</td>`;
}
function deltaM2Cell(delta) {
  if (delta === null || delta === undefined) return '<td style="color:var(--color-text-muted,#9ca3af);">-</td>';
  const n = Number(delta);
  if (Number.isNaN(n)) return '<td>-</td>';
  const style = deltaStyle(n);
  const arrow = n > 0 ? '\u25b2 ' : (n < 0 ? '\u25bc ' : '');
  return `<td style="${style}">${arrow}${escapeHtml(fmtMoney(n))}</td>`;
}
function pctOfBase(value, base) {
  if (value === null || value === undefined) return null;
  if (base === null || base === undefined || Number(base) === 0) return null;
  return (Number(value) / Number(base)) * 100;
}
function pctCell(value, base, {ref=false} = {}) {
  const p = pctOfBase(value, base);
  if (p === null) return '<td style="color:var(--color-text-muted,#9ca3af);">-</td>';
  const style = ref
    ? 'background:var(--color-bg-secondary,#f8fafc);font-weight:700;color:var(--color-text-primary,#111827);'
    : 'color:var(--color-text-primary,inherit);font-style:italic;';
  const txt = Number(p).toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' %';
  return `<td style="${style}" title="% du total 20+60">${escapeHtml(txt)}</td>`;
}
function deltaPctCell(delta, base) {
  const p = pctOfBase(delta, base);
  if (p === null) return '<td style="color:var(--color-text-muted,#9ca3af);">-</td>';
  const n = Number(p);
  const style = deltaStyle(n) + 'font-style:italic;';
  const arrow = n > 0 ? '\u25b2 ' : (n < 0 ? '\u25bc ' : '');
  return `<td style="${style}" title="% du total 20+60">${arrow}${escapeHtml(fmtPlainPct(n))}</td>`;
}
function surfaceLabel(line) {
  if (line?.surface_type === 'building_area_m2') return 'B\u00e2timent';
  if (line?.surface_type === 'land_area_m2') return 'Ext\u00e9rieur';
  return null;
}
function groupPrefix(dimCode) {
  const c = String(dimCode || '').trim();
  if (!c) return '(sans code)';
  return c.slice(0, 2);
}
function groupSurface(group, proj) {
  if (group === '60') return { type: 'building_area_m2', value: proj?.building_area_m2 ?? null };
  if (group === '20') return { type: 'land_area_m2', value: proj?.land_area_m2 ?? null };
  return { type: null, value: null };
}
function computeSubtotal(lines, proj, group) {
  const ede = lines.reduce((a,l) => a + (Number(l.ede) || 0), 0);
  const pmc = lines.reduce((a,l) => a + (Number(l.pmc) || 0), 0);
  const cost = lines.reduce((a,l) => a + (Number(l.cost) || 0), 0);
  const delta_pmc = pmc - ede;
  const delta_cost = cost - ede;
  const surface = groupSurface(group, proj);
  const sVal = surface.value;
  const perM2 = (v) => (sVal === null || sVal === undefined || Number(sVal) === 0) ? null : Math.round((v / Number(sVal)) * 100) / 100;
  const pct = (delta, ref) => (ref === 0 ? null : Math.round((delta / ref) * 10000) / 100);
  return { ede, pmc, cost, delta_pmc, delta_cost,
    delta_pmc_pct: pct(delta_pmc, ede), delta_cost_pct: pct(delta_cost, ede),
    surface_type: surface.type, surface_m2: sVal,
    ede_m2: perM2(ede), pmc_m2: perM2(pmc), cost_m2: perM2(cost),
    delta_pmc_m2: perM2(delta_pmc), delta_cost_m2: perM2(delta_cost) };
}
function overrunBadge(pct) {
  if (pct === null || pct === undefined || Number.isNaN(Number(pct))) return '<span class="badge" style="background:var(--color-bg-tertiary,#e5e7eb);color:var(--color-text-muted,#6b7280);">N/A</span>';
  const n = Number(pct);
  if (n > 10) return `<span class="badge" style="background:#fee2e2;color:#b91c1c;">\u25b2 ${escapeHtml(fmtPlainPct(n))}</span>`;
  if (n > 0) return `<span class="badge" style="background:#fef3c7;color:#b45309;">\u25b2 ${escapeHtml(fmtPlainPct(n))}</span>`;
  if (n < 0) return `<span class="badge" style="background:#dcfce7;color:#166534;">\u25bc ${escapeHtml(fmtPlainPct(n))}</span>`;
  return `<span class="badge" style="background:var(--color-bg-tertiary,#e5e7eb);color:var(--color-text-primary,#374151);">0 %</span>`;
}

export function createChiffrageBudgetAnalysisPage({ embedded = false, getCommonFilters = null } = {}) {
  let container = null;
  let state = {
    loading: false,
    error: null,
    items: [],
    summary: { projects: 0, lines: 0 },
    collapsed: {},
    view: 'detail', // detail | kpi | top
    filters: { q:'', project_no:'', location_country:'', status:'', typology:'', project_category:'', min_overrun_pct:'' },
    drilldown: null, // { project_number, proj_dim_code, title, loading, items, total, error }
  };

  function setState(p) { state = { ...state, ...p }; render(); }

  function getParams() {
    const common = (getCommonFilters && getCommonFilters()) || {};
    return {
      q: (state.filters.q || common.q) || undefined,
      project_no: (state.filters.project_no || common.project_no) || undefined,
      location_country: state.filters.location_country || undefined,
      status: state.filters.status || undefined,
      typology: state.filters.typology || undefined,
      project_category: state.filters.project_category || undefined,
      min_overrun_pct: state.filters.min_overrun_pct || undefined,
    };
  }

  async function load() {
    setState({ loading: true, error: null });
    try {
      const res = await chiffrageApi.getBudgetEdeVsPmcAnalysis(getParams());
      const items = Array.isArray(res?.items) ? res.items : [];
      const summary = res?.summary || { projects: items.length, lines: 0 };
      setState({ loading: false, items, summary });
    } catch (e) {
      setState({ loading: false, error: e?.message || "Erreur de chargement de l'analyse" });
    }
  }

  function optionList(key) {
    const s = new Set();
    (state.items || []).forEach(it => { const v = (it[key] || '').toString().trim(); if (v) s.add(v); });
    return Array.from(s).sort((a,b)=>a.localeCompare(b,'fr'));
  }

  function renderLegend() {
    return `
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:12px;font-size:13px;">
        <span class="text-muted">R\u00e9f\u00e9rence : <strong>Budget EDE</strong></span>
        <span style="color:var(--color-success,#16a34a);font-weight:700;">\u25bc sous Budget EDE</span>
        <span style="color:var(--color-danger,#dc2626);font-weight:700;">\u25b2 au-dessus du Budget EDE</span>
        <span class="text-muted">Postes <code>60*</code> = \u20ac/m\u00b2 b\u00e2timent ; <code>20*</code> = \u20ac/m\u00b2 ext\u00e9rieur ; autres = <strong>% du total 20+60</strong>.</span>
      </div>`;
  }

  function renderToolbar() {
    const summary = state.summary || {};
    return `
      <div class="users-toolbar" style="display:flex;flex-wrap:nowrap;gap:8px;overflow-x:auto;align-items:center;margin-bottom:12px;">
        <input id="analysis-q" type="search" class="form-input" placeholder="Rechercher..." value="${escapeHtml(state.filters.q||'')}" style="width:180px;min-width:140px;flex:0 1 180px;">
        <input id="analysis-project-no" type="search" class="form-input" placeholder="Project No..." value="${escapeHtml(state.filters.project_no||'')}" style="width:140px;min-width:110px;flex:0 0 140px;">
        <select id="analysis-view" class="form-input" style="width:170px;min-width:150px;flex:0 0 170px;">
          <option value="detail" ${state.view==='detail'?'selected':''}>D\u00e9tail par poste</option>
          <option value="kpi" ${state.view==='kpi'?'selected':''}>Synth\u00e8se KPI projets</option>
          <option value="top" ${state.view==='top'?'selected':''}>Top \u00e9carts (groupes)</option>
        </select>
        <select id="analysis-geo" class="form-input" style="width:150px;min-width:130px;flex:0 0 150px;">
          <option value="">Tous les Geo</option>
          ${optionList('location_country').map(v=>`<option value="${escapeHtml(v)}" ${state.filters.location_country===v?'selected':''}>${escapeHtml(v)}</option>`).join('')}
        </select>
        <select id="analysis-status" class="form-input" style="width:150px;min-width:130px;flex:0 0 150px;">
          <option value="">Tous statuts</option>
          ${optionList('status').map(v=>`<option value="${escapeHtml(v)}" ${state.filters.status===v?'selected':''}>${escapeHtml(v)}</option>`).join('')}
        </select>
        <select id="analysis-typology" class="form-input" style="width:170px;min-width:140px;flex:0 0 170px;">
          <option value="">Toutes typologies</option>
          ${optionList('typology').map(v=>`<option value="${escapeHtml(v)}" ${state.filters.typology===v?'selected':''}>${escapeHtml(v)}</option>`).join('')}
        </select>
        <input id="analysis-category" class="form-input" placeholder="Cat\u00e9gorie..." value="${escapeHtml(state.filters.project_category||'')}" style="width:150px;min-width:130px;flex:0 0 150px;">
        <input id="analysis-min-overrun" class="form-input" type="number" step="1" placeholder="D\u00e9passement min %" value="${escapeHtml(state.filters.min_overrun_pct||'')}" style="width:150px;min-width:130px;flex:0 0 150px;">
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <span class="badge" style="background:var(--color-bg-tertiary,#eef2ff);color:var(--color-text-primary,#3730a3);">${summary.projects || 0} projet(s)</span>
          <span class="badge" style="background:var(--color-bg-tertiary,#f3f4f6);color:var(--color-text-primary,#374151);">${summary.lines || 0} ligne(s)</span>
          <button class="btn btn-secondary btn-sm" id="analysis-export">Exporter Excel</button>
          <button class="btn btn-secondary btn-sm" id="analysis-toggle-all">${Object.values(state.collapsed||{}).some(Boolean) ? 'Tout d?plier' : 'Tout replier'}</button>
          <button class="btn btn-secondary btn-sm" id="analysis-refresh" ${state.loading ? 'disabled' : ''}>${state.loading ? 'Chargement...' : 'Actualiser'}</button>
        </div>
      </div>`;
  }

  function renderKpiTable() {
    const items = state.items || [];
    if (state.loading) return '<div class="empty-state">Chargement de l\'analyse...</div>';
    if (state.error) return `<div class="alert alert-danger">${escapeHtml(state.error)}</div>`;
    if (!items.length) return '<div class="empty-state">Aucun projet avec les 3 sources.</div>';
    return `
      <div class="table-wrapper" style="max-height:calc(100vh - 320px);overflow:auto;;width:100%;border:1px solid var(--color-border,#e5e7eb);border-radius:8px;background:var(--color-bg-primary,#fff)">
        <table class="users-table" style="min-width:1500px;">
          <thead style="position:sticky;top:0;background:var(--color-bg-secondary,#f8fafc);z-index:2;">
            <tr>
              <th>Projet</th><th>Geo</th><th>Typologie</th><th>Statut</th>
              <th style="background:var(--color-bg-secondary,#f8fafc);">Budget EDE (r\u00e9f.)</th>
              <th>Budget PMC</th><th>\u00c9cart PMC</th>
              <th>Co\u00fbt r\u00e9el PMC</th><th>\u00c9cart Co\u00fbt r\u00e9el</th>
              <th>Alerte co\u00fbt</th><th>Co\u00fbt/m\u00b2 b\u00e2t.</th><th>Co\u00fbt/place</th>
            </tr>
          </thead>
          <tbody>
            ${items.map(proj => {
              const t = proj.totals || {};
              const costPerM2 = (proj.building_area_m2 && Number(proj.building_area_m2) > 0) ? (Number(t.cost||0)/Number(proj.building_area_m2)) : null;
              const costPerSeat = (proj.seats_count && Number(proj.seats_count) > 0) ? (Number(t.cost||0)/Number(proj.seats_count)) : null;
              return `<tr class="analysis-kpi-row" data-drill-project="${escapeHtml(proj.project_no||'')}" style="cursor:pointer;">
                <td><strong>${escapeHtml(proj.project_no||'-')}</strong>${proj.project_name ? ` <span class="text-muted">\u2014 ${escapeHtml(proj.project_name)}</span>`:''}</td>
                <td>${escapeHtml(proj.location_country||'-')}</td>
                <td>${escapeHtml(proj.typology||'-')}</td>
                <td>${escapeHtml(proj.status||'-')}</td>
                ${refCell(t.ede)}
                ${moneyCell(t.pmc)}
                ${deltaCell(t.delta_pmc, t.ede, t.delta_pmc_pct)}
                ${moneyCell(t.cost)}
                ${deltaCell(t.delta_cost, t.ede, t.delta_cost_pct)}
                <td>${overrunBadge(t.delta_cost_pct)}</td>
                <td>${costPerM2===null?'<span style="color:var(--color-text-muted,#9ca3af);">-</span>':escapeHtml(fmtMoney(costPerM2))}</td>
                <td>${costPerSeat===null?'<span style="color:var(--color-text-muted,#9ca3af);">-</span>':escapeHtml(fmtMoney(costPerSeat))}</td>
              </tr>`;
            }).join('')}
          </tbody>
        </table>
      </div>
      <div class="text-muted" style="margin-top:8px;font-size:12px;">Cliquez une ligne pour voir le drill-down des co\u00fbts r\u00e9els du projet.</div>`;
  }

  function renderTopTable() {
    const items = state.items || [];
    if (state.loading) return '<div class="empty-state">Chargement de l\'analyse...</div>';
    if (state.error) return `<div class="alert alert-danger">${escapeHtml(state.error)}</div>`;
    if (!items.length) return '<div class="empty-state">Aucun projet avec les 3 sources.</div>';

    // aggregate by group across projects
    const agg = new Map();
    for (const proj of items) {
      for (const line of (proj.lines||[])) {
        const g = groupPrefix(line.project_dim_code);
        if (!agg.has(g)) agg.set(g, {group:g, ede:0, pmc:0, cost:0, projects:new Set()});
        const a = agg.get(g);
        a.ede += Number(line.ede)||0; a.pmc += Number(line.pmc)||0; a.cost += Number(line.cost)||0;
        a.projects.add(proj.project_no);
      }
    }
    // base for % on non-m2 groups
    const base2060 = {ede:0,pmc:0,cost:0};
    for (const k of ['20','60']) { const a = agg.get(k); if (a) { base2060.ede+=a.ede; base2060.pmc+=a.pmc; base2060.cost+=a.cost; } }

    const rows = Array.from(agg.values()).map(a => {
      const delta_cost = a.cost - a.ede;
      const delta_pmc = a.pmc - a.ede;
      const isM2 = (a.group==='20' || a.group==='60');
      return {...a, delta_cost, delta_pmc,
        delta_cost_pct: a.ede===0?null:(delta_cost/a.ede)*100,
        delta_pmc_pct: a.ede===0?null:(delta_pmc/a.ede)*100,
        isM2,
        share_cost: (!isM2 && base2060.cost) ? (a.cost/base2060.cost)*100 : null,
        share_ede: (!isM2 && base2060.ede) ? (a.ede/base2060.ede)*100 : null,
      };
    }).sort((a,b)=>Math.abs(b.delta_cost)-Math.abs(a.delta_cost));

    const maxAbs = Math.max(1, ...rows.map(r=>Math.abs(r.delta_cost)));
    return `
      <div class="table-wrapper" style="max-height:calc(100vh - 320px);overflow:auto;">
        <table class="users-table" style="min-width:1100px;">
          <thead><tr>
            <th>Groupe</th><th>Nb projets</th>
            <th style="background:var(--color-bg-secondary,#f8fafc);">Budget EDE</th>
            <th>Budget PMC</th><th>\u00c9cart PMC</th>
            <th>Co\u00fbt r\u00e9el</th><th>\u00c9cart Co\u00fbt r\u00e9el</th>
            <th>Part / indicateur</th><th style="min-width:220px;">Impact \u00e9cart co\u00fbt r\u00e9el</th>
          </tr></thead>
          <tbody>
            ${rows.map(r => {
              const barW = Math.round((Math.abs(r.delta_cost)/maxAbs)*100);
              const barColor = r.delta_cost>0 ? 'var(--color-danger,#dc2626)' : 'var(--color-success,#16a34a)';
              const indicator = r.isM2 ? (r.group==='60' ? 'Groupe m\u00b2 b\u00e2timent' : 'Groupe m\u00b2 ext\u00e9rieur') : (r.share_cost===null?'-':(escapeHtml(fmtPlainPct(r.share_cost))+' du 20+60 (co\u00fbt)'));
              return `<tr>
                <td><strong>Groupe ${escapeHtml(formatSerieLabel(r.group))}</strong></td>
                <td>${r.projects.size}</td>
                ${refCell(r.ede)}
                ${moneyCell(r.pmc)}
                ${deltaCell(r.delta_pmc, r.ede, r.delta_pmc_pct)}
                ${moneyCell(r.cost)}
                ${deltaCell(r.delta_cost, r.ede, r.delta_cost_pct)}
                <td class="text-muted">${indicator}</td>
                <td>
                  <div style="display:flex;align-items:center;gap:8px;">
                    <div style="flex:1;background:var(--color-bg-tertiary,#e5e7eb);border-radius:4px;height:10px;overflow:hidden;min-width:80px;">
                      <div style="width:${barW}%;background:${barColor};height:100%;"></div>
                    </div>
                    <span style="font-size:12px;color:var(--color-text-muted,#6b7280);">${barW}%</span>
                  </div>
                </td>
              </tr>`;
            }).join('')}
          </tbody>
        </table>
      </div>
      <div class="text-muted" style="margin-top:8px;font-size:12px;">Classement par impact absolu de l'\u00e9cart Co\u00fbt r\u00e9el vs Budget EDE (tous projets filtr\u00e9s).</div>`;
  }


  function renderDrilldown() {
    const d = state.drilldown;
    if (!d) return '';
    const rows = d.items || [];
    const totalCost = rows.reduce((a, r) => a + (Number(r.extended_cost) || 0), 0);
    return `
      <div class="modal-overlay" id="analysis-drill-overlay" style="position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:1000;display:flex;align-items:center;justify-content:center;padding:16px;">
        <div class="card" style="max-width:1300px;width:100%;max-height:85vh;overflow:auto;padding:16px;">
          <div style="display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:12px;">
            <div>
              <h3 style="margin:0;">D\u00e9tail co\u00fbts r\u00e9els</h3>
              <div class="text-muted" style="font-size:12px;">${escapeHtml(d.title || '')}</div>
            </div>
            <button class="btn btn-secondary btn-sm" id="analysis-drill-close">Fermer</button>
          </div>
          ${d.loading ? '<div class="empty-state">Chargement...</div>' : ''}
          ${d.error ? `<div class="alert alert-danger">${escapeHtml(d.error)}</div>` : ''}
          ${(!d.loading && !d.error) ? `
            <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:8px;font-size:12px;">
              <span class="text-muted">${rows.length} ligne(s) affich\u00e9e(s)${d.total ? ` / ${d.total}` : ''}</span>
              <span style="font-weight:700;">Total : ${escapeHtml(fmtMoney(totalCost))}</span>
            </div>
            <div class="table-wrapper" style="max-height:calc(100vh - 320px);overflow:auto;">
              <table class="users-table" style="min-width:1100px;">
                <thead><tr>
                  <th>Project No</th>
                  <th>Poste analytique</th>
                  <th>Description transaction</th>
                  <th>Type co\u00fbt</th>
                  <th>Type transaction</th>
                  <th>Co\u00fbt</th>
                  <th>Date document</th>
                  <th>Date compta</th>
                  <th>N\u00b0 source</th>
                </tr></thead>
                <tbody>
                  ${rows.length ? rows.map(r => `
                    <tr>
                      <td>${escapeHtml(r.project_number||'-')}</td>
                      <td><code>${escapeHtml(r.proj_dim_code||'-')}</code></td>
                      <td title="${escapeHtml(r.transaction_description||'')}">${escapeHtml(r.transaction_description||'-')}</td>
                      <td>${escapeHtml(r.cost_type||'-')}</td>
                      <td>${escapeHtml(r.transaction_type||'-')}</td>
                      <td style="font-weight:600;">${r.extended_cost==null?'-':escapeHtml(fmtMoney(r.extended_cost))}</td>
                      <td>${escapeHtml((r.document_date||'').toString().slice(0,10) || '-')}</td>
                      <td>${escapeHtml((r.posting_date||'').toString().slice(0,10) || '-')}</td>
                      <td>${escapeHtml(r.source_trans_no||r.trans_no||'-')}</td>
                    </tr>`).join('') : '<tr><td colspan="9" class="text-muted">Aucune ligne de co\u00fbt r\u00e9el trouv\u00e9e.</td></tr>'}
                </tbody>
              </table>
            </div>` : ''}
        </div>
      </div>`;
  }

  function renderDetailTable() {
    const items = state.items || [];
    if (state.loading) return '<div class="empty-state">Chargement de l\'analyse...</div>';
    if (state.error) return `<div class="alert alert-danger">${escapeHtml(state.error)}</div>`;
    if (!items.length) return '<div class="empty-state">Aucun projet avec les 3 sources (Budget EDE, Budget PMC, Co\u00fbt r\u00e9el PMC) pour les filtres s\u00e9lectionn\u00e9s.</div>';

    return `
      <div class="table-wrapper" style="max-height:calc(100vh - 320px);overflow:auto;">
        <table class="users-table" style="min-width:2000px;">
          <thead>
            <tr>
              <th style="min-width:280px;">Projet / Poste analytique</th>
              <th style="min-width:130px;background:var(--color-bg-secondary,#f8fafc);">Budget EDE (r\u00e9f.)</th>
              <th style="min-width:110px;background:var(--color-bg-secondary,#f8fafc);">EDE \u20ac/m\u00b2</th>
              <th style="min-width:130px;">Budget PMC</th>
              <th style="min-width:110px;">PMC \u20ac/m\u00b2</th>
              <th style="min-width:170px;">\u00c9cart PMC vs EDE</th>
              <th style="min-width:120px;">\u00c9cart PMC \u20ac/m\u00b2</th>
              <th style="min-width:130px;">Co\u00fbt r\u00e9el PMC</th>
              <th style="min-width:110px;">Co\u00fbt r\u00e9el \u20ac/m\u00b2</th>
              <th style="min-width:170px;">\u00c9cart Co\u00fbt r\u00e9el vs EDE</th>
              <th style="min-width:130px;">\u00c9cart Co\u00fbt r\u00e9el \u20ac/m\u00b2</th>
              <th style="min-width:90px;">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${items.map((proj, idx) => renderProjectBlock(proj, idx)).join('')}
          </tbody>
        </table>
      </div>`;
  }

  function renderProjectBlock(proj, idx) {
    const key = String(proj.project_no || idx);
    const collapsed = !!state.collapsed[key];
    const t = proj.totals || {};
    const lines = proj.lines || [];
    const projectLabel = `${proj.project_no || '-'}${proj.project_name ? ' \u2014 ' + proj.project_name : ''}`;
    const areas = [];
    if (proj.building_area_m2) areas.push(`B\u00e2t. ${fmtMoney(proj.building_area_m2)} m\u00b2`);
    if (proj.land_area_m2) areas.push(`Ext. ${fmtMoney(proj.land_area_m2)} m\u00b2`);
    const areaLabel = areas.length ? ` <span class="text-muted" style="font-weight:400;margin-left:8px;">(${areas.join(' / ')})</span>` : '';

    const groups = [];
    const groupMap = new Map();
    for (const line of lines) {
      const g = groupPrefix(line.project_dim_code);
      if (!groupMap.has(g)) { const obj = { key: g, lines: [] }; groupMap.set(g, obj); groups.push(obj); }
      groupMap.get(g).lines.push(line);
    }
    const base2060 = { ede: 0, pmc: 0, cost: 0 };
    for (const g of groups) {
      if (g.key === '20' || g.key === '60') {
        for (const l of g.lines) { base2060.ede += Number(l.ede)||0; base2060.pmc += Number(l.pmc)||0; base2060.cost += Number(l.cost)||0; }
      }
    }
    const isM2Group = (gKey) => (gKey === '20' || gKey === '60');

    const headerRow = `
      <tr class="analysis-project-row" data-toggle-project="${escapeHtml(key)}" style="cursor:pointer;background:var(--color-bg-secondary,#f3f4f6);">
        <td style="font-weight:700;">
          <span style="display:inline-block;width:18px;">${collapsed ? '\u25b8' : '\u25be'}</span>
          ${escapeHtml(projectLabel)}
          <span class="text-muted" style="font-weight:400;margin-left:8px;">(${lines.length} poste${lines.length > 1 ? 's' : ''})</span>
          ${areaLabel}
        </td>
        ${refCell(t.ede)} ${m2Cell(null,{muted:true})}
        ${moneyCell(t.pmc)} ${m2Cell(null,{muted:true})}
        ${deltaCell(t.delta_pmc, t.ede, t.delta_pmc_pct)} ${deltaM2Cell(null)}
        ${moneyCell(t.cost)} ${m2Cell(null,{muted:true})}
        ${deltaCell(t.delta_cost, t.ede, t.delta_cost_pct)} ${deltaM2Cell(null)}
        <td><button class="btn btn-secondary btn-sm" data-drill-project="${escapeHtml(proj.project_no||'')}" data-drill-title="${escapeHtml(projectLabel)}">Co\u00fbts</button></td>
      </tr>`;
    if (collapsed) return headerRow;

    let out = headerRow;
    for (const g of groups) {
      const gKey = `${key}::${g.key}`;
      const gCollapsed = !!state.collapsed[gKey];
      const sub = computeSubtotal(g.lines, proj, g.key);
      const m2 = isM2Group(g.key);
      const sLabel = g.key === '60' ? 'B\u00e2timent' : (g.key === '20' ? 'Ext\u00e9rieur' : null);
      const sInfo = sLabel ? ` <span class="text-muted" style="font-weight:400;font-size:11px;">(${escapeHtml(sLabel)}${sub.surface_m2 ? ' ' + escapeHtml(fmtMoney(sub.surface_m2)) + ' m\u00b2' : ''})</span>` : (!m2 ? ' <span class="text-muted" style="font-weight:400;font-size:11px;">(% du 20+60)</span>' : '');
      out += `
      <tr class="analysis-group-row" data-toggle-group="${escapeHtml(gKey)}" style="cursor:pointer;background:var(--color-bg-tertiary,#eef2f7);">
        <td style="padding-left:20px;font-weight:700;">
          <span style="display:inline-block;width:18px;">${gCollapsed ? '\u25b8' : '\u25be'}</span>
          Groupe ${escapeHtml(formatSerieLabel(g.key))}${sInfo}
          <span class="text-muted" style="font-weight:400;margin-left:8px;">(${g.lines.length} poste${g.lines.length > 1 ? 's' : ''})</span>
        </td>
        ${refCell(sub.ede)}
        ${m2 ? m2Cell(sub.ede_m2,{ref:true}) : pctCell(sub.ede, base2060.ede,{ref:true})}
        ${moneyCell(sub.pmc)}
        ${m2 ? m2Cell(sub.pmc_m2) : pctCell(sub.pmc, base2060.pmc)}
        ${deltaCell(sub.delta_pmc, sub.ede, sub.delta_pmc_pct)}
        ${m2 ? deltaM2Cell(sub.delta_pmc_m2) : deltaPctCell(sub.delta_pmc, base2060.pmc || base2060.ede)}
        ${moneyCell(sub.cost)}
        ${m2 ? m2Cell(sub.cost_m2) : pctCell(sub.cost, base2060.cost)}
        ${deltaCell(sub.delta_cost, sub.ede, sub.delta_cost_pct)}
        ${m2 ? deltaM2Cell(sub.delta_cost_m2) : deltaPctCell(sub.delta_cost, base2060.cost || base2060.ede)}
        <td><button class="btn btn-secondary btn-sm" data-drill-group="${escapeHtml(g.key)}" data-drill-project="${escapeHtml(proj.project_no||'')}" data-drill-title="${escapeHtml(projectLabel + ' - Groupe ' + g.key)}">Co\u00fbts</button></td>
      </tr>`;

      if (!gCollapsed) {
        // Sous-groupes (S1/A/B/...)
        const bySub = new Map();
        for (const line of g.lines) {
          const gi = getGroupingInfo(line.project_dim_code || '');
          const subCode = gi.subCode || '(sans-sous-groupe)';
          const subLabel = (gi.subShort || gi.subCode?.replace(/^\d{2}/,'')) ? `${(gi.subShort || gi.subCode.replace(/^\d{2}/,''))} - ${gi.subLabel || ''}` : '(Sans sous-groupe)';
          const key = `${gKey}::sub::${subCode}`;
          if (!bySub.has(key)) bySub.set(key, { key, subCode, subLabel, lines: [] });
          bySub.get(key).lines.push(line);
        }
        const subValues = Array.from(bySub.values()).sort((a,b)=>String(a.subCode||'').localeCompare(String(b.subCode||''), 'fr', {numeric:true,sensitivity:'base'}));
        const showSubLevel = !(subValues.length === 1 && (subValues[0].subCode === '(sans-sous-groupe)' || !subValues[0].subCode));

        const renderCodeLine = (line, padLeft) => {
          const code = line.project_dim_code || '(sans code)';
          const name = line.project_dimension_name ? ` ? ${line.project_dimension_name}` : '';
          const lsLabel = surfaceLabel(line);
          const lsInfo = lsLabel ? `<span class="text-muted" style="font-size:11px;margin-left:6px;">(${escapeHtml(lsLabel)}${line.surface_m2 ? ' ' + escapeHtml(fmtMoney(line.surface_m2)) + ' m\u00b2' : ' : surface manquante'})</span>` : '';
          return `
        <tr class="analysis-line-row">
          <td style="padding-left:${padLeft}px;">
            <code>${escapeHtml(code)}</code>${name ? `<span class="text-muted">${escapeHtml(name)}</span>` : ''}${lsInfo}
          </td>
          ${refCell(line.ede)}
          ${m2 ? m2Cell(line.ede_m2,{ref:true}) : pctCell(line.ede, base2060.ede,{ref:true})}
          ${moneyCell(line.pmc)}
          ${m2 ? m2Cell(line.pmc_m2) : pctCell(line.pmc, base2060.pmc)}
          ${deltaCell(line.delta_pmc, line.ede, line.delta_pmc_pct)}
          ${m2 ? deltaM2Cell(line.delta_pmc_m2) : deltaPctCell(line.delta_pmc, base2060.pmc || base2060.ede)}
          ${moneyCell(line.cost)}
          ${m2 ? m2Cell(line.cost_m2) : pctCell(line.cost, base2060.cost)}
          ${deltaCell(line.delta_cost, line.ede, line.delta_cost_pct)}
          ${m2 ? deltaM2Cell(line.delta_cost_m2) : deltaPctCell(line.delta_cost, base2060.cost || base2060.ede)}
          <td><button class="btn btn-secondary btn-sm" data-drill-code="${escapeHtml(String(line.project_dim_code||''))}" data-drill-project="${escapeHtml(proj.project_no||'')}" data-drill-title="${escapeHtml(projectLabel + ' - ' + code)}">Co\u00fbts</button></td>
        </tr>`;
        };

        if (!showSubLevel) {
          out += g.lines.map(line => renderCodeLine(line, 40)).join('');
        } else {
          for (const sg of subValues) {
            const sgKey = sg.key;
            const sgCollapsed = isCollapsed(sgKey);
            const ssub = computeSubtotal(sg.lines, proj, g.key);
            out += `
        <tr class="analysis-subgroup-row" data-toggle-group="${escapeHtml(sgKey)}" style="cursor:pointer;background:#f7f8fa;">
          <td style="padding-left:34px;font-weight:600;">
            <span style="display:inline-block;width:18px;">${sgCollapsed ? '\u25b8' : '\u25be'}</span>
            ${escapeHtml(sg.subLabel)}
            <span class="text-muted" style="font-weight:400;margin-left:8px;">(${sg.lines.length} poste${sg.lines.length > 1 ? 's' : ''})</span>
          </td>
          ${refCell(ssub.ede)}
          ${m2 ? m2Cell(ssub.ede_m2,{ref:true}) : pctCell(ssub.ede, base2060.ede,{ref:true})}
          ${moneyCell(ssub.pmc)}
          ${m2 ? m2Cell(ssub.pmc_m2) : pctCell(ssub.pmc, base2060.pmc)}
          ${deltaCell(ssub.delta_pmc, ssub.ede, ssub.delta_pmc_pct)}
          ${m2 ? deltaM2Cell(ssub.delta_pmc_m2) : deltaPctCell(ssub.delta_pmc, base2060.pmc || base2060.ede)}
          ${moneyCell(ssub.cost)}
          ${m2 ? m2Cell(ssub.cost_m2) : pctCell(ssub.cost, base2060.cost)}
          ${deltaCell(ssub.delta_cost, ssub.ede, ssub.delta_cost_pct)}
          ${m2 ? deltaM2Cell(ssub.delta_cost_m2) : deltaPctCell(ssub.delta_cost, base2060.cost || base2060.ede)}
          <td></td>
        </tr>`;
            if (!sgCollapsed) {
              out += sg.lines.map(line => renderCodeLine(line, 56)).join('');
            }
          }
        }
      }
    }
    return out;
  }


  async function openDrilldown({ project_number, proj_dim_code, group, title }) {
    setState({ drilldown: { project_number, proj_dim_code: proj_dim_code || null, group: group || null, title, loading: true, error: null, items: [], total: 0 } });
    try {
      const params = { project_number: project_number || undefined, page: 1, page_size: 500 };
      if (proj_dim_code) params.proj_dim_code = proj_dim_code;
      const res = await chiffrageApi.getAnalysisCostDrilldown(params);
      let items = Array.isArray(res?.items) ? res.items : [];
      // client-side filter for group prefix
      if (group) {
        const g = String(group);
        items = items.filter(it => String(it.proj_dim_code || '').trim().slice(0, 2) === g);
      }
      setState({ drilldown: { ...(state.drilldown||{}), loading: false, items, total: items.length } });
    } catch (e) {
      setState({ drilldown: { ...(state.drilldown||{}), loading: false, error: e?.message || 'Erreur chargement drill-down' } });
    }
  }

  let _analysisFocusKey = null;
  function render() {
    if (!container) return;
    const _prevScrollEl = container.querySelector('.table-wrapper');
    const _prevScrollTop = _prevScrollEl?.scrollTop || 0;
    const _prevScrollLeft = _prevScrollEl?.scrollLeft || 0;
    const body = state.view === 'kpi' ? renderKpiTable() : (state.view === 'top' ? renderTopTable() : renderDetailTable());
    container.innerHTML = `
      <div class="page-container">
        ${embedded ? '' : `
        <div class="page-header" style="display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;">
          <div>
            <h1 class="page-title">Analyse Budget EDE vs PMC</h1>
            <p class="page-subtitle">Comparaison par projet et poste analytique (r\u00e9f\u00e9rence Budget EDE). Seuls les projets pr\u00e9sents dans les 3 sources sont affich\u00e9s.</p>
          </div>
        </div>`}
        <div class="card">
          <div class="card-body">
            ${renderToolbar()}
            ${renderLegend()}
            ${body}
          </div>
        </div>
        ${renderDrilldown()}
      </div>`;
    bind();
    const newScroll = container.querySelector('.table-wrapper');
    if (newScroll) { newScroll.scrollTop = _prevScrollTop; newScroll.scrollLeft = _prevScrollLeft; }
    if (_analysisFocusKey) {
      const row = container.querySelector(`[data-toggle-group="${CSS.escape(_analysisFocusKey)}"]`);
      if (row) { row.scrollIntoView({ block: 'nearest' }); }
      _analysisFocusKey = null;
    }
  }

  function toggleAllAnalysisGroups() {
    const hasCollapsed = Object.values(state.collapsed || {}).some(Boolean);
    if (!hasCollapsed) {
      // collapse all: expand nothing by collapsing every known key (collect after a full-expand pass)
      const prev = { ...state.collapsed };
      state.collapsed = {};
      render();
      const keys = Array.from(container?.querySelectorAll('[data-toggle-group]') || []).map(r => r.getAttribute('data-toggle-group')).filter(Boolean);
      const next = {};
      keys.forEach(k => { next[k] = true; });
      state.collapsed = next;
      render();
      // if no keys, restore
      if (!keys.length) { state.collapsed = prev; render(); }
    } else {
      state.collapsed = {};
      render();
    }
  }

  function bind() {
    container.querySelector('#analysis-toggle-all')?.addEventListener('click', () => toggleAllAnalysisGroups());
    container.querySelector('#analysis-refresh')?.addEventListener('click', async () => { await load(); });
    const qEl = container.querySelector('#analysis-q');
    qEl?.addEventListener('input', (e) => { state.filters.q = e.target.value; const pos=e.target.selectionStart; render(); const n=container.querySelector('#analysis-q'); if(n){n.focus(); if(pos!=null&&n.setSelectionRange) n.setSelectionRange(pos,pos);} });
    qEl?.addEventListener('keydown', (e) => { if (e.key==='Enter'){ e.preventDefault(); load(); } });
    const pnEl = container.querySelector('#analysis-project-no');
    pnEl?.addEventListener('input', (e) => { state.filters.project_no = e.target.value; const pos=e.target.selectionStart; render(); const n=container.querySelector('#analysis-project-no'); if(n){n.focus(); if(pos!=null&&n.setSelectionRange) n.setSelectionRange(pos,pos);} });
    pnEl?.addEventListener('keydown', (e) => { if (e.key==='Enter'){ e.preventDefault(); load(); } });
    container.querySelector('#analysis-view')?.addEventListener('change', (e) => { setState({ view: e.target.value }); });
    container.querySelector('#analysis-geo')?.addEventListener('change', (e) => { state.filters.location_country = e.target.value; load(); });
    container.querySelector('#analysis-status')?.addEventListener('change', (e) => { state.filters.status = e.target.value; load(); });
    container.querySelector('#analysis-typology')?.addEventListener('change', (e) => { state.filters.typology = e.target.value; load(); });

    let catTimer = null;
    container.querySelector('#analysis-category')?.addEventListener('input', (e) => {
      clearTimeout(catTimer);
      const v = e.target.value;
      catTimer = setTimeout(() => { state.filters.project_category = v; load(); }, 350);
    });
    let overTimer = null;
    container.querySelector('#analysis-min-overrun')?.addEventListener('input', (e) => {
      clearTimeout(overTimer);
      const v = e.target.value;
      overTimer = setTimeout(() => { state.filters.min_overrun_pct = v; load(); }, 350);
    });

    container.querySelector('#analysis-export')?.addEventListener('click', () => {
      const params = getParams();
      const url = chiffrageApi.getBudgetEdeVsPmcAnalysisExportUrl(params);
      window.open(url, '_blank');
    });

    container.querySelectorAll('[data-toggle-project]').forEach(row => {
      row.addEventListener('click', (e) => {
        if (e.target.closest('button[data-drill-project]')) return;
        const key = row.getAttribute('data-toggle-project');
        state.collapsed = { ...state.collapsed, [key]: !state.collapsed[key] };
        render();
      });
    });
    container.querySelectorAll('[data-toggle-group]').forEach(row => {
      row.addEventListener('click', (e) => {
        if (e.target.closest('button')) return;
        e.stopPropagation();
        const key = row.getAttribute('data-toggle-group');
        _analysisFocusKey = key;
        state.collapsed = { ...state.collapsed, [key]: !state.collapsed[key] };
        render();
      });
      row.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); row.click(); }
      });
      if (!row.hasAttribute('tabindex')) row.setAttribute('tabindex', '0');
    });

    container.querySelectorAll('[data-drill-project][data-drill-code]').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        openDrilldown({ project_number: btn.getAttribute('data-drill-project'), proj_dim_code: btn.getAttribute('data-drill-code'), title: btn.getAttribute('data-drill-title') });
      });
    });
    container.querySelectorAll('[data-drill-project][data-drill-group]').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        openDrilldown({ project_number: btn.getAttribute('data-drill-project'), group: btn.getAttribute('data-drill-group'), title: btn.getAttribute('data-drill-title') });
      });
    });
    container.querySelectorAll('button[data-drill-project]:not([data-drill-code]):not([data-drill-group])').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        openDrilldown({ project_number: btn.getAttribute('data-drill-project'), title: btn.getAttribute('data-drill-title') || btn.getAttribute('data-drill-project') });
      });
    });

    // KPI row click drilldown
    container.querySelectorAll('[data-drill-project].analysis-kpi-row, tr.analysis-kpi-row[data-drill-project]').forEach(row => {
      row.addEventListener('click', (e) => {
        if (e.target.closest('button')) return;
        const pn = row.getAttribute('data-drill-project');
        if (pn) openDrilldown({ project_number: pn, title: pn });
      });
    });

    container.querySelector('#analysis-drill-close')?.addEventListener('click', () => setState({ drilldown: null }));
    container.querySelector('#analysis-drill-overlay')?.addEventListener('click', (e) => {
      if (e.target && e.target.id === 'analysis-drill-overlay') setState({ drilldown: null });
    });
  }

  return {
    async reload() { await load(); },
    async render() {
      container = document.createElement('div');
      container.className = embedded ? 'chiffrage-analysis-embedded' : 'page-content chiffrage-budget-analysis-page';
      container.style.maxWidth = '100%';
      container.style.width = '100%';
      if (!embedded) container.style.padding = '12px 16px';
      render();
      await load();
      return container;
    },
    unmount() { container = null; },
    refresh() { return load(); },
  };
}
