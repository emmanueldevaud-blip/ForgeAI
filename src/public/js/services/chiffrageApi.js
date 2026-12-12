import { api } from './api.js';

function clean(params = {}) {
  const out = {};
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== '') out[k] = v;
  }
  return out;
}

export const chiffrageApi = {
  listProjects(params = {}) {
    return api.get('/chiffrage/projects', { params: clean(params) });
  },
  getProject(id) {
    return api.get(`/chiffrage/projects/${id}`);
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
    return api.post(`/chiffrage/projects/${id}/archive?archived=${archived ? 'true' : 'false'}`);
  },
  listBudgets(projectId) {
    return api.get(`/chiffrage/projects/${projectId}/budgets`);
  },
  createBudget(projectId, payload) {
    return api.post(`/chiffrage/projects/${projectId}/budgets`, payload);
  },
  updateBudget(budgetId, payload) {
    return api.put(`/chiffrage/budgets/${budgetId}`, payload);
  },
  analyzeImport({ projectId, budgetId, file }) {
    const form = new FormData();
    form.append('file', file);
    return api.post(`/chiffrage/imports/analyze?project_id=${encodeURIComponent(projectId)}&budget_id=${encodeURIComponent(budgetId)}`, form);
  },
  listImports(params = {}) {
    return api.get('/chiffrage/imports', { params: clean(params) });
  },
  getImport(batchId) {
    return api.get(`/chiffrage/imports/${batchId}`);
  },
  getImportRows(batchId, params = {}) {
    return api.get(`/chiffrage/imports/${batchId}/rows`, { params: clean(params) });
  },
  validateImport(batchId) {
    return api.post(`/chiffrage/imports/${batchId}/validate`);
  },
  listNomenclature(params = {}) {
    return api.get('/chiffrage/nomenclature', { params: clean(params) });
  },
  materializeImport(batchId) {
    return api.post(`/chiffrage/imports/${batchId}/materialize`);
  },
  listVersions(budgetId) {
    return api.get(`/chiffrage/budgets/${budgetId}/versions`);
  },
  getVersion(versionId) {
    return api.get(`/chiffrage/versions/${versionId}`);
  },
  listVersionLines(versionId, params = {}) {
    return api.get(`/chiffrage/versions/${versionId}/lines`, { params: clean(params) });
  },
  validateVersion(versionId) {
    return api.post(`/chiffrage/versions/${versionId}/validate-version`);
  },
  setBaseline(versionId) {
    return api.post(`/chiffrage/versions/${versionId}/set-baseline`);
  },
  compareVersions(projectId, params = {}) {
    return api.get(`/chiffrage/projects/${projectId}/comparison/versions`, { params: clean(params) });
  },
  compareProjects(payload) {
    return api.post('/chiffrage/compare/projects', payload);
  },
  listStandards(params = {}) { return api.get('/chiffrage/standards', { params: clean(params) }); },
  createStandard(payload) { return api.post('/chiffrage/standards', payload); },
  getStandard(id) { return api.get(`/chiffrage/standards/${id}`); },
  compareVersionToStandard(versionId, standardId, params = {}) { return api.get(`/chiffrage/versions/${versionId}/compare-standard/${standardId}`, { params: clean(params) }); },
  exportVersionCsv(versionId) { return `/chiffrage/versions/${versionId}/export.csv`; },
  exportImportAnomaliesCsv(batchId) { return `/chiffrage/imports/${batchId}/anomalies/export.csv`; },
  resolveImportRow(batchId, rowId, payload) { return api.post(`/chiffrage/imports/${batchId}/rows/${rowId}/resolve`, payload); },
  getProjectAnalytics(projectId) { return api.get(`/chiffrage/projects/${projectId}/analytics`); },
  exportVersionXlsx(versionId) { return `/chiffrage/versions/${versionId}/export.xlsx`; },
  listRatioReferences(params={}) { return api.get('/chiffrage/references/ratios', { params: clean(params) }); },
  listArticleReferences(params={}) { return api.get('/chiffrage/references/articles', { params: clean(params) }); },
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
};
