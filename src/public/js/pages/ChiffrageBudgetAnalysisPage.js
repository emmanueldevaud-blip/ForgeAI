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
  const arrow = n > 0 ? '? ' : (n < 0 ? '? ' : '');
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
        <span class="text-muted">R?f?rence : <strong>Budget EDE</strong></span>
        <span style="color:var(--color-success, #16a34a);font-weight:700;">? sous Budget EDE</span>
        <span style="color:var(--color-danger, #dc2626);font-weight:700;">? au-dessus du Budget EDE</span>
        <span class="text-muted">Seuls les projets présents dans les 3 sources (Budget EDE + Budget PMC + Coût réel PMC) sont affichés.</span>
      </div>`;
  }

  function renderTable() {
    const items = state.items || [];
    if (state.loading) return '<div class="empty-state">Chargement de l\'analyse...</div>';
    if (state.error) return `<div class="alert alert-danger">${escapeHtml(state.error)}</div>`;
    if (!items.length) return '<div class="empty-state">Aucun projet avec les 3 sources (Budget EDE, Budget PMC, Coût réel PMC) pour les filtres sélectionnés.</div>';

    return `
      <div class="table-wrapper">
        <table class="users-table" style="min-width:1200px;">
          <thead>
            <tr>
              <th style="min-width:220px;">Projet / Poste analytique</th>
              <th style="min-width:140px;background:var(--color-bg-secondary, #f8fafc);">Budget EDE (r?f.)</th>
              <th style="min-width:140px;">Budget PMC</th>
              <th style="min-width:170px;">Écart PMC vs EDE</th>
              <th style="min-width:140px;">Coût réel PMC</th>
              <th style="min-width:170px;">Écart Coût réel vs EDE</th>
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
    const projectLabel = `${proj.project_no || '-'}${proj.project_name ? ' ? ' + proj.project_name : ''}`;

    const headerRow = `
      <tr class="analysis-project-row" data-toggle-project="${escapeHtml(key)}" style="cursor:pointer;background:var(--color-bg-secondary, #f3f4f6);">
        <td style="font-weight:700;">
          <span style="display:inline-block;width:18px;">${collapsed ? '?' : '?'}</span>
          ${escapeHtml(projectLabel)}
          <span class="text-muted" style="font-weight:400;margin-left:8px;">(${lines.length} poste${lines.length > 1 ? 's' : ''})</span>
        </td>
        ${refCell(t.ede)}
        ${moneyCell(t.pmc)}
        ${deltaCell(t.delta_pmc, t.ede, t.delta_pmc_pct)}
        ${moneyCell(t.cost)}
        ${deltaCell(t.delta_cost, t.ede, t.delta_cost_pct)}
      </tr>`;

    if (collapsed) return headerRow;

    const detailRows = lines.map(line => {
      const code = line.project_dim_code || '(sans code)';
      const name = line.project_dimension_name ? ` ? ${line.project_dimension_name}` : '';
      return `
        <tr class="analysis-line-row">
          <td style="padding-left:28px;">
            <code>${escapeHtml(code)}</code>${name ? `<span class="text-muted">${escapeHtml(name)}</span>` : ''}
          </td>
          ${refCell(line.ede)}
          ${moneyCell(line.pmc)}
          ${deltaCell(line.delta_pmc, line.ede, line.delta_pmc_pct)}
          ${moneyCell(line.cost)}
          ${deltaCell(line.delta_cost, line.ede, line.delta_cost_pct)}
        </tr>`;
    }).join('');

    return headerRow + detailRows;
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
