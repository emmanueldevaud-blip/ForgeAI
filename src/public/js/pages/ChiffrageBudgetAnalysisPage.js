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

function deltaStyle(delta, ref) {
  if (delta === null || delta === undefined) return 'color:#6b7280;';
  const n = Number(delta);
  if (Number.isNaN(n)) return 'color:#6b7280;';
  if (n > 0) return 'color:var(--color-danger, #dc2626);font-weight:700;'; // over reference
  if (n < 0) return 'color:var(--color-success, #16a34a);font-weight:700;'; // under reference
  return 'color:var(--color-text-primary, #374151);';
}

function deltaCell(delta, ref, pct) {
  if (delta === null || delta === undefined) return '<td style="color:var(--color-text-muted, #9ca3af);">-</td>';
  const n = Number(delta);
  if (Number.isNaN(n)) return '<td>-</td>';
  const style = deltaStyle(n, ref);
  const arrow = n > 0 ? '▲ ' : (n < 0 ? '▼ ' : '');
  const pctText = (pct === null || pct === undefined) ? '' : ` <span style="font-size:12px;opacity:.85;">(${escapeHtml(fmtPct(pct))})</span>`;
  return `<td style="${style}">${arrow}${escapeHtml(fmtMoney(n))}${pctText}</td>`;
}

function refCell(v) {
  return `<td style="background:var(--color-bg-secondary, #f8fafc);font-weight:700;color:var(--color-text-primary, #111827);">${escapeHtml(fmtMoney(v))}</td>`;
}

function moneyCell(v) {
  if (v === null || v === undefined) return '<td style="color:var(--color-text-muted, #9ca3af);">-</td>';
  return `<td style="color:var(--color-text-primary, inherit);">${escapeHtml(fmtMoney(v))}</td>`;
}

function m2Cell(v, {ref=false, muted=false} = {}) {
  if (v === null || v === undefined) return `<td style="color:var(--color-text-muted, #9ca3af);${muted ? 'font-style:italic;' : ''}">-</td>`;
  const style = ref
    ? 'background:var(--color-bg-secondary, #f8fafc);font-weight:700;color:var(--color-text-primary, #111827);'
    : 'color:var(--color-text-primary, inherit);';
  return `<td style="${style}">${escapeHtml(fmtMoney(v))}</td>`;
}

function deltaM2Cell(delta) {
  if (delta === null || delta === undefined) return '<td style="color:var(--color-text-muted, #9ca3af);">-</td>';
  const n = Number(delta);
  if (Number.isNaN(n)) return '<td>-</td>';
  const style = deltaStyle(n, 0);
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
    if (p === null) return '<td style="color:var(--color-text-muted, #9ca3af);">-</td>';
    const style = ref
      ? 'background:var(--color-bg-secondary, #f8fafc);font-weight:700;color:var(--color-text-primary, #111827);'
      : 'color:var(--color-text-primary, inherit);font-style:italic;';
    const txt = Number(p).toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' %';
    return `<td style="${style}" title="% du total 20+60">${escapeHtml(txt)}</td>`;
  }

  function deltaPctCell(delta, base) {
    const p = pctOfBase(delta, base);
    if (p === null) return '<td style="color:var(--color-text-muted, #9ca3af);">-</td>';
    const n = Number(p);
    const style = deltaStyle(n, 0) + 'font-style:italic;';
    const arrow = n > 0 ? '\u25b2 ' : (n < 0 ? '\u25bc ' : '');
    return `<td style="${style}" title="% du total 20+60">${arrow}${escapeHtml(fmtPct(n))}</td>`;
  }

  function surfaceLabel(line) {
  if (line?.surface_type === 'building_area_m2') return 'B\u00e2timent';
  if (line?.surface_type === 'land_area_m2') return 'Ext\u00e9rieur';
  return null;
}

