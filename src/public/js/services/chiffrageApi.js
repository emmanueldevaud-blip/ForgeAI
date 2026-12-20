import { api } from './api.js';

function clean(params = {}) {
  const out = {};
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') out[k] = v;
  }
  return out;
}

// Chiffrage routes are served at /chiffrage/... (not under /auth prefix).
async function request(method, path, body, params) {
  let url = path;
  if (params && typeof params === 'object') {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(clean(params))) {
      if (v !== undefined && v !== null && v !== '') qs.append(k, String(v));
    }
    const s = qs.toString();
    if (s) url += (url.includes('?') ? '&' : '?') + s;
  }
  const token = api.token;
  const headers = { Accept: 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) };
  const opts = { method, headers, credentials: 'include' };
  if (body instanceof FormData) {
    opts.body = body;
  } else if (body !== undefined && body !== null) {
    headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const ct = res.headers.get('content-type') || '';
  const data = ct.includes('application/json') ? await res.json().catch(() => null) : await res.text().catch(() => null);
  if (!res.ok) {
    const msg = (data && (data.detail || data.message)) || `Erreur ${res.status}`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return data;
}

export const chiffrageApi = {
  listProjects(params = {}) {
    return request('GET', '/chiffrage/projects', null, params);
  },
  getProject(id) {
    return request('GET', `/chiffrage/projects/${id}`);
  },
  async createProject(payload) {
    const token = api.token;
    const r = await fetch('/chiffrage/projects', { method: 'POST', headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) }, credentials: 'include', body: JSON.stringify(payload) });
    if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur création projet'); }
    return r.json();
  },
  previewProjectsImport(file) {
    const form = new FormData();
    form.append('file', file);
    const token = api.token;
    return fetch('/chiffrage/projects/import/preview', {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: form,
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur import'); }
      return r.json();
    });
  },
  applyProjectsImport(payload) {
    const token = api.token;
    return fetch('/chiffrage/projects/import/apply', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: JSON.stringify(payload),
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur import'); }
      return r.json();
    });
  },
  importProjects(file) {
    const form = new FormData();
    form.append('file', file);
    const token = api.token;
    return fetch('/chiffrage/projects/import', {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: form,
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur import'); }
      return r.json();
    });
  },
  async updateProject(id, payload) {
    const token = api.token;
    const r = await fetch(`/chiffrage/projects/${id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) }, credentials: 'include', body: JSON.stringify(payload) });
    if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur mise à jour projet'); }
    return r.json();
  },
  archiveProject(id, archived = true) {
    return request('POST', `/chiffrage/projects/${id}/archive?archived=${archived ? 'true' : 'false'}`);
  },
  listBudgets(projectId) {
    return request('GET', `/chiffrage/projects/${projectId}/budgets`);
  },
  createBudget(projectId, payload) {
    return request('POST', `/chiffrage/projects/${projectId}/budgets`, payload);
  },
  updateBudget(budgetId, payload) {
    return request('PUT', `/chiffrage/budgets/${budgetId}`, payload);
  },
  analyzeImport({ projectId, budgetId, file }) {
    const form = new FormData();
    form.append('file', file);
    return request('POST', `/chiffrage/imports/analyze?project_id=${encodeURIComponent(projectId)}&budget_id=${encodeURIComponent(budgetId)}`, form);
  },
  listImports(params = {}) {
    return request('GET', '/chiffrage/imports', null, params);
  },
  getImport(batchId) {
    return request('GET', `/chiffrage/imports/${batchId}`);
  },
  getImportRows(batchId, params = {}) {
    return request('GET', `/chiffrage/imports/${batchId}/rows`, null, params);
  },
  validateImport(batchId) {
    return request('POST', `/chiffrage/imports/${batchId}/validate`);
  },
  listNomenclature(params = {}) {
    return request('GET', '/chiffrage/nomenclature', null, params);
  },

  listBudgetDetailProjects(params = {}) {
    return request('GET', '/chiffrage/budget-details/projects', null, params);
  },

  listBudgetDetails(params = {}) {
    return request('GET', '/chiffrage/budget-details', null, params);
  },
  previewBudgetDetailsImport(file) {
    const fd = new FormData();
    fd.append('file', file);
    return request('POST', '/chiffrage/budget-details/import/preview', fd);
  },
  applyBudgetDetailsImport(file) {
    const fd = new FormData();
    fd.append('file', file);
    return request('POST', '/chiffrage/budget-details/import/apply', fd);
  },

  getBudgetEdeVsPmcAnalysis(params = {}) {
    return request('GET', '/chiffrage/analysis/ede-vs-pmc', null, params);
  },
  getAnalysisCostDrilldown(params = {}) {
    return request('GET', '/chiffrage/analysis/cost-drilldown', null, params);
  },
  getArticleCostAnalysis(params = {}) {
    return request('GET', '/chiffrage/analysis/article-costs', null, params);
  },
  getBudgetEdeVsPmcAnalysisExportUrl(params = {}) {
    const usp = new URLSearchParams();
    for (const [k, v] of Object.entries(params || {})) {
      if (v !== undefined && v !== null && v !== '') usp.set(k, String(v));
    }
    const qs = usp.toString();
    return `/chiffrage/analysis/ede-vs-pmc/export${qs ? `?${qs}` : ''}`;
  },

  listBudgetEdeDetailProjects(params = {}) {
    return request('GET', '/chiffrage/budget-ede-details/projects', null, params);
  },

  listBudgetEdeDetails(params = {}) {
    return request('GET', '/chiffrage/budget-ede-details', null, params);
  },
  previewBudgetEdeDetailsImport(file, projectId) {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('project_id', String(projectId));
    return request('POST', '/chiffrage/budget-ede-details/import/preview', fd);
  },
  applyBudgetEdeDetailsImport(file, projectId) {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('project_id', String(projectId));
    return request('POST', '/chiffrage/budget-ede-details/import/apply', fd);
  },

  listCostDetailProjects(params = {}) {
    return request('GET', '/chiffrage/cost-details/projects', null, params);
  },

  listCostDetails(params = {}) {
    return request('GET', '/chiffrage/cost-details', null, params);
  },
  previewCostDetailsImport(file) {
    const fd = new FormData();
    fd.append('file', file);
    return request('POST', '/chiffrage/cost-details/import/preview', fd);
  },
  applyCostDetailsImport(file) {
    const fd = new FormData();
    fd.append('file', file);
    return request('POST', '/chiffrage/cost-details/import/apply', fd);
  },
  materializeImport(batchId) {
    return request('POST', `/chiffrage/imports/${batchId}/materialize`);
  },
  listVersions(budgetId) {
    return request('GET', `/chiffrage/budgets/${budgetId}/versions`);
  },
  getVersion(versionId) {
    return request('GET', `/chiffrage/versions/${versionId}`);
  },
  listVersionLines(versionId, params = {}) {
    return request('GET', `/chiffrage/versions/${versionId}/lines`, null, params);
  },
  validateVersion(versionId) {
    return request('POST', `/chiffrage/versions/${versionId}/validate-version`);
  },
  setBaseline(versionId) {
    return request('POST', `/chiffrage/versions/${versionId}/set-baseline`);
  },
  compareVersions(projectId, params = {}) {
    return request('GET', `/chiffrage/projects/${projectId}/comparison/versions`, null, params);
  },
  compareProjects(payload) {
    return request('POST', '/chiffrage/compare/projects', payload);
  },
  listStandards(params = {}) { return request('GET', '/chiffrage/standards', null, params); },
  createStandard(payload) { return request('POST', '/chiffrage/standards', payload); },
  getStandard(id) { return request('GET', `/chiffrage/standards/${id}`); },
  compareVersionToStandard(versionId, standardId, params = {}) { return request('GET', `/chiffrage/versions/${versionId}/compare-standard/${standardId}`, null, params); },
  exportVersionCsv(versionId) { return `/chiffrage/versions/${versionId}/export.csv`; },
  exportImportAnomaliesCsv(batchId) { return `/chiffrage/imports/${batchId}/anomalies/export.csv`; },
  resolveImportRow(batchId, rowId, payload) { return request('POST', `/chiffrage/imports/${batchId}/rows/${rowId}/resolve`, payload); },
  getProjectAnalytics(projectId) { return request('GET', `/chiffrage/projects/${projectId}/analytics`); },
  exportVersionXlsx(versionId) { return `/chiffrage/versions/${versionId}/export.xlsx`; },
  // Standard article costs (Article Cost tab)
  listStandardArticleCosts(params = {}) { return request('GET', '/chiffrage/standard-article-costs', null, params); },
  previewImportStandardArticleCosts(file) {
    const form = new FormData();
    form.append('file', file);
    const token = api.token;
    return fetch('/chiffrage/standard-article-costs/import/preview', {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: form,
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur aper?u import articles'); }
      return r.json();
    });
  },
  applyImportStandardArticleCosts(file) {
    const form = new FormData();
    form.append('file', file);
    const token = api.token;
    return fetch('/chiffrage/standard-article-costs/import/apply', {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: form,
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur import articles'); }
      return r.json();
    });
  },

  // Catalogue articles (base article)
  listCatalogueArticles(params = {}) { return request('GET', '/chiffrage/catalogue-articles', null, params); },
  previewImportCatalogueArticles(file) {
    const form = new FormData();
    form.append('file', file);
    const token = api.token;
    return fetch('/chiffrage/catalogue-articles/import/preview', {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: form,
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur aper?u import catalogue'); }
      return r.json();
    });
  },
  applyImportCatalogueArticles(file) {
    const form = new FormData();
    form.append('file', file);
    const token = api.token;
    return fetch('/chiffrage/catalogue-articles/import/apply', {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: form,
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur import catalogue'); }
      return r.json();
    });
  },

  listRatioReferences(params={}) { return request('GET', '/chiffrage/references/ratios', null, params); },
  listArticleReferences(params={}) { return request('GET', '/chiffrage/references/articles', null, params); },
  importReferences(file, replaceSource=false) {
    const form = new FormData();
    form.append('file', file);
    const token = api.token;
    return fetch(`/chiffrage/references/import?replace_source=${replaceSource ? 'true' : 'false'}`, {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: form,
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur import références'); }
      return r.json();
    });
  },

  // Unit conversions (analyse article)
  // Ratios (onglet Ratios - Outils chiffrage)
  listRatios(params = {}) { return request('GET', '/chiffrage/ratios', null, params); },
  previewImportRatios(file) {
    const form = new FormData();
    form.append('file', file);
    const token = api.token;
    return fetch('/chiffrage/ratios/import/preview', {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: form,
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur aper?u import ratios'); }
      return r.json();
    });
  },
  applyImportRatios(file) {
    const form = new FormData();
    form.append('file', file);
    const token = api.token;
    return fetch('/chiffrage/ratios/import/apply', {
      method: 'POST',
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      credentials: 'include',
      body: form,
    }).then(async (r) => {
      if (!r.ok) { const e = await r.json().catch(() => ({ detail: r.statusText })); throw new Error(e.detail || 'Erreur import ratios'); }
      return r.json();
    });
  },

  // Conversions unites (B/C)
  listUnitConversions(params = {}) { return request('GET', '/chiffrage/unit-conversions', null, params); },
  createUnitConversion(payload) { return request('POST', '/chiffrage/unit-conversions', payload); },
  updateUnitConversion(id, payload) { return request('PUT', `/chiffrage/unit-conversions/${id}`, payload); },
  deleteUnitConversion(id) { return request('DELETE', `/chiffrage/unit-conversions/${id}`); },
};