export function createChiffrageBudgetAnalysisPage({ embedded = false, getCommonFilters = null } = {}) {
  let container = null;
  let state = {
    loading: false,
    error: null,
    items: [],
    summary: { projects: 0, lines: 0 },
    collapsed: {},
  };

  function setState(p) { state = { ...state, ...p }; render(); }

  async function load() {
    setState({ loading: true, error: null });
    try {
      const common = (getCommonFilters && getCommonFilters()) || {};
      const params = {
        q: common.q || undefined,
        project_no: common.project_no || undefined,
      };
      const res = await chiffrageApi.getBudgetEdeVsPmcAnalysis(params);
      const items = Array.isArray(res?.items) ? res.items : [];
      const summary = res?.summary || { projects: items.length, lines: 0 };
      setState({ loading: false, items, summary });
    } catch (e) {
      setState({ loading: false, error: e?.message || "Erreur de chargement de l'analyse" });
    }
  }

  function renderLegend() {
    return `
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:12px;font-size:13px;">
        <span class="text-muted">Référence : <strong>Budget EDE</strong></span>
        <span style="color:var(--color-success, #16a34a);font-weight:700;">▼ sous Budget EDE</span>
        <span style="color:var(--color-danger, #dc2626);font-weight:700;">▲ au-dessus du Budget EDE</span>
        <span class="text-muted">Postes <code>60*</code> = €/m² bâtiment ; <code>20*</code> = €/m² extérieur ; autres postes = <strong>% du total 20+60</strong>.</span>
        <span class="text-muted">Regroupement par 2 premiers caractères du code analytique + sous-totaux. Seuls les projets présents dans les 3 sources sont affichés.</span>
      </div>`;
  }

  function renderTable() {
    const items = state.items || [];
    if (state.loading) return '<div class="empty-state">Chargement de l\'analyse...</div>';
    if (state.error) return `<div class="alert alert-danger">${escapeHtml(state.error)}</div>`;
    if (!items.length) return '<div class="empty-state">Aucun projet avec les 3 sources (Budget EDE, Budget PMC, Coût réel PMC) pour les filtres sélectionnés.</div>';

    return `
      <div class="table-wrapper">
        <table class="users-table" style="min-width:1900px;">
          <thead>
            <tr>
              <th style="min-width:260px;">Projet / Poste analytique</th>
              <th style="min-width:130px;background:var(--color-bg-secondary, #f8fafc);">Budget EDE (réf.)</th>
              <th style="min-width:110px;background:var(--color-bg-secondary, #f8fafc);">EDE €/m²</th>
              <th style="min-width:130px;">Budget PMC</th>
              <th style="min-width:110px;">PMC €/m²</th>
              <th style="min-width:170px;">Écart PMC vs EDE</th>
              <th style="min-width:120px;">Écart PMC €/m²</th>
              <th style="min-width:130px;">Coût réel PMC</th>
              <th style="min-width:110px;">Coût réel €/m²</th>
              <th style="min-width:170px;">Écart Coût réel vs EDE</th>
              <th style="min-width:130px;">Écart Coût réel €/m²</th>
            </tr>
          </thead>
          <tbody>
            ${items.map((proj, idx) => renderProjectBlock(proj, idx)).join('')}
          </tbody>
        </table>
      </div>`;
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
    return {
      ede, pmc, cost,
      delta_pmc, delta_cost,
      delta_pmc_pct: pct(delta_pmc, ede),
      delta_cost_pct: pct(delta_cost, ede),
      surface_type: surface.type,
      surface_m2: sVal,
      ede_m2: perM2(ede),
      pmc_m2: perM2(pmc),
      cost_m2: perM2(cost),
      delta_pmc_m2: perM2(delta_pmc),
      delta_cost_m2: perM2(delta_cost),
    };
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

    // group by first 2 chars
    const groups = [];
    const groupMap = new Map();
    for (const line of lines) {
      const g = groupPrefix(line.project_dim_code);
      if (!groupMap.has(g)) {
        const obj = { key: g, lines: [] };
        groupMap.set(g, obj);
        groups.push(obj);
      }
      groupMap.get(g).lines.push(line);
    }

    // base 20+60 for % on non-m2 groups
    const base2060 = { ede: 0, pmc: 0, cost: 0 };
    for (const g of groups) {
      if (g.key === '20' || g.key === '60') {
        for (const l of g.lines) {
          base2060.ede += Number(l.ede) || 0;
          base2060.pmc += Number(l.pmc) || 0;
          base2060.cost += Number(l.cost) || 0;
        }
      }
    }

    const isM2Group = (gKey) => (gKey === '20' || gKey === '60');

    const headerRow = `
      <tr class="analysis-project-row" data-toggle-project="${escapeHtml(key)}" style="cursor:pointer;background:var(--color-bg-secondary, #f3f4f6);">
        <td style="font-weight:700;">
          <span style="display:inline-block;width:18px;">${collapsed ? '\u25b8' : '\u25be'}</span>
          ${escapeHtml(projectLabel)}
          <span class="text-muted" style="font-weight:400;margin-left:8px;">(${lines.length} poste${lines.length > 1 ? 's' : ''})</span>
          ${areaLabel}
        </td>
        ${refCell(t.ede)}
        ${m2Cell(null, {muted:true})}
        ${moneyCell(t.pmc)}
        ${m2Cell(null, {muted:true})}
        ${deltaCell(t.delta_pmc, t.ede, t.delta_pmc_pct)}
        ${deltaM2Cell(null)}
        ${moneyCell(t.cost)}
        ${m2Cell(null, {muted:true})}
        ${deltaCell(t.delta_cost, t.ede, t.delta_cost_pct)}
        ${deltaM2Cell(null)}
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
      <tr class="analysis-group-row" data-toggle-group="${escapeHtml(gKey)}" style="cursor:pointer;background:var(--color-bg-tertiary, #eef2f7);">
        <td style="padding-left:20px;font-weight:700;">
          <span style="display:inline-block;width:18px;">${gCollapsed ? '\u25b8' : '\u25be'}</span>
          Groupe ${escapeHtml(g.key)}${sInfo}
          <span class="text-muted" style="font-weight:400;margin-left:8px;">(${g.lines.length} poste${g.lines.length > 1 ? 's' : ''})</span>
        </td>
        ${refCell(sub.ede)}
        ${m2 ? m2Cell(sub.ede_m2, {ref:true}) : pctCell(sub.ede, base2060.ede, {ref:true})}
        ${moneyCell(sub.pmc)}
        ${m2 ? m2Cell(sub.pmc_m2) : pctCell(sub.pmc, base2060.pmc)}
        ${deltaCell(sub.delta_pmc, sub.ede, sub.delta_pmc_pct)}
        ${m2 ? deltaM2Cell(sub.delta_pmc_m2) : deltaPctCell(sub.delta_pmc, base2060.pmc || base2060.ede)}
        ${moneyCell(sub.cost)}
        ${m2 ? m2Cell(sub.cost_m2) : pctCell(sub.cost, base2060.cost)}
        ${deltaCell(sub.delta_cost, sub.ede, sub.delta_cost_pct)}
        ${m2 ? deltaM2Cell(sub.delta_cost_m2) : deltaPctCell(sub.delta_cost, base2060.cost || base2060.ede)}
      </tr>`;

      if (!gCollapsed) {
        out += g.lines.map(line => {
          const code = line.project_dim_code || '(sans code)';
          const name = line.project_dimension_name ? ` \u2014 ${line.project_dimension_name}` : '';
          const lsLabel = surfaceLabel(line);
          const lsInfo = lsLabel ? `<span class="text-muted" style="font-size:11px;margin-left:6px;">(${escapeHtml(lsLabel)}${line.surface_m2 ? ' ' + escapeHtml(fmtMoney(line.surface_m2)) + ' m\u00b2' : ' : surface manquante'})</span>` : '';
          return `
        <tr class="analysis-line-row">
          <td style="padding-left:40px;">
            <code>${escapeHtml(code)}</code>${name ? `<span class="text-muted">${escapeHtml(name)}</span>` : ''}${lsInfo}
          </td>
          ${refCell(line.ede)}
          ${m2 ? m2Cell(line.ede_m2, {ref:true}) : pctCell(line.ede, base2060.ede, {ref:true})}
          ${moneyCell(line.pmc)}
          ${m2 ? m2Cell(line.pmc_m2) : pctCell(line.pmc, base2060.pmc)}
          ${deltaCell(line.delta_pmc, line.ede, line.delta_pmc_pct)}
          ${m2 ? deltaM2Cell(line.delta_pmc_m2) : deltaPctCell(line.delta_pmc, base2060.pmc || base2060.ede)}
          ${moneyCell(line.cost)}
          ${m2 ? m2Cell(line.cost_m2) : pctCell(line.cost, base2060.cost)}
          ${deltaCell(line.delta_cost, line.ede, line.delta_cost_pct)}
          ${m2 ? deltaM2Cell(line.delta_cost_m2) : deltaPctCell(line.delta_cost, base2060.cost || base2060.ede)}
        </tr>`;
        }).join('');
      }
    }

    return out;
  }

  function render() {
    if (!container) return;
    const summary = state.summary || {};
    container.innerHTML = `
      ${embedded ? '' : `
      <div class="page-header">
        <div class="page-header-left"><h1>Analyse</h1></div>
        <div class="page-header-right"><span class="page-info">${summary.projects || 0} projet(s)</span></div>
      </div>
      `}

      <div style="margin-bottom:8px;">
        ${renderLegend()}
      </div>

      <div class="users-toolbar" style="flex-wrap:nowrap;gap:8px;overflow-x:auto;align-items:center;margin-bottom:16px;">
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <span class="badge" style="background:var(--color-bg-tertiary, #eef2ff);color:var(--color-text-primary, #3730a3);">${summary.projects || 0} projet(s) comparables</span>
          <span class="badge" style="background:var(--color-bg-tertiary, #f3f4f6);color:var(--color-text-primary, #374151);">${summary.lines || 0} ligne(s) poste analytique</span>
        </div>
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:nowrap;flex:0 0 auto;">
          <button class="btn btn-secondary" id="analysis-refresh" ${state.loading ? 'disabled' : ''}>${state.loading ? 'Chargement...' : 'Actualiser'}</button>
        </div>
      </div>

      ${renderTable()}
    `;

    bind();
  }

  function bind() {
    container.querySelector('#analysis-refresh')?.addEventListener('click', async () => { await load(); });

    container.querySelectorAll('[data-toggle-project]').forEach(row => {
      row.addEventListener('click', () => {
        const key = row.getAttribute('data-toggle-project');
        state.collapsed = { ...state.collapsed, [key]: !state.collapsed[key] };
        render();
      });
    });

    container.querySelectorAll('[data-toggle-group]').forEach(row => {
      row.addEventListener('click', (e) => {
        e.stopPropagation();
        const key = row.getAttribute('data-toggle-group');
        state.collapsed = { ...state.collapsed, [key]: !state.collapsed[key] };
        render();
      });
    });
  }

  return {
    async reload() { await load(); },
    async render() {
      container = document.createElement('div');
      container.className = embedded ? 'chiffrage-analysis-embedded' : 'page-content chiffrage-analysis-page';
      render();
      await load();
      return container;
    },
    unmount() { container = null; }
  };
}
